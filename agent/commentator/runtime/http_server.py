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

from .. import settings
from ..memory import session


def handle_invocations(payload: dict) -> dict:
    """业务入口（SDK 与兜底路径共用；禁编造校验在此层兜底）。"""
    prompt = payload.get("prompt") or payload.get("input") or ""
    if not isinstance(prompt, str) or not prompt.strip():
        return {"error": "'prompt' must be a non-empty string"}
    sid = payload.get("sessionId") or session.new_session()
    from ..agent import build_agent
    agent = build_agent(payload.get("style"))
    session.append(sid, "user", prompt)
    result = agent(prompt)
    text = str(result)
    session.append(sid, "agent", text)
    return {"response": text, "sessionId": sid}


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
