# A 组 AgentCore、Harness、Memory 与 RAG 架构评审及目标方案

> 日期：2026-10-07
> 适用项目：`NBA-AWS-CV-Agent`
> 评审对象：A 组解说 Agent、WorldState 消费链、AgentCore Runtime/Gateway/Memory、知识库和比赛日交付路径
> 文档性质：先评审当前实现，再给出可落地的目标架构。附件和仓库文档是参考材料；本文件不把它们描述的目标状态误写成已实现事实。

## 0. 结论先行

A 组现有设计的方向是对的：它已经吸收了 PiAgent 的小循环、Claude Code 的 Skills 和渐进披露、Codex 的工具/审批/上下文纪律、Qoder 的任务规格、Kiro 的 spec-to-verify、DeepSeek harness 的插件化，以及 AgentCore 的 Runtime/Gateway/Memory 物理落地思路。但当前代码仍是“能在本地跑的解说器 + 云端资源骨架”，还不是一条闭合的 AWS 生产 Agent 链。

当前最危险的地方不是模型不够大，而是事实入口和运行时不唯一：

- 默认生产入口优先走 OpenAI 兼容的 DeepSeek 直连，失败才回退 Strands；Bedrock Sonnet 不是唯一主路径。
- 本地工具和 CDK Gateway 工具虽然同名，但参数不同；“同名同参”目前不成立。
- AgentCore Memory 已在 CDK 声明，本地 `session.jsonl` 也存在，但历史不会进入下一轮上下文。
- `similar_plays` 的远端 RAG 是可选 HTTP 端点，未配置时退化为 fixture 上的字符集合相似度；知识库索引没有进入生产链。
- `hero/gatekeeper`、撤回和 `evidence_refs` 不在主解说调用链；生产输出仍主要是 `{t,text}`。
- `agent/commentator` 和 AWS runtime 存在复制关系，容易静默漂移；当前默认总线还是 `bus/default`，并有长驻进程缓存风险。

更好的实现方式是**证据优先的最小 Agent 内核**：

```text
一个 Runtime
一个模型适配器
一个可生成的工具合同
一个短循环
两条检索通道（本场事实 / 背景知识）
三个记忆范围（回合状态 / 会话偏好 / 版本化知识）
一个 ClaimGate
```

Claude Sonnet 4.6 做计划、工具调用和解说表达；Qwen3-VL-235B 做关键帧观察和视觉复核候选；Python 确定性模块做 WorldState、空间场、WindowRace、反事实算术和证据门禁。所有模型都不能直接写事实源。这样既能保留各类 Agent 的长处，又不把比赛日系统变成多 Agent 自由讨论网络。

## 1. 赛事约束如何改变 Agent 设计

本项目的高分点是可视化、内容准确性和人工观感。官方深度数据以事件点位为主，没有可直接使用的逐帧球员轨迹；单机位 CV 的轨迹、脚点、2D/2.5D、Gravity proxy 和反事实必须标记为 derived/proxy/illustrative/hypothesis。Agent 因此不能承担“猜出完整比赛世界”的职责，它要承担的是：

1. 从同一个 `run_id/revision` 读取已审核的世界状态。
2. 选择最能解释画面的一个故事。
3. 用工具补齐证据，不能用语言补齐缺失事实。
4. 将官方字段、观察字段、派生字段和反事实字段用不同语言表达。
5. 把 claim、视觉规格、字幕和音频绑定在一起，撤回时整组失效。

这也是为什么“十个球员各调用一个 LLM”不适合比赛主链。十个虚拟球员可以是确定性状态机和价值函数，只有最终的解说员 Agent 需要调用模型。

## 2. 当前 A 组架构审计

### 2.1 当前调用路径

当前本地路径大致是：

```text
Annotation JSON / bus fixture
  -> agent/commentator/agent.py
  -> direct_client(OpenAI-compatible DeepSeek)
  -> 失败后 Strands Agent
  -> parse_narration
  -> [{"t", "text"}]
```

入口在 `agent/commentator/agent.py`，默认配置在 `agent/commentator/settings.py`；默认模型是 DeepSeek，Bedrock 分支才使用 Sonnet。当前 Agent 注册四个本地工具：`query_events`、`replay_moment`、`official_metric`、`similar_plays`。这条链适合本地回放验证，但不能直接作为比赛日的唯一事实链。

### 2.2 现状与风险表

| 领域 | 当前状态 | 风险 | 目标处置 |
|---|---|---|---|
| 基模 | DeepSeek 直连优先，Sonnet 为环境分支 | 生产模型不唯一，行为和输出 schema 漂移 | 生产只走 Bedrock Sonnet；本地模型仅开发 fallback |
| 视觉模型 | Qwen3-VL 资源存在，但没有严格的 observation 接口 | 视觉模型可能直接写叙事或猜身份 | Qwen 只产候选 Observation，进入编译器和人工/规则门 |
| Harness | Strands Agent + direct client 两套循环 | 调试、延迟、工具调用和错误语义不一致 | 一个 `AgentKernel`，模型和工具通过 ports 注入 |
| 工具 | 本地四工具与 CDK schema 参数不一致 | Gateway 上线后出现 schema 漂移 | JSON Schema 单一来源，生成本地函数和 Gateway 定义 |
| 总线 | 默认 `bus/default`，路径缓存使用 LRU | 长驻 Runtime 可能读旧数据或 fixture | 所有工具必填 `run_id/revision`，无默认事实源 |
| Memory | 本地 JSONL 可写，`history()` 不进入 Agent | 记忆只是日志，不是能力 | AgentCore Memory 只存偏好和会话摘要；回合事实存 RunBundle |
| RAG | 本地向量/LightRAG 文件存在，生产入口为可选 HTTP | 生产常常退化成字符重叠 fixture | 统一 Retrieval Broker，按意图选择 Naive/Graph/Wiki |
| Claim | hero/gatekeeper 已有部分实现，但主链不用 | 数字和因果表达无法机器化撤回 | ClaimGate 变成发布前必经阶段 |
| 语音 | bridge 仍有未实现分支，Polly fallback 未闭环 | 声音和字幕时间轴不一致 | 文本先审计，再 Polly 句级合成；音频是渲染产物 |
| 代码部署 | 本地 `agent/commentator` 与 AWS runtime 有复制关系 | 修一份漏一份 | Runtime 从仓库根构建同一核心包 |
| 评测 | 以 LLM judge 为主 | LLM judge 不能证明证据真实 | 加机器化 evidence、数字、revision、schema 和一致性门 |

### 2.3 当前 AgentCore 资源状态

`aws/cdk/nbaws/agent_stack.py` 已声明 AgentCore Runtime、Memory、Gateway 和四个 Lambda 目标，这说明 AWS 物理方向已经选对。但资源声明不等于生产接线：

- Runtime 环境变量仍指向 `EVENT_BUS_BUCKET + bus/default`，没有强制当前 `run_id/revision`。
- Gateway schema 使用 `kind/metric/player/desc`，本地函数使用 `event_types/name/scope/description`。
- Memory 只被创建，没有看到统一的 `record/retrieve` 适配器被主循环调用。
- Gateway Lambda 使用模块级缓存，发布新 revision 后可能继续读旧对象。
- Docker 运行时只复制一部分 commentator 代码，未把人格、评测和知识检索的版本绑定进 image manifest。

所以答辩中应表述为“AgentCore Runtime/Gateway/Memory 的 AWS 资源骨架已设计并部分实现，生产证据链正在收敛”，不能表述为“AgentCore 已完成全部验收”。

## 3. 基模选择与分工

### 3.1 推荐分工

| 能力 | 模型/组件 | 是否进入事实源 | 原因 |
|---|---|---:|---|
| 解说计划、工具选择、中文表达、评委问答 | Claude Sonnet 4.6（Bedrock） | 否 | 推理和中文表达稳定；可通过 WorkloadRole 调用 |
| 关键帧视觉观察、号码/裁判/球/战术候选复核 | Qwen3-VL-235B | 否 | 充分利用视觉大模型，批量复核不阻塞主循环 |
| 目标、姿态、跟踪、几何、空间、WindowRace | YOLO/ByteTrack + Python | 是（Observation/derived） | 可重复、可测试、可回源 |
| 反事实分数、贡献归因、ClaimGate | Python 规则和数值模块 | 是（derived/hypothesis） | 不让语言模型编造数字和概率 |
| 文本转语音 | Polly | 否 | 句级、可审计、易降级 |
| 本地开发和离线回放 | DeepSeek/OpenAI-compatible（可选） | 否 | 只用于速度和成本，不代表比赛生产行为 |

不要用 Qwen3-VL 直接生成最终解说，也不要让 Sonnet 直接读原视频并自行推断空间。视觉观察和语言解释应该通过结构化 Observation/Claim 连接。

### 3.2 模型路由规则

模型选择写入 `ModelPolicy`，由运行模式决定：

```yaml
mode: competition|rehearsal|offline_eval|qa
planner:
  competition: bedrock:global.anthropic.claude-sonnet-4-6
  rehearsal: bedrock:global.anthropic.claude-sonnet-4-6
  offline_eval: configured_local_or_bedrock
vision:
  keyframe_review: qwen:qwen3-vl-235b-a22b
voice: polly
max_tool_calls: 6
allow_background_rag: true
allow_counterfactual: true
```

比赛模式禁止动态切换到一个未验证的模型；Bedrock 失败时降级到模板解说和字幕，不把未验证的本地模型偷偷替换进最终成片。

模型白名单和文本 Converse smoke test 不能等同于视觉链路已验收。Qwen3-VL 的真实 JPEG/关键帧请求、响应格式、延迟和图像权限必须单独通过 `vision_e2e` Gate；在该 Gate 通过前，manifest 将视觉能力标记为 `UNVERIFIED`，Agent 只能使用已有 Observation 或降级到规则层。

## 4. 目标 Harness：PiAgent 式最小核心

### 4.1 核心思想

保留一个可读的循环，复杂性放入合同、工具和数据包，而不是在代码中堆多个 Agent：

```python
def run_turn(request, runtime):
    ctx = context_builder.build(request, runtime.run_bundle)
    for _ in range(runtime.policy.max_steps):
        proposal = runtime.model.respond(ctx)
        if proposal.kind == "tool_call":
            result = runtime.tools.invoke(proposal.tool, proposal.arguments)
            ctx = context_builder.append_tool_result(ctx, result)
            continue
        if proposal.kind == "claim_draft":
            verdict = runtime.claim_gate.validate(proposal.claims, ctx)
            if verdict.ok:
                return runtime.emitter.emit(proposal, verdict)
            ctx = context_builder.append_rejection(ctx, verdict)
            continue
        return runtime.emitter.degraded("invalid_model_output")
    return runtime.emitter.degraded("step_budget_exceeded")
```

内核只做六件事：解析请求、构造上下文、调用模型、调用工具、验证 claim、输出结构化结果。它不包含球场数学、向量数据库驱动或 AWS SDK 细节。

### 4.2 从各家 Agent 吸收什么

| 参考系统 | 取其长处 | 不照搬的部分 |
|---|---|---|
| PiAgent | 一个短循环、工具是函数、模型可替换 | 不把事实读取交给任意 shell 工具 |
| Claude Code | Skills、渐进披露、hooks、子任务隔离 | 不在比赛日启动不可控的多 Agent 子树 |
| Codex | 结构化工具、上下文压缩、验证和权限边界 | 不把代码执行工具开放给解说 Agent |
| Qoder | 任务规格、阶段计划、完成条件 | 不让模型自行修改生产代码 |
| Kiro | spec → implementation → verification | 只把 verification 变成 ClaimGate 和 GateReport |
| DeepSeek harness | 插件化、CLI/HTTP/SDK 同核 | 不保留 direct client 与 Strands 两套生产循环 |
| Hermes | 人格文件、会话记忆、经验沉淀 | 只允许人审后固化知识，禁止自动改生产代码 |

最终形态不是“把所有功能都加入”，而是“同一内核根据 mode 加载不同的 data pack”。

### 4.3 Harness 目录建议

```text
agent/core/
  kernel.py             # 单循环，目标 < 250 行
  policy.py             # mode、预算、权限、降级
  model_port.py         # Converse/本地 adapter
  tool_port.py          # 本地函数/MCP Gateway adapter
  context.py            # context packet、压缩、引用
  claims.py             # CandidateClaim / ClaimGate
  output.py             # Narration / Answer / Degraded
agent/contracts/
  world_state.v1.json
  tool_schemas.v1.json
  claim.v1.json
  retrieval_result.v1.json
agent/packs/
  soul.md
  styles/calm.zh.md
  styles/passionate.zh.md
  skills/narrate_event.md
  skills/explain_space.md
  skills/answer_evidence.md
```

本地 CLI、AgentCore Runtime 和离线评测都导入 `agent/core`；AWS 镜像从仓库根目录构建，消除 `agent/commentator` 与 `aws/agent-runtime` 的复制漂移。

## 5. Tool List：少而强、事实与背景分离

对外工具不应超过十个。每个工具必须要求 `run_id` 和 `revision`，返回统一 envelope：

```json
{
  "ok": true,
  "run_id": "run_...",
  "revision": "r0007",
  "source": "official|observed|derived|background",
  "evidence_refs": ["frame:seg_02/184", "packet:event_17"],
  "data": {},
  "warnings": []
}
```

### 5.1 比赛事实工具

| 工具 | 参数 | 作用 |
|---|---|---|
| `get_run_context` | `run_id, revision` | 返回视频、比赛、模型、发布状态和证据等级 |
| `query_world_state` | `run_id, revision, t0, t1, fields[]` | 查询比分、时钟、球员、姿态、身份和 freshness |
| `query_events` | `run_id, revision, t0, t1, types[]` | 查询投篮、传球、挡拆、协防和镜头事件 |
| `query_official_metrics` | `run_id, revision, player_ref, metric_names[]` | 只读官方 xFG/Gravity/Leverage；不存在就返回 null |
| `query_spatial_slice` | `run_id, revision, t0, t1, layer` | 查询脚点、空间场、Gravity proxy、WindowRace |
| `get_claim_evidence` | `run_id, revision, claim_id` | 返回 claim 的帧、字段、公式、置信度和来源 |

### 5.2 解释和背景工具

| 工具 | 参数 | 作用 |
|---|---|---|
| `validate_claim` | `run_id, revision, claim` | 机器检查数字、时间、单位、provenance 和语言限制 |
| `retrieve_background` | `query, mode, team?, season?, k` | 从 Naive/Graph/LLMWiki 检索背景，绝不覆盖本场事实 |
| `render_evidence_view` | `run_id, revision, evidence_refs, layer` | 生成可视化证据卡或短片任务，返回 artifact URI |

`render_evidence_view` 是受限的副作用工具，只能创建临时 artifact；发布和删除由后端编排器执行，解说 Agent 没有任意写 S3、执行 shell、修改数据库或部署 CDK 的权限。

### 5.3 工具合同生成规则

`agent/contracts/tool_schemas.v1.json` 是唯一来源：

```text
JSON Schema
  -> 本地 Python adapter 参数检查
  -> AgentCore Gateway ToolSchema
  -> TypeScript/前端请求类型
  -> 合同测试 fixtures
```

CI 必须检查本地 schema 与 CDK 生成的 Gateway schema 相等；任何 `kind`/`event_types`、`metric`/`name` 之类漂移都直接失败。

## 6. Memory 设计：三种记忆不能混在一起

### 6.1 回合状态（Ephemeral Run Context）

这是一次视频分析的工作集，不进入长期记忆：

```json
{
  "run_id": "run_...",
  "revision": "r0007",
  "selected_event": "event_17",
  "candidate_claims": ["claim_3", "claim_4"],
  "retrieval_ids": [],
  "tool_budget_left": 3
}
```

它必须来自 RunBundle，不能由 AgentCore Memory 恢复。新 revision 必须从头建立工作集。

### 6.2 会话记忆（AgentCore Memory）

AgentCore Memory 只存：

- 用户选择的语言、风格、解说长度和是否显示代理层。
- 用户最近查看的 `run_id/revision` 和 claim。
- 评委在本次问答中明确的展示偏好。

它不存比分、球员位置、xFG 数字或模型猜测；这些内容必须从当前 RunBundle 工具实时读取。每次会话读取后还要做 `revision` 一致性检查。

### 6.3 长期知识（Versioned Knowledge）

NBA 规则、球队战术、指标定义、历史回合和解说风格示例属于版本化知识库，不放进 AgentCore Memory。它们由 RAG 处理，并在结果中返回 `corpus_id/index_version/source_uri`。

当前本地 `session.jsonl` 可作为开发 adapter，但必须和 AgentCore Memory 共享同一个 `MemoryPort`；`history()` 必须真正参与上下文构造，否则它只是日志文件。

## 7. Context Engineering：把大模型限制在正确问题内

### 7.1 五段上下文包

每次调用 Sonnet 只组装五段内容：

1. **System contract**：身份、证据等级、禁编造、输出 JSON schema 和语言风格。
2. **Mode policy**：`narration`、`qa`、`evidence_explain` 或 `degraded` 的工具预算和允许字段。
3. **Current state packet**：从 WorldState 精选的时间窗、事件、球员和官方字段。
4. **Evidence packet**：候选 claim 的引用、帧号、公式、置信度和可说/不可说列表。
5. **Background packet**：最多少量带来源的 RAG 片段；只作为背景，不能覆盖前四段。

不把整场 JSON、全部追踪点、全部知识库和原始视频塞进 prompt。先用确定性筛选器压缩，再让模型选择故事。

### 7.2 结构化模型输出

```json
{
  "kind": "tool_call|claim_draft|answer|degraded",
  "intent": "narrate|explain|compare|qa",
  "tool": null,
  "arguments": {},
  "claims": [{
    "claim_id": "claim_3",
    "text": "弱侧球员的移动为底角创造了一个可用窗口。",
    "evidence_refs": ["frame:seg_02/184", "spatial:field_000184"],
    "provenance": "derived_proxy",
    "certainty": "estimated"
  }],
  "answer": null
}
```

模型不能返回自由散文作为生产中间结果。解析失败、工具超时、证据不足或 claim 被 Gate 撤回时，统一进入降级输出。

### 7.3 上下文压缩与防污染

- 工具结果只保留字段和证据引用，不把重复 JSON 再放回上下文。
- 同一 `claim_id` 的拒绝原因保留一条，避免模型重复尝试。
- 历史会话只注入偏好摘要，不注入旧比赛事实。
- RAG 片段和本场事实使用不同 XML/JSON 区段和不同 provenance 字段，避免背景知识覆盖当前比分。
- 不记录或回放隐藏思维链；只记录结构化 plan、tool_call、verdict 和最终解释。

## 8. RAG：Naive、GraphRAG 与 LLMWiki 如何组合

### 8.1 两条检索通道

```text
Evidence lane（当前回合）
  RunBundle -> query_world_state/query_events/query_official_metrics/query_spatial_slice
  不能走 RAG，不能返回相似文本代替事实

Background lane（知识与类比）
  S3 corpus -> Naive Vector / GraphRAG / LLMWiki
  只返回带来源的背景片段
```

“本场事实”与“篮球知识”必须从工具层就分开，而不是靠 prompt 提醒模型区分。

### 8.2 三种知识层的职责

| 层 | 适合的问题 | 实现建议 | 比赛日地位 |
|---|---|---|---|
| Naive RAG | 指标定义、规则、战术概念、历史文本关键词 | bge-m3/兼容 embedding + S3 JSONL；可迁移 OpenSearch Serverless | 低风险背景增强 |
| GraphRAG | “谁与谁、哪种挡拆、哪类空间变化、哪些证据相连” | 离线抽取实体/关系；先用 JSON adjacency/SQLite，权限稳定后再 Neptune/OpenSearch graph | 解释复杂关系，不能阻塞主链 |
| LLMWiki | 稳定、人工审核的 NBA 概念卡、球队风格卡、指标词表和解说模板 | 每张 card 有版本、来源、审核者、适用范围；S3 + 向量索引 | 最安全的表达背景 |

当前仓库的 `knowledge_base/scripts/build_aws_kb.py`、`index_lightrag.py` 和 `query_aws_kb.py` 可以作为离线建库资产，但它们还不是生产 RAG。第一版不要为 GraphRAG 临时引入复杂数据库：先把图结果导出为带版本的 JSON/SQLite，挂在 `retrieve_background(mode=graph)` 后面；只有在查询质量和 AWS 权限实测稳定后再接 Neptune 或 OpenSearch graph。

### 8.3 Retrieval Broker

Agent 不直接接三个数据库，只调用一个 `retrieve_background`。Broker 按意图和 filters 选择路径：

```python
def retrieve_background(query, mode="auto", filters=None, k=4):
    intent = classify_background_intent(query)
    if mode == "auto":
        mode = {"definition": "wiki", "similar_play": "naive",
                "relation": "graph", "aws_question": "naive"}[intent]
    hits = backend[mode].search(query, filters=filters, k=min(k, 4))
    return rerank_and_pack(hits, max_chars=3200, require_provenance=True)
```

Broker 的输出：

```json
{
  "source": "background",
  "mode": "graph",
  "corpus_id": "nba_tactics_20261007",
  "index_version": "kg-12",
  "results": [{
    "text": "……",
    "source_uri": "s3://.../card/spacing-001.md",
    "entities": ["screen", "weak_side"],
    "score": 0.81
  }]
}
```

RAG 结果不能带有当前回合的比分、距离、xFG 或确定性因果；如果文本中出现这类数字，只能作为“背景示例”，不能进入 `ClaimGate` 的 current evidence 集合。

## 9. AgentCore 目标拓扑

```mermaid
flowchart LR
  UI[CloudFront Web / API Gateway]
  R[AgentCore Runtime / AgentKernel]
  M[AgentCore Memory / 偏好与会话摘要]
  G[AgentCore Gateway / MCP tool targets]
  F[Fact Lambdas / RunBundle read-only]
  K[Retrieval Lambda / Naive-Graph-Wiki broker]
  B[Bedrock Sonnet 4.6]
  Q[SageMaker batch / Qwen3-VL observation]
  S[(S3 immutable RunBundle)]
  D[(DynamoDB revision/publish)]
  P[Polly]
  UI --> R
  R --> B
  R --> M
  R --> G
  G --> F
  G --> K
  F --> S
  F --> D
  K --> S
  Q --> S
  R --> P
```

### 9.1 Runtime

Runtime 只包含 AgentKernel、Bedrock ModelAdapter、ToolAdapter、MemoryAdapter、ContextBuilder 和 ClaimGate client。它不在请求中运行 CV、不读取原始视频、不启动训练任务。

### 9.2 Gateway

Gateway 只暴露经过 schema 检查的工具。Fact Lambda 默认只读 S3/DynamoDB；Retrieval Lambda 只读已构建索引；render 工具只能提交受限的 Step Functions task。每个工具都把 `run_id/revision` 回显在返回值中。

### 9.3 Memory

AgentCore Memory 的 session id 与前端 thread id 绑定，记忆条目只保存偏好和当前 revision 指针。若用户换了视频或 revision，Runtime 清空工作集并重新查询事实。

### 9.4 Bedrock 与权限

区域固定 `us-east-1`。模型调用从 AgentCore Runtime 的 WorkloadRole 进入 Bedrock；本地 ParticipantRole 不作为生产模型调用路径。CloudWatch 记录模型、工具、revision、延迟和 Gate verdict，但不记录完整敏感 prompt 或隐藏思维链。

## 10. A 组与其它小组的接口

A 组不拥有 CV 模型训练和渲染像素，A 组拥有的是事实消费、Agent 和证据合同：

```text
B/CV 组
  -> Observation / WorldState / SpatialField / TacticalEvent
A 组
  -> Claim / CommentaryPlan / Tool / Memory / AgentCore / GateReport
C/解说与渲染组
  <- VisualSpec / narration / audio / evidence refs
```

唯一集成键是 `run_id + revision + occurrence_id`。A 组不能直接读取随意的 `tracks.jsonl`、本地 fixture 或当前目录下的旧结果。

## 11. 目标调用流

### 11.1 生成解说

```text
1. backend 创建 run_id/revision
2. world compiler 发布已审核 RunBundle
3. AgentKernel 读取 run_context
4. deterministic selector 找到候选黄金回合
5. Sonnet 选择需要的事实工具
6. 工具返回 WorldState/官方指标/空间片段
7. Sonnet 提交 CandidateClaim
8. ClaimGate 校验证据、数字、单位、provenance 和新鲜度
9. Sonnet 依据 verdict 生成 CommentaryPlan
10. renderer 生成 VisualSpec，Polly 生成音频
11. QA 通过后发布同一 revision
```

### 11.2 评委问答

```text
用户问题
  -> 意图路由：本场事实 / 证据解释 / 背景知识
  -> current facts 走 WorldState tools
  -> background 走 Retrieval Broker
  -> Sonnet 组织答案
  -> 引用 claim/frame/corpus source
```

问题“这一句来自哪一帧”不能走 RAG，必须走 `get_claim_evidence`；问题“什么是 Gravity”可以走 LLMWiki；问题“为什么弱侧拉开有价值”可以走 GraphRAG + 当前 `query_spatial_slice`，但当前证据优先。

## 12. 降级策略

降级不是异常后临时改 prompt，而是固定的 Policy：

```text
A  完整：WorldState + spatial + claim gate + Sonnet + Polly + evidence view
B  无 Qwen：WorldState + 规则空间 + Sonnet + Polly
C  无 Sonnet：WorldState + 模板化解说 + Polly/字幕
D  无空间层：官方点位 + 基础视觉叠加 + 可回源数据卡
E  仅页面：视频、官方字段、revision 和证据状态
```

RAG 失败不影响本场事实；Memory 失败不影响当前回合；Polly 失败不影响字幕和成片；AgentCore 问答失败不影响预渲染视频。每个降级状态显示在页面角标和 GateReport 中。

## 13. 实施路径

### P0：一条生产路径

1. 改正数据表述：统一写“骨骼数据”，不写不存在的特定来源。
2. 将 Bedrock Sonnet 设为比赛生产唯一 planner；删除生产路径的 direct-client 优先级。
3. 建立 `agent/contracts`，从 JSON Schema 生成本地工具和 CDK Gateway schema。
4. 所有工具强制 `run_id/revision`；取消 `bus/default` 默认事实源和长驻缓存。
5. 把 `evidence_refs/kind/claim_ref` 接入 narration、VisualSpec、字幕和音频。
6. 实现 AgentCore Memory adapter，并明确只存偏好/摘要。
7. Runtime 镜像从仓库根构建同一份核心包；不再复制 commentator 代码。

### P1：证据优先 Agent

1. 上线 6 个事实工具、`validate_claim` 和 `get_claim_evidence`。
2. 将 hero/gatekeeper 接回生产链，数字守门从 `make_demo.py` 移到统一 ClaimGate。
3. 让 CloudFront 页面、AgentCore 和渲染器读取同一已发布 revision。
4. 加入结构化计划、工具预算、超时、重试和降级。
5. 用 20 秒黄金回合跑通“查事实 → 解释空间 → 显示被忽略贡献者”。

### P2：RAG 与视觉复核

1. 先部署 Naive RAG + LLMWiki card；以 `retrieve_background` 为唯一入口。
2. 离线构建 GraphRAG JSON/SQLite，验证关系问题后再考虑 Neptune/OpenSearch graph。
3. SageMaker 批量调用 Qwen3-VL 做关键帧观察，Observation 经过规则和人工抽检后才进入 RunBundle。
4. 增加 RAG precision@k、citation coverage、知识版本回归和误污染测试。

### P3：比赛后增强

- AgentCore Observability 与完整 CloudWatch trace。
- 多回合比较、有限 Shapley、风格 A/B、知识飞轮。
- 将确实稳定的 GraphRAG 和反事实服务拆为独立 CPU 服务。

## 14. 验收标准

| Gate | 验收条件 |
|---|---|
| Model | 生产请求只使用已配置的 Sonnet model id；失败时进入固定降级 |
| Contract | 本地 tool schema、Gateway schema、前端类型和 fixtures 一致 |
| Revision | 缺少 run/revision 的事实工具调用一律拒绝；页面/Agent/视频 hash 一致 |
| Evidence | 100% 可播数字有 evidence_refs；无证据数字为 null 或不播 |
| Memory | 新会话可恢复偏好；旧比赛事实不会污染新 revision |
| RAG | 背景结果返回 corpus/index/source；不会覆盖当前事实；无索引可降级 |
| Claim | claim 撤回时字幕、音频和视觉图层一起失效 |
| Runtime | AgentCore `/ping`、`/invocations`、Gateway tool call、Memory record/retrieve 均有真实调用证据 |
| UX | 问“发生了什么、为什么、来自哪一帧”分别走正确工具，回答带可点击证据 |
| Latency | 先以基线测量；比赛模式限制工具调用次数和总超时，超时自动降级 |

## 15. 最终判断

A 组不应继续增加新的 Agent 框架或让每个球员各自运行一个大模型。更好的路线是：

```text
确定性 WorldState 是地基
AgentCore Runtime 是唯一入口
Sonnet 是唯一生产 planner/narrator
Qwen 是视觉观察员
Gateway 是唯一工具 transport
AgentCore Memory 只记偏好
RAG 只提供背景
ClaimGate 决定什么能说
Pi 式短循环负责把它们串起来
```

这套结构同时满足 AWS 生态、比赛评分和工程可控性：评委看到的是一个真正调用 AgentCore 的解说 Agent，页面和视频有清晰的空间解释，数字和来源可回查，RAG 能讲清战术背景，模型失效时仍能交付，而系统内部没有难以调试的多 Agent 黑盒网络。

## 16. 关联文件

- [`docs/architecture/2026-10-07-篮球世界模型与Gravity战术Agent技术架构.md`](2026-10-07-篮球世界模型与Gravity战术Agent技术架构.md)
- [`agent/ARCHITECTURE.md`](../../agent/ARCHITECTURE.md)
- [`aws/cdk/nbaws/agent_stack.py`](../../aws/cdk/nbaws/agent_stack.py)
- [`agent/commentator/agent.py`](../../agent/commentator/agent.py)
- [`agent/commentator/tools/__init__.py`](../../agent/commentator/tools/__init__.py)
- [`knowledge_base/README.md`](../../knowledge_base/README.md)
- [`docs/WORLD_STATE_SCHEMA.md`](../../WORLD_STATE_SCHEMA.md)
- [`docs/DATA_CONTRACT.md`](../../DATA_CONTRACT.md)
