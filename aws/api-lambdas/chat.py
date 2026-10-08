"""POST /api/chat：调 AgentCore Runtime 的解说员 Agent。

运行时 ARN 从 SSM /nbaws/agent/runtime_arn 解析（栈间解耦，AgentStack 后部署也能找到）。
payload 契约：{"prompt": str}（bedrock-agentcore SDK 同款；session 保持同 runtimeSessionId 复用 microVM），
可选携带 {"session_id": str, "run_id": str, "revision": str|int, "manifest_sha256": sha256}。

约束：
- runtimeSessionId 官方要求 33–256 字符；客户端值非法/缺失时服务端生成 UUID，
  并在响应中回传实际使用的 session_id。
- 携带 manifest_sha256（或 run_id/revision）时，与发布指针 published/current.json
  做一致性校验；不一致返回 4xx 并带原因，绝不静默继续。
"""
import json
import math
import os
import uuid

import boto3

from observability import log_event

ssm = boto3.client("ssm")
agentcore = boto3.client("bedrock-agentcore")
s3 = boto3.client("s3")

ARN_PARAM = os.environ["AGENT_RUNTIME_ARN_PARAM"]
_BUCKET_PARAM = os.environ.get("SITE_BUCKET_PARAM", "/nbaws/site/bucket")
_arn_cache = None
_bucket_cache = None

_DEFAULT_PRESENTATION_POLICY = {
    "mode": "focused",
    "max_arrows": 1,
    "max_spaces": 1,
    "max_trajectories": 1,
    "max_insights": 1,
}
_ALLOWED_PRESENTATION_POLICY = set(_DEFAULT_PRESENTATION_POLICY)


def _arn():
    global _arn_cache
    if not _arn_cache:
        _arn_cache = ssm.get_parameter(Name=ARN_PARAM)["Parameter"]["Value"]
    return _arn_cache


def _site_bucket():
    global _bucket_cache
    if not _bucket_cache:
        _bucket_cache = ssm.get_parameter(Name=_BUCKET_PARAM)["Parameter"]["Value"]
    return _bucket_cache


def _current_pointer():
    """读取发布指针 published/current.json；不可读时返回 None（不猜、不缓存对象）。"""
    try:
        raw = s3.get_object(Bucket=_site_bucket(), Key="published/current.json")["Body"].read()
        pointer = json.loads(raw)
        return pointer if isinstance(pointer, dict) else None
    except Exception as exc:  # noqa: BLE001
        log_event("chat", event="pointer_unreadable", level="WARN", error=repr(exc)[:300])
        return None


def _resp(code, body):
    return {"statusCode": code, "body": json.dumps(body, ensure_ascii=False)}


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


def _resolve_session(raw_session):
    """runtimeSessionId 约束 33–256 字符；非法/缺失时服务端生成 36 字符 UUID。"""
    if isinstance(raw_session, str):
        candidate = raw_session.strip()
        if 33 <= len(candidate) <= 256:
            return candidate, False
    return str(uuid.uuid4()), True


def _validated_context(body, run_id, revision, manifest_sha256):
    """Build the immutable evidence context sent to AgentCore.

    The Runtime currently accepts the identity fields at the top level.  The
    nested copy is kept as an explicit transport envelope for tracing and for
    future Runtime versions; both copies are built from the pointer-validated
    values rather than trusting an arbitrary prompt field.
    """
    context_keys = ("timestamp", "source_frame_index", "presentation_policy")
    has_context = any(key in body for key in context_keys) or any(
        value is not None for value in (run_id, revision, manifest_sha256)
    )
    if not has_context:
        return None, None
    if not isinstance(run_id, str) or not run_id.strip():
        return None, "run_id is required when evidence context is supplied"
    if revision is None or isinstance(revision, bool):
        return None, "revision is required when evidence context is supplied"
    revision = str(revision).strip()
    if not revision:
        return None, "revision is required when evidence context is supplied"

    timestamp = None
    if "timestamp" in body and body["timestamp"] is not None:
        value = body["timestamp"]
        if isinstance(value, bool):
            return None, "timestamp must be a finite number"
        try:
            timestamp = float(value)
        except (TypeError, ValueError):
            return None, "timestamp must be a finite number"
        if not math.isfinite(timestamp):
            return None, "timestamp must be a finite number"

    frame = body.get("source_frame_index")
    if frame is not None and (
        isinstance(frame, bool) or not isinstance(frame, int) or frame < 0
    ):
        return None, "source_frame_index must be a non-negative integer or null"

    policy = body.get("presentation_policy")
    if policy is not None and not isinstance(policy, dict):
        return None, "presentation_policy must be an object"
    if isinstance(policy, dict) and set(policy) - _ALLOWED_PRESENTATION_POLICY:
        return None, "presentation_policy contains unsupported fields"
    policy = dict(policy or _DEFAULT_PRESENTATION_POLICY)

    context = {
        "run_id": run_id.strip(),
        "revision": revision,
        "manifest_sha256": manifest_sha256,
        "timestamp": timestamp,
        "source_frame_index": frame,
        "presentation_policy": policy,
    }
    return context, None


def handler(event, ctx):
    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return _resp(400, {"error": "invalid JSON"})
    prompt = body.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return _resp(400, {"error": "prompt(str) required"})

    session, session_generated = _resolve_session(body.get("session_id"))
    req_run_id = body.get("run_id")
    req_revision = body.get("revision")
    req_manifest = body.get("manifest_sha256")

    pointer = None
    if req_manifest is not None or req_run_id is not None or req_revision is not None:
        pointer = _current_pointer()
        if pointer is None:
            log_event("chat", ctx=ctx, event="pointer_unreadable_blocked", level="WARN",
                      run_id=req_run_id, revision=req_revision, session_id=session)
            return _resp(502, {
                "error": ("evidence context provided but published pointer unreadable; "
                           "refusing to answer against an unverified RunBundle"),
                "run_id": req_run_id, "revision": req_revision,
            })
        mismatch = _pointer_mismatch(pointer, req_manifest, req_run_id, req_revision)
        if mismatch:
            log_event("chat", ctx=ctx, event="pointer_mismatch", level="WARN",
                      run_id=req_run_id, revision=req_revision,
                      session_id=session, detail=mismatch)
            return _resp(409, {
                "error": mismatch,
                "provided_manifest_sha256": req_manifest,
                "provided_run_id": req_run_id,
                "provided_revision": req_revision,
                "current_run_id": (pointer or {}).get("run_id"),
                "current_revision": (pointer or {}).get("revision"),
                "current_manifest_sha256": (pointer or {}).get("manifest_sha256"),
            })

    # 响应/日志绑定权威身份：指针可读时以指针为准，否则回退请求值，再否则显式 None
    run_id = (pointer or {}).get("run_id") or req_run_id
    revision = (pointer or {}).get("revision") if pointer else req_revision
    manifest_sha256 = (pointer or {}).get("manifest_sha256") or req_manifest
    manifest_check = (
        "verified" if req_manifest is not None and pointer is not None
        else "unavailable" if req_manifest is not None
        else "skipped"
    )

    context, context_error = _validated_context(
        body, run_id, revision, manifest_sha256
    )
    if context_error:
        log_event("chat", ctx=ctx, event="invalid_context", level="WARN",
                  run_id=req_run_id, revision=req_revision, session_id=session,
                  detail=context_error)
        return _resp(400, {"error": context_error})

    try:
        invoke_payload = {"prompt": prompt}
        if context is not None:
            # Keep the top-level fields for the current Runtime contract.  The
            # nested envelope makes the binding explicit in request evidence.
            invoke_payload.update({
                "run_id": context["run_id"],
                "revision": context["revision"],
                "source_frame_index": context["source_frame_index"],
                "presentation_policy": context["presentation_policy"],
                "context": context,
            })
            if context["timestamp"] is not None:
                invoke_payload["timestamp"] = context["timestamp"]
            if context["manifest_sha256"] is not None:
                invoke_payload["manifest_sha256"] = context["manifest_sha256"]
        resp = agentcore.invoke_agent_runtime(
            agentRuntimeArn=_arn(),
            runtimeSessionId=session,
            qualifier="DEFAULT",
            payload=json.dumps(invoke_payload, ensure_ascii=False).encode(),
        )
        text = _runtime_text(resp)
    except Exception as exc:  # noqa: BLE001
        log_event("chat", ctx=ctx, event="invoke_failed", level="ERROR",
                  run_id=run_id, revision=revision, session_id=session,
                  error=repr(exc)[:300])
        raise

    log_event("chat", ctx=ctx, event="invoked", run_id=run_id, revision=revision,
              session_id=session, session_generated=session_generated,
              manifest_check=manifest_check, prompt_chars=len(prompt))
    return {
        "statusCode": 200,
        "body": json.dumps({
            "text": text,
            "session_id": session,
            "run_id": run_id,
            "revision": revision,
        }, ensure_ascii=False),
    }


def _pointer_mismatch(pointer, req_manifest, req_run_id, req_revision):
    """校验请求携带的 RunBundle 身份与当前发布指针一致；返回错误文案或 None。

    调用前提：pointer 为 None 的情况已在 handler 中单独处理（manifest 必校验场景 502）。
    """
    if pointer is None:
        return None
    if req_manifest is not None:
        current = str(pointer.get("manifest_sha256") or "")
        if current.lower() != str(req_manifest).lower():
            return ("manifest_sha256 mismatch: page RunBundle is no longer the "
                    "published current pointer")
    if req_run_id is not None and pointer.get("run_id") is not None \
            and str(pointer.get("run_id")) != str(req_run_id):
        return "run_id mismatch: page RunBundle is no longer the published current pointer"
    if req_revision is not None and pointer.get("revision") is not None \
            and str(pointer.get("revision")) != str(req_revision):
        return "revision mismatch: page RunBundle is no longer the published current pointer"
    return None
