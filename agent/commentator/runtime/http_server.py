# -*- coding: utf-8 -*-
"""AgentCore Runtime 服务入口——SDK 优先，stdlib 兜底，两路径同一业务函数。

已按 AWS 官方文档核实（knowledge_base/aws_kb/，runtime-service-contract /
runtime-long-run / observability-get-started 等页）：
  - 官方 SDK: pip install bedrock-agentcore → from bedrock_agentcore.runtime import BedrockAgentCoreApp
    @app.entrypoint 装饰业务函数，SDK 托管 :8080 /invocations(SSE)/ping/健康上报/会话头
  - /ping 必须返回 HTTP 200 {"status": "HealthyBusy"}；初始化完成后才报健康
    （Runtime 以首个健康响应拍微虚快照，启动预算 120s）
  - 调用方: bedrock-agentcore invoke-agent-runtime --payload '{"prompt": ...}'
    （payload 键=prompt；会话=runtimeSessionId）
  - 流式: entrypoint 用 async + yield 即 SSE；内核用 agent.stream_async
  - 双向流: HTTP 协议还挂 /ws（WebSocket text/binary）——现场解说推流/语音桥走这里
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .. import settings
from ..memory import session


def handle_invocations(payload: dict) -> dict:
    """业务入口（SDK 与兜底路径共用；禁编造校验在此层兜底）。"""
    prompt = payload.get("prompt") or payload.get("input") or ""
    if not isinstance(prompt, str) or not prompt.strip():
        return {"error": "'prompt' must be a non-empty string"}

    # 这些字段是战术板/证据查询的定位上下文。Runtime 只负责校验并把它
    # 传给 Agent；事实仍由只读 tactical_board tools 从已发布 RunBundle 提供。
    # 普通聊天可以不带它们，但一旦出现部分定位字段就拒绝请求，避免 Agent
    # 在不完整的时间/版本上下文中猜测。
    context, context_error = _invocation_context(payload)
    if context_error:
        return {"error": context_error}
    if context is not None:
        prompt = (
            prompt.rstrip()
            + "\n\n[READ_ONLY_EVIDENCE_CONTEXT]\n"
            + json.dumps(context, ensure_ascii=False, sort_keys=True)
        )
    sid = payload.get("sessionId") or session.new_session()
    from ..agent import build_agent
    agent = build_agent(payload.get("style"))
    session.append(sid, "user", prompt)
    result = agent(prompt)
    text = str(result)
    session.append(sid, "agent", text)
    return {"response": text, "sessionId": sid}


def _invocation_context(payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """Validate optional versioned tactical-board context.

    The context is intentionally a small transport contract.  It does not accept
    coordinates, metrics, or arbitrary scene JSON from the caller, so a client
    cannot bypass WorldState/Claim/VisualSpec by posting fabricated facts.
    """

    keys = ("run_id", "revision", "timestamp", "source_frame_index", "presentation_policy")
    present = {key: payload.get(key) for key in keys if key in payload}
    if not present:
        return None, None
    if not isinstance(payload.get("run_id"), str) or not payload["run_id"].strip():
        return None, "run_id is required when evidence context is supplied"
    if not isinstance(payload.get("revision"), str) or not payload["revision"].strip():
        return None, "revision is required when evidence context is supplied"
    if "timestamp" not in payload and "source_frame_index" not in payload:
        return None, "timestamp or source_frame_index is required when evidence context is supplied"
    if "timestamp" in payload:
        try:
            timestamp = float(payload["timestamp"])
        except (TypeError, ValueError):
            return None, "timestamp must be a finite number"
        if timestamp != timestamp or timestamp in (float("inf"), float("-inf")):
            return None, "timestamp must be a finite number"
    else:
        timestamp = None
    frame = payload.get("source_frame_index")
    if frame is not None and (isinstance(frame, bool) or not isinstance(frame, int) or frame < 0):
        return None, "source_frame_index must be a non-negative integer or null"
    policy = payload.get("presentation_policy")
    if policy is not None and not isinstance(policy, dict):
        return None, "presentation_policy must be an object"
    allowed_policy = {"mode", "max_arrows", "max_spaces", "max_trajectories", "max_insights"}
    if isinstance(policy, dict) and set(policy) - allowed_policy:
        return None, "presentation_policy contains unsupported fields"
    context = {
        "run_id": payload["run_id"].strip(),
        "revision": payload["revision"].strip(),
        "timestamp": timestamp,
        "source_frame_index": frame,
        "presentation_policy": policy or {"mode": "focused", "max_arrows": 1, "max_spaces": 1, "max_trajectories": 1},
    }
    return context, None


def create_sdk_app():
    """比赛日路径：BedrockAgentCoreApp（pip install bedrock-agentcore）。"""
    from bedrock_agentcore.runtime import BedrockAgentCoreApp
    app = BedrockAgentCoreApp()

    @app.entrypoint
    def agent_invocation(payload, context=None):  # noqa: ANN001 — SDK 签名
        return handle_invocations(payload if isinstance(payload, dict) else {})

    return app


def make_handler():
    """开发期兜底：stdlib HTTP，同样实现 /invocations 与 /ping(HealthyBusy)。"""

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/ping":
                # 契约：200 + {"status": "HealthyBusy"}（大小写敏感，见 KB runtime-long-run 页）
                self._send(200, {"status": "HealthyBusy", "provider": settings.MODEL_PROVIDER})
            else:
                self._send(200, {"service": "nba-commentator-agent", "provider": settings.MODEL_PROVIDER})

        def do_POST(self):
            if self.path != "/invocations":
                self._send(404, {"error": "not found"})
                return
            try:
                n = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                self._send(200, handle_invocations(payload))
            except Exception as e:  # noqa: BLE001 — 运行时容器不能因单请求崩溃
                self._send(500, {"error": str(e)})

        def log_message(self, fmt, *args):  # 安静模式
            pass

    return Handler


def main():
    try:
        app = create_sdk_app()
        print(f"commentator runtime (BedrockAgentCoreApp) provider={settings.MODEL_PROVIDER}")
        app.run()  # SDK 托管 :8080
        return
    except ImportError:
        pass
    srv = ThreadingHTTPServer(("0.0.0.0", settings.RUNTIME_PORT), make_handler())
    print(f"commentator runtime (stdlib fallback :{settings.RUNTIME_PORT}) provider={settings.MODEL_PROVIDER}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
