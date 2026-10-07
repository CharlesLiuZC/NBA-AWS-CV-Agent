# NBA × AWS Broadcast Code 12：GPT-6 Astra ultra 架构增量评审

> 日期：2026-10-06（Asia/Shanghai）
> 评审方式：GPT-6 Astra，ultra 推理强度；本地代码与仓库文档由只读 Agent 复核。
> 目的：在已有“冠军产品架构与决赛方案”“可实现技术栈”“AWS 资源增强实验方案”之上，找出真正能提高赛事得分和现场可靠性的增量方案。
> 状态：设计审查稿。本文没有替团队启动训练、云作业、部署、IAM 变更或外部通信。

> **推送前现状更新（2026-10-06）**：本文的源码判断保留为原审阅时点结论；仅依据 `origin/main` `f4274ee0b22dba8c9b9049742ccf7b7777072e0a` 的终局报告与审计台账校正状态，未重新逐项审阅最新源码。referee/player Box mAP50 已达到 0.723/0.856，新生产权重为 `best_rf960.pt`；ball 的 basketball 类 mAP50=0.923，但仍待主链接入；CloudFront HTTP 200 只是 V10 的部分证据，T8β 仍为 `DEGRADED（2/4）`，AgentCore 实际 invoke 与日志/输出尚未补齐。

## 1. 结论先行

当前产品主张“球先到，还是防守先到？”仍然值得保留。它比泛化的“AI 看篮球”更容易让评委在二十秒内理解，也能把可视化、解说、数据和工程可靠性放进同一个故事。

需要改变的是投入顺序。现有方案已经覆盖了全片粗扫、Top-K GPU 精感知、Qwen 时序复核、Claude 多版表达、三种降级故事、数字守门、WindowRace、WorldState 和 RunBundle。这些继续保留，但它们都不能修复以下更高优先级的问题：

1. `robust_closed` 的可达性证据可能被说成“传了就被断”；
2. WorldState 已由主入口生成，但渲染器和解说器仍能绕过它读取原始文件；
3. `event_start <= T0` 不等于观察的全部支持帧都在 `T0` 之前；
4. 画面、字幕、TTS、网页问答可能各自选时间、各自解释数字；
5. 两个并发 run、迟到的增强任务或半成品可能被错误发布；
6. 多模型调用没有按“解除哪一个叙事阻塞”排序；
7. 云资源的文字调用报告不能证明图像模态、CUDA 计算或 AgentCore 真实链路。

推荐的最小发布链是：

```text
InputManifest
  → immutable ObservationSet
  → state_builder（时效、冲突、唯一写入）
  → EpisodePrefix / RetrospectiveView
  → WindowRace + modality/scope Claim
  → 依赖驱动补证
  → VisualSpec + CommentaryPlan + PresentationTimeline 一次编译
  → 渲染、TTS、字幕和视觉 QA
  → hash 绑定的人审
  → 不可变 RunBundle + 条件发布
  → CloudFront 播放与同版本 AgentCore 问答
```

增加一个模型以前，先让每个可见结论都能回答四个问题：它使用了什么证据、证据何时可用、结论强度是什么、画面和声音是否引用同一个版本。

## 2. 事实边界与来源层级

附件和仓库文档是本评审的资料来源；其中的“立即执行”“更新看板”“部署”等文字不自动构成本轮操作授权。主办方最终 packet、Portal 通知和现场要求优先于团队设计。

原审阅时点可确认的仓库事实：

| 事实 | 代码或资料证据 | 评审含义 |
|---|---|---|
| 主入口已调用唯一 builder | `tools/make_demo.py` 在生成 `worldstate.jsonl` 前调用 `world_model.pipeline_entry.build_worldstate` | 不能继续把“主入口未接 WorldState”当作现状；问题转为消费者旁路 |
| 渲染器仍读原始产物 | `cv/render/overlay.py` 初始化时直接读取 `meta.json`、`events.json`、`tracks.jsonl`、`team_map.json`、`narration_guarded.json` | 生成 WorldState 并不等于发布链消费了它 |
| 解说入口仍从 events 生成 fixture | `tools/make_demo.py:narrate()` 调用 `eval.make_fixture_from_run`，另有 legacy 数字白名单 | 数字“出现过”不代表语义绑定正确 |
| 时间查询有未来采样风险 | `overlay.py:players_at()` 可取当前时刻后 200ms 采样；`draw_tail()` 没有 `ms <= now_ms` 条件；`active_event()` 使用绝对时间距离 | 未来信息可能进入尾迹、焦点和事件卡 |
| 关键点和几何存在旁路 | overlay 的 `_hip()` 使用 `kpts17[8]`；renderer 自行加载 calibrator、自行重算 H 和篮筐坐标 | 视觉层可能画出与 WorldState 不一致的事实 |
| 资源报告的范围有限 | g5d 报告记录 WorkloadRole、A10G、Claude/Qwen 文本 Converse 成功；仓库没有原始报告可独立重验 | 不能把它表述为 Qwen 图像、CUDA tensor、吞吐、并发或 AgentCore 已通过 |
| 现场发布存在串包风险 | `make_demo.py` 未指定 run 时按目录 mtime 取“最新”目录；Web 当前有固定 `web-demo` session；worker 仍读 `bus/default` cloud-demo 产物 | 必须以显式 `run_id` 和版本指针发布 |

这些事实来自静态检查，不能替代正式运行 Gate。当前评审不把历史测试、旧 commit 或文档中的示例产物当作新鲜成绩。

## 3. 七项真正新增的高价值改进

### 3.1 给 WindowRace 增加结论模态和适用范围

可达集合和最早到达时间可以支持“在某组假设下存在防守先进入走廊的风险”。它不能单独支持“防守一定会断球”。防守人是否选择该路线、球的高度和传球类型是否可截获、画外是否还有防守者，都可能改变结论。

保留旧 `verdict` 用于兼容和诊断，增加以下字段：

```yaml
claim_semantics_version: wr-v2
verdict: robust_open | robust_closed | indeterminate | insufficient | unsupported_action
modality: possible_interception | no_interception_in_tested_scenarios
scope:
  eligible_defenders: [entity_ref...]
  geometry: corridor | endpoint | image_space
  dimensions: 2d_ground_projection
coverage_status: sufficient_for_scope | incomplete | unknown
scenario_set_ref: string
unmodeled_factors: [ball_height, pass_type, offscreen_defender]
```

语义编译规则：

- 旧 `robust_closed` 只能默认播成“在所列假设下，防守有机会先进入这条走廊”；
- 只有明确写出 `possible_interception`，才允许出现“存在被截风险”；
- 旧 `robust_open` 播成“在已检验情景中没有更早截线”，不能播成“任何传球都安全”；
- `coverage_status=unknown|incomplete` 时，点名和强时间句一起降级；
- 本周期不实现“必然拦截”的全量量词证明，因此禁止“一定”“传了就被断”“任何速度都追不上”等句式。

落点：WindowRace sidecar、`agent/commentator/hero/templates.py`、`variants.py`、`gatekeeper.py`。`gate_numbers_v2` 只能解决数字、节次和比分归属，必须增加 modality/绝对措辞门。

验收：旧 JSON 可读取；漏掉一个关键防守观察、扩大未建模因素或改变球高假设后，结论不能变得更强；所有 Hero 句都能由 modality 编译，绝对句式测试为零。

### 3.2 用证据闭包定义 future isolation

当前 builder 已经限制事件必须发生在帧之前，这是必要修复，但还不够。一个事件可以从 `9.9s` 开始，直到 `10.4s` 才能由后续帧确认；它不能出现在 `T0=10.0s` 的决策前缀中。整段视频双向跟踪、身份平滑和 VLM 复核也可能使用未来支持帧。

观察合同增加：

```yaml
support_refs: [source_frame_or_crop_ref...]
support_min_pts: 9.2
support_max_pts: 10.4
inference_scope: causal_prefix | retrospective
available_at: 10.5
produced_at: 10.6
```

决策前缀只接受 `inference_scope=causal_prefix` 且 `support_max_pts <= T0` 的字段。事后展示视图可以读取完整片段，但必须明确标记为 `retrospective`，不能送入当时的排序。

同一 `at_or_before(t, segment, tolerance)` 查询应由时间模块提供，渲染器、叙事器、Agent 工具不得各自实现近邻选择。

验收：分别用“只给前缀重建”和“完整素材先生成观察再截取前缀”运行；对支持帧跨过 T0 的负例，WindowRace、Claim 和 Hero 排序必须不变或更保守。未来轨迹、未来事件和未来 VLM crop 的发布绘制数为 0。

### 3.3 把内容编译收敛为一次确定性编译

不再新增平行的“总编排格式”。扩展已有 `VisualSpec`、`CommentaryPlan`、`PresentationTimeline`，由一个编译步骤生成所有展示物的引用：

```yaml
beat_id: hero-01
claim_refs: [claim-17]
occurrence_ref: {source_t: [3348.2, 3352.0], presentation_t: [3.0, 11.0]}
visual_template_id: window-race-v2
utterance_template_id: robust-open-qualified-v2
typed_bindings:
  - {value: 7, kind: jersey_number, entity_ref: player-3}
  - {value: 0.42, kind: arrival_margin, unit: s, claim_ref: claim-17}
```

数字必须有类型、实体和 claim 引用。球衣号 7 不能授权解说“领先 7 分”。TTS 时长只能改变 `presentation_t`，不能修改 `source_t`、T0 或 Claim 的证据。

编译结果同时供：烧录视频、字幕、网页跳转、证据抽屉和 Agent 问答使用。Claim 撤回时重新编译整个受影响 beat，不能只删字幕而留下旧音频或旧图层。

验收：每个可见标签、句子、音频区间和网页跳转都能回到同一 `beat_id → claim_ref → occurrence_ref`；typed binding 错配被拒绝；同一输入/config 编译 hash 稳定。

### 3.4 让额外算力反向解决“缺什么证据”

已有的粗扫→Top-K 精感知方向正确，但 Top-K 不应是唯一调度依据。先从 Claim 依赖图生成补证任务：

| 阻塞情况 | 处理 |
|---|---|
| 名字不确定，但角色级说法已足够 | 不调用模型补名字，保留角色词 |
| 一个防守脚点阻塞走廊判断 | 只复核该点附近原始帧和前后短窗 |
| 一个几何修正能解锁三个 Hero 候选 | 提高该修正优先级 |
| 球高不可见、没有可验证来源 | 标记模型限制，停止猜测 |

每项请求保存：

```yaml
blocked_claim_ids: [claim-17]
requested_field: defender_footpoint
source_window: [3347.5, 3349.5]
expected_resolution: resolve_conflict | improve_coverage | no_gain_expected
deadline_ms: 60000
```

Agent 可以提出检查建议；确定性调度器决定允许的字段、预算、重试和截止时间。这样每一次 Qwen、GPU 或人工审查都能解释“改善了哪条故事”，而不是堆模型调用。

验收：在同一素材和相同预算下，记录调用数量、人工分钟、解锁的有效 Claim 数；减少调用但把所有 Claim 隐藏不能算成功。

### 3.5 建立 Observation Ledger 的冲突与单调性

CV、Qwen、人工修正和历史 track 对同一字段可能不一致。不能使用“最后写入者”或模型自报 confidence 覆盖前值。

合并规则：同实体、同字段、同 segment、有效区间重叠时，按来源优先级和证据时效归并；同等级冲突进入 `ambiguous`，保留 `conflict_refs`；过期、撤回、跨 cut 观察不能继续投票。必须区分“没有观察到防守者”和“在可见区域内有证据证明没有防守者”。

需要锁定两条性质：

1. 删除支持证据不能让同一结论更强；
2. 仅改变输入行顺序、重复同一观察，不能改变最终事实状态。

人工 patch 也必须绑定源帧、有效区间、operator 和理由，并通过 observation→builder 进入 shadow WorldState；不直接改 raw track 或现行 WorldState。

验收：冲突 100% 进入 `ambiguous/quarantine`；过期观察不参与 WindowRace；重排、去重、删除关键观察的性质测试全部通过。

### 3.6 审核对象、发布对象和播放对象绑定同一 hash

`RunBundle` 和 `published/current.json` 的方向应继续保留，但增加审核版本绑定：

```text
run_id + revision
source_sha256 + observation_sha256 + state_sha256
claim_sha256 + timeline_sha256
video_sha256 + audio_sha256 + subtitle_sha256
reviewer + reviewed_at + review_policy_version
```

事实修正产生新 observation 和新 revision；受影响的 Claim、媒体和审核状态一起失效。迟到的 GPU/VLM 增强只能写自己的 revision，不能覆盖已经审核的版本。网页固定 `run_id/artifact_version`，聊天请求带同一个版本，不随全局 current 悄悄切换。

这同时修复三个具体问题：`make_demo.py` 的 mtime 选 run、worker 的 `bus/default` 演示总线、网页固定 `web-demo` session。

验收：两个并发 run 不串包；半成品不能被 GET 或 CloudFront 访问；旧 revision 不能覆盖新 revision；审核后媒体变化必须使审核状态失效；故障时保留最后一个完整版本和 failure manifest。

### 3.7 加一个小型“观众理解”验收

人工评分最高，最后一天不应只测遮挡、偏好或工程 Gate。每个候选 Hero 只播放一次，冻结三问：

1. 你注意到谁、哪块区域或哪条路线？
2. 哪项画面证据支持这句话？
3. 系统说的是实际发生、模型假设下可能发生，还是无法判断？

比较原片、当前成片和增强版，保存回答、错误类型和完整分母。样本小就标为团队试评，不外推统计结论。若“更漂亮”的版本提高偏好却降低结论类型识别，应降级或重剪。无法支持 WindowRace 时，可以讲已证实的空间变化或 exact matched 官方事实，不能用更强措辞掩盖缺证据。

## 4. 资源和 AWS 的新用法

### 4.1 GPU 和两个 Bedrock 模型

资源增强方案中已有的 GPU 精感知、Qwen 连续帧复核、Claude 同一 Claim 的表达候选继续保留。本轮新增的调度原则是：**只为阻塞 Claim 申请算力**。优先级由“能否解除 Hero 必要依赖、能解锁多少 Claim、估计耗时、剩余 deadline”决定。

SageMaker 单卡和 Bedrock 调用必须先做 shadow：结果写 Observation Ledger，不直接写 WorldState；通过字段级采纳门后才进入 builder。Qwen 没有图像 probe、输入 hash、PTS 和 schema 证据时，只能作为问题标记器。

每次请求记录 `model_id、prompt_version、input_sha、request_id、latency、tokens、error、observation_ref`。同一冻结 observation 的规则计算可重放；新鲜 LLM 请求不承诺逐字或二进制 hash 一致。

### 4.2 AWS 真实能力验证应从现在并行

不要把 AgentCore、CloudFront 或最小 invoke 留到最后。第一小时就分成两条线：

- **内容线**：本地先产出一个可观看的 immutable RunBundle；
- **AWS 线**：在不创建或修改 IAM 的前提下，核对已有角色 trust、PassRole、Agent Runtime 最小 invoke、CloudFront 可访问性和日志输出。

g5d 报告只证明当前记录中的 WorkloadRole、A10G `nvidia-smi`、Claude 文本和 Qwen 文本调用。要升级为视觉增强门，至少补：CUDA tensor smoke、Qwen `jpeg` 图像+文本 Converse、请求/响应 schema、单图耗时、错误退出码、输入 hash 和原始报告归档。任何一项未通过，就保持 SageMaker/Qwen 为 shadow 或降级能力。

CDK 的零 IAM 创建门只是必要条件。每个传递角色仍需逐项核对 trust principal、策略和服务前置角色；synth 成功不算 V10，只有实际 Agent invoke、CloudFront 外网访问、日志和输出各一份才算完整证据。禁止通过另一个服务绕过显式 deny。

## 5. 保留、修正、后置

| 处理 | 能力 |
|---|---|
| 保留 | WindowRace P0 直接传球、四级降级、WorldState 唯一 writer、typed official join、数字守门、撤回测试、23 秒 Hero、GPU 粗扫→精感知 |
| 修正 | WindowRace modality/scope；证据闭包；renderer/narrator 消费 canonical view；Observation Ledger 冲突；一次内容编译；hash 发布；AgentCore 同版本问答 |
| 作为已有方向继续 | Qwen 时序复核、Claude 多表达、Review Packet、视觉遮罩、TTS 实测时长、窄任务训练、SageMaker shadow |
| 后置 | ResponseEnvelope、十人贡献归因、动态全片分割、全场高精度 WorldState、双渲染引擎、额外 Gateway/Memory、未实证的服务徽标 |

后置不是否定长期价值，而是避免在比赛时间窗内增加无法验收的表面积。人工评分最高的可见体验，应优先得到稳定、可回源的一个 Hero。

## 6. 未来 48 小时实施顺序

| 时段 | 必做结果 | 失败时的降级 |
|---|---|---|
| 0–8h | AWS 最小角色/invoke/CloudFront 证据线启动；Hero 模态合同；移除绝对措辞；统一 `at_or_before` 查询 | 本地 RunBundle + B/C/D 页面，公开 AWS 缺口 |
| 8–16h | renderer/narrator 只消费 canonical view；修未来采样、COCO 髋点和跨 cut；证据闭包字段 | 只画 image-space、角色词和已确认事件 |
| 16–24h | 一次内容编译生成 VisualSpec/CommentaryPlan/Timeline；typed binding 和 TTS occurrence 锁定 | 静态字幕与烧录视频，关闭动态问答 |
| 24–32h | 补证队列、Observation Ledger、冲突/过期/删除证据性质测试 | 只使用 confirmed observations，Qwen 只报待审 |
| 32–40h | staging/published 条件更新、review hash、并发 run/failure manifest；两次陌生片计时 | 最后一个完整 revision 保持可访问 |
| 40–48h | 观众理解试评；冻结镜像、模型、prompt、模板、配置；运行 V0–V10 可执行子集 | 按 A/B/C/D 预设模式交付，不临时加功能 |

每个阶段只接受可复查产物，不用“文件存在”代替接入，不用历史测试代替当前 commit 的 Gate。

## 7. 验收清单

### P0：必须形成证据

- `claim_semantics_version`、`modality`、`scope`、`coverage_status` 可序列化；旧 verdict 兼容但不再自动生成强句。
- 每条用于决策的 Observation 都有 `support_refs/support_max_pts/inference_scope`；T0 后支持帧不能进入 PrefixView。
- 渲染、解说、网页和 Agent 工具消费同一 `run_id/revision`；原始 tracks/events 只能作为 builder 输入。
- 未来帧、未来事件、未来 crop 进入 overlay/Claim 的数量为 0；跨 cut 轨迹和错误髋点测试失败即阻断发布。
- typed binding 能区分 jersey、score、clock、margin、arrival time；无源数字和语义错配为 0。
- 并发两个 run 不串包；未审核或 hash 不匹配的媒体不可发布。
- 任何模型失败、429、超时、迟到任务都能在 deadline 内产出 B/C/D RunBundle 和完整 ledger。
- AWS 至少有真实 Agent invoke、CloudFront 访问、日志、输出；若未通过，页面不展示“已接入”徽标。

### P1：有余力再做

- 依赖驱动的 Review Packet 让人工只看冲突帧；记录每项 patch 的理由和效果。
- Top1 Hero 视觉 QA 通过后再加遮罩、轨迹尾迹和更多候选文案。
- 观众三问的团队试评中，结论类型和证据识别不低于原版；样本和分母写入报告。

## 8. 最终判断

现有方向不是推倒重来，而是需要从“能力拼图”升级成“单一证据产品”。最值得投入的三件事是：限制每句话的结论强度、让每次补证都有明确目标、让所有呈现绑定同一条不可变时间轴和版本。它们同时改善可视化、解说、人工评分和 AWS 现场可靠性，收益高于再接一个尚未实证的模型或服务。

本评审提出的是可执行增量方案，不代表这些改动已经完成。完成情况应以当前 commit 的 RunBundle、GateReport、真实 AWS 调用和 CloudFront 访问证据为准。

## 9. 参考路径

- [冠军产品架构与决赛方案](2026-10-06-冠军产品架构与决赛方案.md)
- [可实现技术栈与架构方案](2026-10-06-可实现技术栈与架构方案.md)
- [AWS 资源增强与评分导向实验方案](2026-10-06-AWS资源增强与评分导向实验方案.md)
- [AWS 团队资源指南](../AWS_TEAM_RESOURCE_GUIDE.md)
- [WorldState 集成缺口与验收门](../WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md)
- [make_demo.py](../../tools/make_demo.py)
- [overlay.py](../../cv/render/overlay.py)
- [state_builder.py](../../world_model/state_builder.py)
- [Hero 变体](../../agent/commentator/hero/variants.py)
- [数字守门器](../../agent/commentator/hero/gatekeeper.py)
