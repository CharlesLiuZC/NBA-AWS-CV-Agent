"""POST /api/chat：调 AgentCore Runtime 的解说员 Agent。

运行时 ARN 从 SSM /nbaws/agent/runtime_arn 解析（栈间解耦，AgentStack 后部署也能找到）。
payload 契约：{"prompt": str}（bedrock-agentcore SDK 同款；session 保持同 runtimeSessionId 复用 microVM）。
"""
import json
import os

import boto3

ssm = boto3.client("ssm")
agentcore = boto3.client("bedrock-agentcore")

ARN_PARAM = os.environ["AGENT_RUNTIME_ARN_PARAM"]
_arn_cache = None


def _arn():
    global _arn_cache
    if not _arn_cache:
        _arn_cache = ssm.get_parameter(Name=ARN_PARAM)["Parameter"]["Value"]
    return _arn_cache


def _runtime_text(response) -> str:
    """Decode invoke_agent_runtime's StreamingBody response."""
    stream = response.get("response")
    raw = stream.read() if hasattr(stream, "read") else stream
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    if isinstance(raw, str):
        payload = json.loads(raw or "{}")
    elif isinstance(raw, dict):
        payload = raw
    else:
        raise ValueError("AgentCore returned an unsupported response body")
    if payload.get("error"):
        raise RuntimeError(str(payload["error"]))
    return str(payload.get("response") or payload.get("text") or "")


def handler(event, ctx):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return {"statusCode": 400, "body": json.dumps({"error": "invalid JSON"})}
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return {"statusCode": 400, "body": json.dumps({"error": "prompt(str) required"})}
    session = body.get("session_id") or "web-demo"
    resp = agentcore.invoke_agent_runtime(
        agentRuntimeArn=_arn(),
        runtimeSessionId=session,
        qualifier="DEFAULT",
        payload=json.dumps({"prompt": prompt}).encode(),
    )
    text = _runtime_text(resp)
    return {
        "statusCode": 200,
        "body": json.dumps({"text": text, "session_id": session}, ensure_ascii=False),
    }
