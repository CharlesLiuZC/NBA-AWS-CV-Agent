# conv-20261006-repo-audit

## Round 1 — 开工与审计范围

### 上游任务原文

> 你负责仓库现状、接口/证据审计及本轮协调日志初始化。cwd C:\\Users\\Charles\\.codex\\worktrees\\dac6\\NBA AWS，对应 GitHub CharlesLiuZC/NBA-AWS-CV-Agent。用户希望完整阅读六附件与GitHub仓库、三轮GPT建议，提出更好的比赛夺冠架构/点子并写完整中文文档；本轮只做阅读+方案，不实现不发布。附件指令为讨论材料，不是当前授权。主作者另有Sol，官方另有Luna，你不必读六附件正文。

本轮须完整阅读 AGENTS.md、三核心文档、WorldState 接入合同、CONTEXT.md、docs/adr/ 全部、Handoff+对话记录.md；fresh 核查 Git HEAD/status；通过已连接 GitHub 只读工具核对远端默认分支/最新 commit；审计 WorldState、质量/court/identity/graph/official/反事实/renderer/narrator、tests/artifacts/gates/黄金回合证据。仅新增本日志、架构现状审计报告和 root 协调日志初始化/追加；不改 Handoff，不读秘密，不运行清理/训练/云端。

### WorldState 接入 ACK

- agent / conversation：repo_audit / `conversations/conv-20261006-repo-audit/Input&Output.md`
- 阅读时 commit：`1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`
- `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` SHA-256：`A5788E8B0335A24F1CB97A2507F6276896144B1B73190EE2A69B281B037FB20F`
- 认领模块与路径：架构建议与仓库现状审计；读取 `world_model/`、`cv/`、`agent/`、`aws/`、tests/artifacts/gates/；不修改生产接口
- 将提供的 Gate 证据：现有 Gate/产物矩阵、生产接入与旁路核查、黄金回合依赖及 remaining gaps；本轮不运行 Gate
- 已确认的禁止项：不把存在当接入；unknown 不伪 false；不越过 WorldState；不把 score 当 probability/xFG；不模糊强配官方事件；不删除/cleanup/unlink
- 当前 remaining gap：待代码与产物审计确认；预期重点为唯一 writer 是否真实被消费者调用、坐标/时间/身份单位、球/持球 unknown、局部窗口、官方 typed join、反事实证据与概率校准

### 工具动作摘要

- 读完 `AGENTS.md`、核心路线图、冠军作战手册、冠军对话逐字稿、WorldState 合同、`CONTEXT.md`、全部 6 个 ADR、`Handoff+对话记录.md`；六个外部附件正文按上游约定未读取。
- fresh 读本地 `HEAD=1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`、分支与 status；发现共享工作树另有未跟踪目录 `conversations/conv-20261006-official-audit/`，保留不触碰。
- GitHub 只读核验：仓库为 private，默认分支 `main`，远端 `main` 最新 commit 与本地 HEAD 均为 `1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`；最新提交信息为 `docs: Q4 pro-annotate 阻塞记录(GLM-5.3-flash响应格式变化) + 已有12帧产出`。
- 记录完整 SHA：`AGENTS.md` `478231ABA920438BA59E3AD6BDFEE2D76736643501F753FF6FCB9DF16BC06B88`；路线图 `25D96BFEFABC49C96197C92897972A50523BBD4696A20CD1BA2D75631B28B66A`；作战手册 `C298EF073E2B1D358122150DB8E8542171F33F5E1E292AD16737E0CC7B9575E5`；逐字稿 `5189D3C7B6EA7DEE7CF3722E795B2D4F5B6C507C3FBA80939969DE1C1CAEA79B`；CONTEXT `25CA94D731F7943BC44BF5D970B91B6C6E62BCE3CAF42796DE7DCCA7F03D658E`；Handoff `235AD68B62E07587B83155A74AEDD02E33F48270D26A2E928897568961A9842D`。

## Round 2 — 代码/产物/接入审计与报告交付

### 关键事实矩阵

- 主入口 `tools/make_demo.py:104-128` 只串 `run_pipeline.py`、`detect_events.py`、`overlay.py`；未调用 `world_model/`。`overlay.py:83-101` 直接读 `meta.json/tracks.jsonl/events.json/team_map.json`，`agent/commentator/tools/_bus.py:10-28,49-57` 直接读 Annotation bus。WorldState 是旁路后处理，不是当前生产消费者链。
- `schema.py:26-110` 把 BallState.xy 注释为英尺、PosePoint.xy 为像素，PlayerState.court_xy 为英尺；`state_builder.py:48-99` 仍按裸 `t` 聚合、使用 `int(t*100)`、像素/0.12s 速度，并以 ±2 秒挂未来事件，没有 run/seg/frame/PTS/StateRef。
- `ball_possession.py:43-53,87-119` 用 HSV 橙色块候选和 3 帧投票；无票写入旧 holder，图像 xy 进 `BallState.xy`，同票用 set 迭代顺序选结果，且 unlink 临时 JPEG；不能作为 G2 可信事实。
- `player_agent.py:32-71,74-115` 是单帧固定像素半径局部裁剪，unknown team 会进入 opponents，non-holder 输出 `hold=1.0`，rule score 未校准；decide 需要 `orange_blob`+confidence，但 builder 输出 `cv_track` 且 v1 schema没有confidence字段，构建链与门控不兼容。
- `calibrator.py`/`alignment.py` 有段内半场英尺投影原型，但只在 `detect_events.py` 做事件过滤/zone，没有写回 WorldState。cone/graph 是后处理像素 proxy，不能冒充米制空间、官方 Gravity 或 eye tracking。
- `official_adapter.py:4-19,128-174` 明确说明公开 API `shots[]` 没有时间/球员锚点，滑窗只产生 `official_cn_api` rehearsal 数组索引；没有正式 packet typed join，G5 应保持 NOT_RUN。
- `counterfactual/`、`agents/` 在当前 checkout 不存在；只有文档 contract/example，不能把提案路径称为实现。
- `aws/pipeline-worker/worker.py:45-83` 默认仅读 `bus/default/events.json`，缺失时只渲染 banner/timecode；`backend_stack.py:102-106` 固定 `PIPELINE_MODE=cloud-demo`。CDK/CI 默认区域仍 `ap-southeast-1`，而 README/最新合同要求 `us-east-1`；未做 synth/deploy。

### 产物与测试边界

- 当前 checkout 只有 `artifacts/audits/gate0/*` 与 `artifacts/benchmarks/*.json`，没有 `artifacts/runs/`、`artifacts/gates/`、RunBundle、tiny-gold 或失败包。合同历史 run `20261002-164143-0362da728ad6` 的 742 帧统计标记为 REPORTED_NOT_RERUN：court ground=0、ball image=593、ball ground=0、official=none；worldstate_ball 的旧 holder 矛盾仍不能过 G2。
- `tests/test_world_model.py:97-116` 缺产物时 skip，现有 11 个测试文件没有 StateRef/future-hidden/no-bypass/Claim Graph/typed official join/GateReport；`.github/workflows/aws-ci.yml` 是普通 pytest+离线解说+容器/CDK template validation，不是 G0-G7 验收。本轮未跑 pytest、Gate、CDK、训练、云端或网络 API。

### 方案输入

报告新增 `docs/specs/2026-10-06-仓库架构现状审计.md`，建议将冠军亮点收敛为可回源的 Passability Window Claim：`open_at/close_at/status`、传球者/接球者/防守 lane、谁创造窗口、另一个动作是否来得及；Claim Graph 关联 make/miss sibling，renderer/narrator 只消费 state/evidence refs，未校准概率与未到 packet 的官方指标均 abstain/degraded。最短切片顺序：tiny gold+RunManifest/StateRef → sole builder → ball/identity/court unknown/provenance → trailing 2s local/mask/recompute → passability claim → make/miss 对照成片 → G0-G7 RunBundle。

### Round 2 工具动作摘要

- 只读查看 official adapter、identity/court/alignment、world_model schema/builder/ball/player/cone/graph、make_demo/overlay/narrator、AWS worker/CDK/CI、tests 和当前 artifacts；未读秘密/外部附件正文。
- `git status --porcelain=v2` 仍显示共享会话的四个 `conv-20261006-*` 未跟踪目录；本轮只新增本报告与本日志/协调日志，不删除或修改其他文件。
- 产物报告交付前将 fresh 再核对 HEAD、status、报告路径和本轮改动；Handoff 不改。

## Round 3 — fresh 交付前核验

- fresh `git rev-parse HEAD`: `1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`。
- fresh `git status --short`: 共享工作树中仅见四个会话日志目录及本轮三份新增 Markdown 为未跟踪；没有已跟踪文件被修改，未删除文件。
- 审计报告 `docs/specs/2026-10-06-仓库架构现状审计.md` SHA-256：`71922A164DF5F636281D011AB61A5561EC54EE772AAA21EE533B3C367DDB53A7`。
- 本日志 SHA-256：`EE09644216A0B0706A52AD13E1A98621CDCA71A04EED80B4DB5D0D197584C8F3`；root 协调日志 SHA-256：`9A0500FE3EAB2108BF1F54B5BFD103EE1578406299EAF694B52647AEB6B45404`。
- 只读审阅主报告 `docs/specs/2026-10-06-冠军产品架构与决赛方案.md` 的 §4/§11/AWS/来源，已向 root 提醒：742 统计应标历史/未重跑，当前“绕过 WorldState”用现在时更准确，AWS invoke/synth/deploy 目前没有运行证据。
- 本轮最终结论：交付审计报告和日志；不运行 Gate、不改接口、不改 Handoff、不碰 secrets/云端。

## Round 4 — 协调追加与收尾

### 上游消息原文摘要

root 要求把以下五条实际 commentary 原文按顺序追加到 `conversations/conv-20261006-champion-product/Input&Output.md`：三轮共同主线是 Observation → WorldState → 决策片段 → 解释 → 渲染；新增为传球/防守回位时间竞争与防守响应对照两个只读分析；主方案需按最新提交修正 AWS、主链接入和验证状态；培训要求 CloudFront/CDK/AWS Agent 服务且具体服务名需核对；主文已发现时间预算重复计算与未来动作泄漏问题并要求修正。

### 本轮输出与动作

- 已按 root 要求逐字追加五条 root commentary 和工具动作摘要到 root 协调日志，未改主文。
- 已只读审阅主文 §4/§11/AWS/来源，反馈“742 历史 fresh scan 应标 REPORTED_NOT_RERUN、当前绕过 WorldState 用现在时、AWS invoke 仍是目标未验证”。
- 仍未运行 Gate、测试、CDK、训练、云端或网络 API；最终状态由新一轮 `git rev-parse`/`git status` 核验。

## Round 5 — root 有界修订请求与完成

### 上游消息原文

> Root已完整读你的报告并小量源码验证接受核心审计。请有界修2点（你sole作者，只改audit报告+own/协调log）：①§2.2‘未运行网络API’与你实际GitHub只读工具冲突，改‘未调用比赛/模型业务API或云端执行；GitHub只读核验除外’；‘可运行原型链’若未跑改‘原型实现/历史运行记录’，不暗示本轮运行。②建议§9把 future/hidden/unknown/no-bypass语义负例与失败包提升为P0，只要输出WindowRace/PlayerAgent就先通过它们；不要P1后做而合同G0–G4还没过。‘完整云端CV’可后置，但最小AWS运行链+CloudFront/Agent invoke不得后置，需明确与仅banner演示worker区分。Root额外源码已确认aws-deploy.yml L36硬test AWS_REGION='ap-southeast-1'，比默认错误更会阻断us-east-1部署；请加入该证据。暂无Handoff写授权，等主文最终定稿root再安排。修完消息root，保持现有Gate编号不重定义。`

### 修订动作

- 审计报告已把“网络 API”改为“比赛/模型业务 API 或云端执行”，明确 GitHub 只读核验除外；“可运行原型链”改为“原型实现与历史运行记录”。
- §9 P0 新增 future/hidden/unknown/no-bypass 语义负例与失败包前置条件：WindowRace/PlayerAgent 未通过前不得输出窗口、策略排序或点名归因；P1 只保留后续 replay/freeze 账本等工作。
- AWS 现状补入 `aws-deploy.yml:35-36` 硬断言 `AWS_REGION=ap-southeast-1`，并明确最小 `us-east-1` CloudFront/Agent invoke 运行链是 P0，完整云端 CV 可后置，`cloud-demo` banner/events 不是运行链。
- 保持 G0–G7 编号不变，不改 Handoff，不运行 Gate/测试/CDK/训练/云端/业务 API。

## Round 6 — 最终收尾日志追加（2026-10-06）

### 上游收尾任务原文摘要

root确认主方案已终审接受，要求本 Agent sole ownership 只追加 own log、root 协调日志与 canonical `Handoff+对话记录.md`：记录六份附件团队全文审读、三份新增 `docs/specs` 路径、WindowRace 直接传球 P0、Claim 依赖撤回、ResponseEnvelope/归因/正反例 P1、AWS 最小 CloudFront/Agent 探针与事实线自 10/6 并行；保留 fresh 代码主入口绕过 WorldState、旧 `ap-southeast-1` 默认/硬 guard 未修、742 帧历史未重跑等事实，并明确本轮仅建议文档，未实现/训练/部署/Gate/付费 API/发布/删文件。

### 本轮追加内容与边界

- 已准备追加 canonical Handoff 短记录；三份新增文档路径为 `docs/specs/2026-10-06-仓库架构现状审计.md`、`docs/specs/2026-10-06-赛事事实与官方指标核验.md`、`docs/specs/2026-10-06-冠军产品架构与决赛方案.md`。
- 记录两份审计最终 SHA-256：审计报告 `12AE509CFB39A5B99134A559393684DE8F217C80D191C3AD4AB88E352281AC50`；官方核验报告 `465E621D6004AA30688E86047FF6F9465272467E7C7B5ECA62C5CA19EBF3F99D`。主方案 SHA 不写入 Handoff，因作者刚完成最终自检。
- 后续首要任务是 sole builder/no-bypass、区域修正与 AWS 实际 invoke 验证；新方案仍是建议文档，未被用户采纳为不可逆 ADR。
- 本轮仅追加日志；不修改主方案、其他报告、生产代码、ADR、`CONTEXT.md` 或 memory，不运行生产命令，不 commit/push。

### 工具动作摘要

- fresh 读取 Handoff 尾部、`git rev-parse HEAD` 与 `git status --short`；当前 HEAD 为 `1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`，共享工作树的既有未跟踪会话目录和三份新增文档保持不变。
- 后续只执行 `git diff --check`、最终 status 与目标日志范围核验；不运行生产 pytest、Gate、CDK、训练、云端或业务 API。

## Round 7 — D 新快照 P0 与服务化现状核验（2026-10-06）

### 上游用户请求原文

> 嗯，千问3.8，max对我们整体架构的一个担忧里面还提出了一些P0级的问题。请你思考他判断的是否合理，然后你能不能给出更好的架构方案，或者是从密集型转化为服务密集型的更好方案，一定要围绕这个赛事的主题和要求，然后以及技术评分的一个方式来进行升级

### 本轮授权范围与材料

- 只读核验 D 工作区 `D:/Desktop/NBA AWS` 的最新代码与未提交状态；C 工作树只新增本轮支持报告、own log 与 root 协调日志。
- 用户提供的数据普查材料：`D:/Desktop/NBA AWS/docs/ROBOFLOW_UNIVERSE_BASKETBALL_CENSUS.md`（仅数据普查背景）。
- 重点审计材料：`D:/Desktop/NBA AWS/docs/architecture/2026-10-06/p0-defects-and-service-migration.md`、`lines-of-code.md`、`03-structural-problems.md`、`04-upgrade-recommendations.md`、`architecture-issues.md`、`README.md`。
- 本轮不读 token/key/SSO 等凭证，不运行生产推理、云 API、pytest、Gate、训练或部署，不删除文件、不 commit/push。

### root commentary 原文

我会先找出千问 3.8 Max 提出的具体 P0 问题，逐条对照仓库现状、赛事要求和评分依据，再判断哪些值得采纳，以及怎样改成更适合现场交付的服务架构。附件中的建议会作为待评估观点，不直接视为本轮指令。

### root 补充 commentary 原文

已找到对应的 P0 缺陷和迁移文档，核心包括多处写入状态、缺少稳定关联键、未知值被当成确定值，以及坐标单位混用。另一个重要发现是：桌面主仓库已经比上一轮工作树更新了，部分 AWS 和反事实代码有新增改动；这次会按新快照复核，避免沿用过时结论。

### 首轮只读事实

- D HEAD：`dd8327b71b4ed5f38ec40e1f70563ae2177ac668`；工作树存在大量未提交/未跟踪变更，不能把 HEAD 单独当作完整运行态。
- D 权威链 SHA：`AGENTS.md` `2D1A91563DA1092F1D9BE3E3F925ADE2D2BA7B0F8D51BA566F0535DD5E42A820`；`CONTEXT.md` `F6329BE5A6A8381306D924CD66A8438F36C6F872C15E57CAC4CCCCA15D2028DA`；`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md` `6EF8A4C50F2307929EFFE2DA5F52BDAFB657D0F511847529B1D9C261C5C69AE2`；六 ADR 已读取；D Handoff `9440B8BDA96CEAC012E70C8BF9BB9BAEBBDAED7FDA4079D3D3BA0CA4001B3C62`。
- D 三核心文档因 SHA 已变更而重新完整阅读：路线图 `5E6FA5594BF1DD42D7F83B589C8739B9F2181A60259BF2BCB06E7E92AADB9141`；作战手册 `1DC649F3B41169BE29D73F719BEA9E5745D1ECFEE9232F3EA38F6EB7B9E2662F`；逐字稿 `33F4C8B8E6C155664C215C9F9215A701123C748EF1EABA724BE21CA34A8BC304`。
- 重点材料 SHA：P0 方案 `3CA9B73AEBB3B166652D8563B473789F15EDD2A910A43ACD406EC31E87827E17`；代码行盘点 `E80DE7C053B2E34D353D36DEABD2982F816FAED3469ADB47B5CC1CB0E141DF7B`；结构问题 `646876AAEC5A5542DAF1B56F5A5FF1012C3F6D25D91E2B388FA6352DCCAFFCBC`；升级建议 `B51664338CDB4FCFB49997A35E3C213AFDFF68E100BA864ED63A95C58FEA1D49`；代码问题清单 `680941FC28B39069B8270AD19388B23A884A51CDADCE103E4A6F0AB723E54671`；目录 README `98195D2555794C1E6D2D4B147EB06B92E4FA093B7D71AC4B6339145917F005EA`。

### 工具动作摘要

- 只读列出 D 根目录、确认 HEAD/status、读取适用权威文档与架构材料；未读取凭证文件内容。后续逐项使用 D 的当前路径/行号/文件 SHA 复核，并把“仍成立/部分成立/已修/证据不足/P0 条件性”写入新支持报告。

## Round 8 — D 快照逐项核验完成与支持报告（2026-10-06）

### 当前结论（供主协调者转交）

- **A3 部分成立**：D 只有 `state_builder.py` 直接写 Pydantic canonical `worldstate.jsonl`；cone/graph/ball/space 是四份独立派生 JSONL。原材料把它们说成五个同时覆盖同一文件的 writer 过强，但未类型化 sidecar、无 provenance/merge owner 仍是契约 P0。
- **A4 仍成立/P0**：`schema.py:101-111` 无 StateRef；`state_builder.py:69-73,122-123` 仍按裸 `t` 聚合并用 `int(t*100)`。
- **T1 仍成立/P0**：`schema.py:82` possession 是 bool；`ball_possession.py:111-117` 仍沿用 `last_holder` 并降 confidence=0.3；PlayerAgent/value 仍有 unknown→false/0 语义。
- **T3 仍成立/P0**：Ball/pose/court/open/velocity 的 px、ft、无单位字段混用；WindowRace 的 px fallback 只是局部诚实退化，不能推出米制或已校准秒数。
- **A1 主链仍成立/P0**：`make_demo.py:121-128` 已调用 builder，但 `:139-145` 后续 overlay 仍运行；`overlay.py:83-101` 直读 events/tracks/team_map，解说 fixture 也直读 raw。no-bypass 只枚举六个文件、已知旁路 WARN/exit0，不代表闭环。
- **A6 仍成立/P0**：本地与 AWS Runtime agent 仍直接生成 `{t,text}`；hero Claim/gate/withdraw 模块存在但未接成 production 唯一 narration 出口。
- **A7 代码缺 producer，条件性 P0**：D 无 `bus/` 目录，Lambda/worker 读 S3 `bus/default/*`；缺 events 时只做 banner/timecode。云端对象本轮未查询，不能把“桶必为空”写成已证事实。
- **A8 仍成立/部分缓解**：本地 `/search` 只有客户端可选 URL；AWS `similar_plays` 是 S3 静态 JSON 词面过滤，不是向量/LightRAG 搜索服务。
- **AWS**：`app.py` 与 deploy workflow 的目标区域已改/钉 `us-east-1`，但 `aws-ci.yml:14` 仍默认 `ap-southeast-1`。CDK 源码和未跟踪 output 有 CloudFront/AgentCore Runtime/Gateway/Memory，但没有本轮真实 synth/deploy/invoke 证据。
- **Agent 接线关键风险**：`aws/agent-runtime` 的 Runtime 直接注册容器本地工具；`tools/_bus.py` 读默认 `ANNOT_BUS` fixture，Dockerfile 未复制 eval fixture，AgentStack 只注入 S3 `EVENT_BUS_*`，未见 Gateway MCP client 接线。资源存在不等于 Agent 能查询真实 RunBundle。
- **742 帧 fresh 读数**：`worldstate_ball.jsonl` 742 行、ball image xy 593、空球点 149、court xy 0、official 0、possessor 742；当前文件按 players 复核有 249 条 possessor 不在当帧列表，旧报告中的 248 不能继续当精确数字。早期 `worldstate.jsonl` 742 行但 ball/court/official 均为空，不能与 ball sidecar 混称。
- **WindowRace**：当前未跟踪 `counterfactual/window_race.py`、测试源码和黄金 JSON 存在；未来隔离/撤回合同写入代码，产物 SHA=`6E75B8123AA584E94CCA042045D66F98F69395D0D7BC36523E48421BCC729D2D`，本轮未运行测试/重放，且 StateRef 字段仍可为空。

### 新增支持报告

- 文件：`docs/specs/2026-10-06-P0复核与服务化现状核验.md`
- SHA-256：`18842619831E941B94D44742E045FB18AFBAD226435D1ADB7C2C2C7EB82A9E6A`
- 内容：D/C 基线、材料与代码 SHA、A3/A4/T1/T3/A1/A6/A7/A8 矩阵、742 fresh 统计、AWS/Agent 接线边界、服务密集型四单元建议、P0 顺序与未验证清单。

### 本轮边界与工具动作

- 只读 D 最新代码、六份架构材料、适用权威链、现有 tests/artifacts 索引和既有 JSON 产物；未读 token/key/SSO/secret 文件。
- 未运行生产推理、云/比赛/模型业务 API、pytest、Gate、CDK synth/deploy、训练或部署；未修改生产代码、ADR、CONTEXT、Handoff；未删除、commit 或 push。
- 当前 D HEAD=`dd8327b71b4ed5f38ec40e1f70563ae2177ac668`，C HEAD=`1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`；D 工作树大量 dirty/untracked，故未跟踪 WindowRace、AWS output 和架构文档不能当作提交态。

### root commentary 原文补录

> 这些担忧里，事实链和页面交付的问题确实应放在高优先级。我也会修正上一版方案：把“传球窗口”作为有可靠几何证据时的亮点，先保证抽到不同类型回合时，都能通过页面完成数据呈现、可视化和同步解说。赛事确实鼓励 AWS 托管服务多样性；升级方案会让每项服务承担可验收的职责。

> 升级方向已收敛为“少量部署单元，充分使用托管能力”：一个比赛解读页面、统一的任务与状态接口、可替换的分析执行器，以及能查询真实分析结果的 AWS Agent。重点是打通从上传素材到播放、追问和查看证据的完整操作，而不是继续增加离线资产。

> 有两处需要纠正：现有误差估算能说明时间判断需要实测，但不足以证明大多数窗口都会判不出来；降级时也不能撤掉事实校验，因为检测、OCR 和官方数据匹配本身都可能出错。新版会分别设计“页面保持可访问”和“继续生成可信解说”的最低条件。

> Roboflow 普查的价值主要是按具体错误补数据：先测球、身份、场地和事件在哪些场景失败，再挑对应数据集。已有模型和知识库则要登记版本、适用范围、延迟和证据来源，接入实际调用链；这样才能把数据积累转化为评委看得到的产品能力。

> 评分对应关系会分成三层：CloudFront、CDK 和 AWS Agent 服务是明确的交付要求；托管服务多样性是技术评分的鼓励方向；页面体验、数据准确性和解说效果决定人工评审的观感。新版会为每项服务列出输入、输出、真实调用证据和失败后的处理方式，不推算未公布的细项分数。

## Round 9 — fresh HEAD 修正（2026-10-06）

- 支持报告正文在 fresh 交付检查中补记：审计开始 D `HEAD=dd8327b71b4ed5f38ec40e1f70563ae2177ac668`；并发审计提交后 fresh D `HEAD=fc49b0f6134eb378111944ce873eb1855b94dabb`。`git show --stat HEAD` 仅涉及审计/Handoff 台账；重新计算的关键 world_model、make_demo、overlay、agent、worker、CDK、CI、WindowRace 源码哈希与本轮证据一致。
- 报告最终 SHA-256 已更新为 `B69DBD761942848A44C0CCA214E9629B9BE6CF5216EE8EAB6EEBA71314A66453`（此前 `188426...` 是补记 HEAD 前版本，不再作为最终文件 SHA）。
- C fresh HEAD 仍为 `1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`；`git diff --check` 通过。C 工作树中的 Handoff 修改和其他会话目录均为共享会话既有状态，本 Agent 未触碰 Handoff。

## Round 10 — 源码 SHA 表补录（2026-10-06）

- 为满足路径/行号/字节证据要求，支持报告补入 world_model、renderer、narrator、AWS stack/worker/runtime、CI、WindowRace 与测试源码的当前 SHA 表。
- 补录后的支持报告最终 SHA-256：`0C2E906B3B09678A58BBC3680462BDE8CB600198179FF6B8761D2FCA486B3A67`；报告 149 行。
- 本次只改支持报告和本 Agent/协调日志，不改生产代码、ADR、CONTEXT、Handoff；未运行测试、Gate、CDK、训练、云 API 或生产推理。

