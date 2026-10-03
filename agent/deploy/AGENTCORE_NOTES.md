# AgentCore 部署笔记（2026-10-03 依官方文档 KB 核实）

> 事实来源：`knowledge_base/aws_kb/`（docs.aws.amazon.com/bedrock-agentcore 全量爬取）。
> 检索：`Python312 knowledge_base/scripts/query_aws_kb.py "问题" -k 6`

## 已核实的契约事实（写代码就按这个来）

1. **官方运行时 SDK**：`pip install bedrock-agentcore` → `from bedrock_agentcore.runtime import BedrockAgentCoreApp`
   - `@app.entrypoint def invoke(payload, context)` + `app.run()` 托管 ：8080 全套契约
   - 流式：entrypoint 写成 `async def` + `yield` 即 SSE；内核 `agent.stream_async()`
2. **/ping**：HTTP 200 + `{"status": "HealthyBusy"}`（处理中照常上报，字段大小写敏感）
   - 初始化完成前不得报健康；Runtime 以**首个健康响应**拍 microVM 快照；启动预算 **120 秒**
3. **调用**：`boto3.client("bedrock-agentcore").invoke_agent_runtime(agentRuntimeArn, runtimeSessionId, payload=json.dumps({"prompt": ...}).encode(), qualifier="DEFAULT")`
   - payload 键 = `prompt`（我们 handle_invocations 已对齐）；同会话复用 runtimeSessionId=同 microVM
4. **协议矩阵**（runtime-service-contract 页）：HTTP:8080（/invocations + /ws 双向流，REST JSON/SSE）｜MCP:8000 /mcp｜A2A:9000｜AG-UI:8080（/invocations SSE + /ws）
5. **Memory**：`agentcore configure memory` 后，运行环境自动注入 `MEMORY_<NAME>_ID` 环境变量；
   Strands 侧 `get_memory_session_manager(session_id, user_id)` 直接接入 Agent(session_manager=…)
6. **长任务**：/ping 的 HealthyBusy 语义 + async entrypoint；后台任务用工具+任务句柄（runtime-long-run 页）
7. **安全基线**（runtime-security-best-practices 页）：prompt 必须 isinstance(str) 校验（已实现）；拒绝 toolUse 控制注入；系统提示强制

## 双路径部署

1. `agentcore deploy`（bedrock-agentcore-starter-toolkit）— 文档多个页面直接给此命令，首选
2. CDK：`@aws-cdk/aws-bedrock-agentcore-alpha` L2 — 与主栈合一（作战手册双保险策略）

## 我们的迁移步骤（账号到手日）

```bash
pip install bedrock-agentcore-starter-toolkit
cd agent/ && MODEL_PROVIDER=bedrock agentcore launch     # 或 agentcore deploy
agentcore invoke '{"prompt": "解说测试：格林三分命中"}'     # 必须有真实响应日志
# Memory: agentcore configure memory → memory/session.py 换 get_memory_session_manager
# Gateway: 四工具 → create_mcp_gateway_target（gateway-add-target-api-target-config 页有完整参数）
# 语音: voice/bridge.py 接 Nova Sonic（nova-sonic/ 空间的 KB 检索事件协议）
```

## 自检表（提交前）

- [ ] `agentcore invoke` 真实响应（评委可复现）
- [ ] /ping 200 HealthyBusy（容器日志确认快照生成）
- [ ] 流式输出可用（SSE）
- [ ] 无硬编码密钥（Identity/Secrets Manager）
- [ ] us-east-1 全家桶
