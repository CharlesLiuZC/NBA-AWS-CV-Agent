# commentator — NBA×AWS 解说员 Agent（比赛语义层）

> Strands Agents SDK 组装的"解说员人格 Agent"。Hermes 云端迭代（DeepSeek 替身）→ AWS AgentCore 部署（Claude Sonnet 4.6）。
> 依据：夺冠作战手册 §Agent 设计 / 技术路线全景 §4.F / docs/DATA_CONTRACT.md。

## 架构不变量（换环境不换代码）

1. **模型可换**：`MODEL_PROVIDER=deepseek|bedrock`（commentator/models.py 一处适配）。DeepSeek=云端开发迭代，Bedrock `us.anthropic.claude-sonnet-4-6`=比赛。
2. **工具同签名**：四个工具 query_events / replay_moment / official_metric / similar_plays 与 AgentCore Gateway MCP 规划同名同参（作战手册 §276）。开发期直读 Annotation JSON 总线（`ANNOT_BUS` 指向 json 文件），上云日包一层 MCP/Gateway，调用方零改动。
3. **部署契约提前写好**：runtime/http_server.py 按 AgentCore Runtime 容器契约（:8080，GET /ping、POST /invocations）——比赛日只是"打包推 ECR"，不是"重写服务"。
4. **输出即总线**：解说产物是 DATA_CONTRACT §9 narration 数组，可直接并回 Annotation JSON。

## 目录

```
ARCHITECTURE.md      核心架构 v2（百家之长 × 大道至简 × AgentCore 对齐——先读这个）
commentator/         Agent 包
  agent.py             内核组装（<200 行纪律）+ style 参数
  personality.py       SOUL.md + styles/ 风格包装载器
  models.py            deepseek⇄bedrock 适配器（strands OpenAIModel/BedrockModel，签名已依官方文档核实）
  tools/               四工具（与 AgentCore Gateway MCP 同名同参）
  voice/               全双工语音：bridge(Nova Sonic 双向流)/Polly 兜底/字幕保底
  memory/              session jsonl（比赛日平移 AgentCore Memory）
  runtime/             http_server（BedrockAgentCoreApp SDK 优先 + stdlib 兜底）/ cli
personality/         SOUL.md 基座 + styles/ 四风格包 + _voice.json（声音参数）
eval/                fixtures + cases.jsonl + run_eval.py + rubric.md
learning/            自迭代三环：夜间 eval → mine 挖掘 → apply 固化
tests/               无网络自检
deploy/              Dockerfile + AGENTCORE_NOTES（契约已按 AWS 官方文档 KB 核实）
```

## 知识库（AWS 官方文档 KB）

`knowledge_base/aws_kb/`：docs.aws.amazon.com（AgentCore 168 页 + agentcore-dg PDF 全册 + Nova Sonic）+ strandsagents.com（150 页），bge-m3 向量索引。查任何契约/协议细节：

```bash
D:/anaconda3/python.exe knowledge_base/scripts/query_aws_kb.py "AgentCore Runtime /ping 契约" -k 5
```

## 本地/Hermes 开发迭代

```bash
python3 -m venv venv && venv/bin/pip install -r agent/requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
export $(cat .env | xargs)                     # DEEPSEEK_API_KEY / MODEL_PROVIDER=deepseek
python -m tests.test_offline                   # 无网络自检
python -m commentator.runtime.cli replay eval/fixtures/plays_b1_sample.json   # 端到端：事件回放→解说
python -m eval.run_eval                        # 评分（LLM-judge）→ eval/results/
```

## 比赛日（AWS 账号到手后）

```bash
export MODEL_PROVIDER=bedrock                  # 仅改这一处
# 打包 agent/ → ECR → AgentCore Runtime（deploy/ 见笔记）；四工具迁 AgentCore Gateway MCP
```
