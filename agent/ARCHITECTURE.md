# 「球场之声」核心架构 v2 — 百家之长 × 大道至简 × AgentCore 原生

> 版本 v2.0 ｜ 2026-10-03 ｜ 前置：`commentator/` v1 已在 Hermes 跑通端到端（Handoff §9）
> 依据：Agent harness 全渠道调研（pi / Claude Code / OpenClaw / Hermes / ZCode / Qoder / DeepSeek dsh）
> + AWS 官方文档知识库（`knowledge_base/aws_kb/`，docs.aws.amazon.com AgentCore·Nova·Strands 全量爬取）
> 硬指标对齐：AgentCore Runtime（机器分三必须）+ 人工分观感（全双工语音/多风格）+ 问答分（架构故事）

---

## 0. 设计立场：内核至简，复杂度进数据不进代码

**一个 agent = 一个循环**：消息列表 + 工具调用循环，没有第二台发动机。
所有"能力"都应该是**数据**（人格文件、风格包、案例库、技能文件），而不是代码分支——这是 pi（badlogic/pi-mono）给我们的最大启发：它的 harness 小到可以被一个人完全理解，却成为 2026 年被论文引用的基准 harness。

三条铁律（从所有 harness 的失败教训里提炼）：

1. **契约先行**：进=Annotation JSON 总线，出=narration 数组。中间任何层都可用替身（DeepSeek↔Bedrock、本地工具↔MCP、jsonl↔AgentCore Memory），因为**只有契约是不变的**。
2. **禁编造是架构性质**：工具查不到就返回 null（`official_metric` 已如此），提示词只是第二道防线。评分是 NBA 专家逐帧挑刺，一个编造的数字葬送人工 55 分。
3. **每层可独立降级**：语音断→Polly；Bedrock 断→重试队列；KB 断→本地语料。比赛日 2 小时调优窗口，任何一层都不能是单点。

## 1. 七家 harness，各取一长

| Harness | 他们的绝活 | 我们取什么 |
|---|---|---|
| **pi**（badlogic） | 极简循环、工具即纯函数、统一模型网关、"你可能不需要 MCP" | **内核形态**：tools/ 保持纯函数+纯契约，迁移=换 transport 不换签名 |
| **Claude Code** | Skills（SKILL.md 渐进披露）、subagents 隔离上下文、hooks、CLAUDE.md 项目记忆 | **知识包形态**：风格包/解说知识按需注入，不塞满 system prompt；评审用 subagent 并行 |
| **OpenClaw**（Steinberger） | 常驻 Gateway、心跳自醒（HEARTBEAT.md）、全渠道收发 | **常驻形态**：比赛日 WebSocket 长连接推流解说；夜间心跳自检 |
| **Hermes**（Nous） | SOUL.md 人格文件、跨会话记忆、**从经验自生成 skills**、cron 自迭代 | **进化形态**：learning/ 闭环（§5），人格=数据文件可版本化 |
| **ZCode** | plan 模式、技能市场、工作流编排、结构化交付门（visual gate） | **工序纪律**：比赛日 runbook 化 + 交付前自检清单 |
| **Qoder**（阿里） | Quest 模式：spec→自治执行→回报 | **评测规格化**：cases.jsonl 就是解说任务的"spec"，夜间逐条验收 |
| **DeepSeek dsh** | 万物皆插件、多形态（CLI/Web/SDK）同核 | **多面一体**：CLI（回放）/HTTP（Runtime）/WS（现场）同一内核 |

**共同底色**（2026 年 harness 演化的收敛点，也是我们架构的公理）：模型无关、工具=带 schema 的函数、状态外置（memory/skill 都是文件）、循环本身永远简单到可审计。

## 2. 分层架构总图

```
┌─────────────────────────── 交互层（比赛日现场） ───────────────────────────┐
│  文本 Web(AG-UI/WS)          全双工语音 voice/（Nova Sonic 双向流）          │
│  └ 评委提问/调风格            └ 打断(barge-in)/实时解说配音/语音问答           │
├─────────────────────────── 人格层 personality/ ──────────────────────────┤
│  SOUL.md（解说员人格） + styles/ 风格包（激情/冷静/幽默/专业 × 中/英）        │
│  + 评分纪律（禁编造/时间戳/长度）——全部是 .md/.json 数据，git 版本化          │
├─────────────────────────── Agent 内核 kernel/ ────────────────────────────┤
│  Strands Agent loop（model adapter: deepseek⇄bedrock / Nova Sonic tools）  │
│  runtime: CLI(replay) / HTTP(:8080 AgentCore 契约) / WS(现场推流)           │
├─────────────────────────── 事实层 tools/ ────────────────────────────────┤
│  query_events / replay_moment / official_metric / similar_plays            │
│  （直读总线 ⇄ AgentCore Gateway MCP 同名同参；KB RAG 端点可插拔）             │
├─────────────────────────── 记忆层 memory/ ────────────────────────────────┤
│  session.jsonl（会话） + learnings/*.md（教训库）⇄ AgentCore Memory（云）    │
├─────────────────────────── 感知接口（上游=CV 管线） ───────────────────────┤
│  Annotation JSON 总线: tracks / ball / events / metrics / game_state       │
└─────────────────────────── 进化层 learning/ ─────────────────────────────┘
   夜间 eval（LLM-judge）→ 失败挖掘 → patch 提案 → 人审应用 → 回归验证
```

**为什么这样切**：交互层在 AWS 上是 CloudFront 前端 + WebSocket API；人格/知识是 repo 里的数据；内核在 AgentCore Runtime 容器里；事实层一半在容器（直读总线快照）一半在 Gateway（重检索）；记忆与进化跨本地（Hermes 开发）与 AWS（比赛）两侧。每一层都对应评分表上的一行。

## 3. 全双工语音：Nova Sonic 双向流（观感分的大杀器）

**选型**：比赛日=Nova Sonic（AWS 管家服务）。**自托管/自训路线**（Qwen-Omni 基座选型、数据集清单、T0-T3 数据体量测算、AutoDL 训练方案）见 `docs/VOICE_FULLDUPLEX_RESEARCH.md`。
**Nova Sonic 契约（已按 AWS 官方文档 KB 核实）**：`InvokeModelWithBidirectionalStream` 双向流：持久连接上 JSON 事件双向流动——入站 `contentStart/contentEnd`、`textOutput`、`audioOutput`（base64 lpcm 24kHz 16bit 单声道）、`toolUse`；出站 `textInput`（SYSTEM contentStart 注入系统提示）、`audioInput`、`audioOutputConfiguration`（voiceId + 采样率）。**barge-in 原生支持**：`textOutput` 出现 `{"interrupted": true}` 即用户打断，立即停播让出话轮。声音按风格切换（`available-voices` 页全表：amy/matthew…）。

**voice/ 模块设计**（开发期纯接口 + mock，比赛日接 Bedrock SDK；协议细节已写进 bridge.py 头注释）：

```
voice/
  bridge.py        # Sonic 会话桥：双向事件 ↔ Agent 内核
                   #   toolUse 事件 → 内核四工具 → contentEnd(TOOL) 回注 toolResult
  tts_fallback.py  # 降级链②: 解说文本 → Polly(Zhiyu) 句级合成（作战手册已核，需现场验证）
  caption.py       # 降级链③: 纯字幕流（保底，永不算失败）
  fixtures/*.pcm   # 16k 采样测试音频
```

- **解说流**：CV 事件 → 内核生成 narration → 同时走 字幕(WS) + Sonic 语音输出。语音通道不反向生成内容，保证"说的=字幕的"（专家核对友好）。
- **问答流**：评委语音提问 → Sonic 转写 → 内核（带四工具）→ 语音+字幕回答。全双工体现在：评委可随时打断（barge-in），Sonic 事件流天然支持。
- **风格联动**：styles/ 每包声明 `voice` 字段（Sonic voice id + 语速 + Polly 兜底 voice），切风格=切声音+切人格，一场演示可以"激情解说↔冷静分析"无缝切换。

## 4. 多样化风格系统：人格是数据包

```
personality/
  SOUL.md                    # 解说员人格基座（身份/纪律/输出契约）
  styles/
    passionate.zh.md         # 激情中文：短句/升调/关键球爆发
    calm-analyst.zh.md       # 冷静分析：战术板腔/数据引用密度高
    humor.zh.md              # 幽默：梗+比喻（评委缘好，但禁则最多）
    play-by-play.en.md       # 美式 play-by-play（英文场次备用）
    _voice.json              # 每风格的声音参数（Sonic/Polly voice id、rate、pitch）
```

- 组装 = `SOUL.md + styles/<选包>.md` 拼接注入 system prompt（Claude Code Skills 的渐进披露思想：风格包里可引用 `knowledge/` 知识文件，按需加载不常驻）。
- 风格是**比赛日产品功能**：前端一键切换（人工分观感 + 问答分故事）；也是**评测维度**：cases 按 style × 各跑一遍，rubric 校验风格是否符合包定义（防止"幽默包"讲成事故）。

## 5. SOTA 自迭代：Hermes 路线的工程化

Hermes 的本质洞察：**agent 的成长=文件系统的成长**（memories 累积、skills 自生成、cron 固化习惯）。我们把"成长"工程化为三环闭环（Hermes 已有骨架，`nba-agent-eval.timer` 每晚 03:30）：

```
① 评测环（已跑通）  eval/run_eval.py：cases×styles → LLM-judge → results/
② 挖掘环（learning/mine.py，待建）
   读最新 results → 聚类 failed 项 → 对照对应风格包/工具输出
   → 产出 learning/proposals/<date>-<slug>.md（诊断+补丁建议：改 prompt 某段/加 few-shot/修工具）
③ 固化环（learning/apply.py，待建）
   提案 → 人审（比赛期）/规则门（CI 分数不回退）→ 应用到 personality/ 或 tools/
   → 立即重跑 eval 回归 → 通过则 git commit（prompt 版本化=能力快照）
```

- **跨运行状态**（Hermes notepad 思想）：`learning/state.json` 记录"已学到的教训清单"，每次 eval 前注入 judge 参照，防止同一坑反复踩。
- **自生成知识**：挖掘环可把高频失败模式写成 `personality/knowledge/<topic>.md`（Hermes 自生成 skills 的保守版：生成知识文件，不生成可执行代码——安全边界）。
- **与黄金链路合流**：标注批次的 labels.json 质量信号、FTv4 置信度分布，也进 ①的输入——感知进化与语义进化共用一条 eval 主动脉。

## 6. AWS AgentCore 对齐矩阵（迁移=查表执行；契约细节全部经 aws_kb 向量库核实）

| 本架构 | 开发期（Hermes，现状） | 比赛期（AWS，目标态） | 迁移动作 |
|---|---|---|---|
| 内核载体 | venv + systemd timer | **AgentCore Runtime** 容器（BedrockAgentCoreApp SDK 托管 ：8080） | deploy/Dockerfile → `agentcore deploy/launch` |
| /ping 契约 | stdlib 兜底返回 `{"status":"HealthyBusy"}` | SDK 自动（首个健康响应拍快照，启动预算 120s） | 已对齐 ✓ |
| 调用契约 | POST /invocations {"prompt"} | `invoke_agent_runtime(payload={"prompt"}, runtimeSessionId, qualifier=DEFAULT)` | 已对齐 ✓ |
| 流式 | 同步响应 | entrypoint 改 async+yield = SSE；内核 `agent.stream_async` | runtime/ 加 async 分支 |
| 模型 | DeepSeek（MODEL_PROVIDER=deepseek） | Bedrock `us.anthropic.claude-sonnet-4-6` + Nova Sonic（语音） | 仅环境变量；可用 Strands **ModelRouter** 配降级链 |
| 四工具 | 直读总线文件/HTTP | **AgentCore Gateway** MCP 目标（create_mcp_gateway_target，同名同参） | tools/ 包 schema → Gateway target |
| 会话记忆 | memory/session.py jsonl | **AgentCore Memory**（`MEMORY_<NAME>_ID` 环境变量自动注入 + `get_memory_session_manager`） | session 接口不变 |
| 身份/密钥 | .env（DEEPSEEK_API_KEY） | **AgentCore Identity** + Secrets Manager | 去 .env 化 |
| 语音 | voice/fixtures mock | Nova Sonic 双向流（协议已核实：contentStart/End、textOutput、audioOutput lpcm 24k、toolUse、`{"interrupted":true}` barge-in） | voice/bridge.py 接 Bedrock SDK |
| 知识检索 | similar_plays→本地语料 | Bedrock KB / S3 Vectors 或自建 KB API | KB_API_URL 环境变量 |
| 可观测 | eval/results 落盘 | AgentCore Observability + CloudWatch | 加分项，比赛日顺手开 |
| 前端通道 | CLI 回放 | AG-UI 协议（Runtime 原生：/invocations SSE + /ws）或 WebSocket API | 前端按 AG-UI threadId/runId/messages 发请求 |

> 自打磨增强（可选）：Strands **GoalLoop + JudgeConfig**——"解说必须引用工具事实"设为 goal、judge 用 Nova Lite 评分，循环 max_attempts 后出稿；这是内核级"自我批判"，与我们 learning/ 的离线进化互补。

> 契约细节（事件名、字段、流式语义）一律以 `knowledge_base/aws_kb/` 向量库检索为准——该库由 docs.aws.amazon.com（AgentCore/Nova）+ strandsagents.com 全量爬取构建，`query_aws_kb.py` 可查。

## 7. 内核代码守则（pi 式纪律）

1. `kernel/`（现 commentator/agent.py）**不超过 200 行**：组装（模型+工具+人格）与两个纯函数（build_prompt / parse_narration）。超过即违规，复杂度必须下沉到数据或工具。
2. 工具函数带完整 docstring 签名（strands 由 docstring 生成 schema，Gateway MCP 由同一签名生成——**一份签名三处用**）。
3. 每个模块头部注释写明"比赛日去哪、怎么迁移"。
4. 所有输出 JSON-only、时间戳秒、禁编造三原则进每个工具的失败分支而不是提示词祈祷。

## 8. 比赛日 runbook（D-Day 骨架，ZCode 工序纪律）

- **18:00 拿到考试视频** → 本地 4070/AutoDL 跑 CV 管线 → Annotation 总线落 OSS
- **18:40 前后**：agent 回放全片 → narration 初稿 + Sonic 试配音 → 人工校对官（分工既定）过一遍禁编造红线
- **19:00 自检**：`agentcore invoke` 真实响应 / CloudFront 可开 / CDK synth 零错 / 风格切换可用 / 语音降级链演练
- **19:30 冻结**：只接受文案级微调；架构层不再动
- **20:00 提交**

## 9. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-03 | v2.0 | 全渠道 harness 调研综合；七家各取一长；加入 voice/（Nova Sonic 全双工）、personality/（多风格包）、learning/（三环自迭代）；AgentCore 对齐矩阵；AWS 官方文档向量库建成 |
