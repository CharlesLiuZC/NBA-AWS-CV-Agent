# NBA×AWS fresh 模块地图与 2h 冠军冲刺计划

审计时点：2026-10-06 22:45（Asia/Shanghai）。本文件是只读审计后的实现地图与执行建议，不是生产改动、ADR、部署报告或 Gate 通过声明。范围只覆盖 HOU–DAL；正式视频与 packet 在 10/10 18:00 才到，因而官方层在到料前必须保持 `NOT_RUN`/degraded。

## 先锁定的事实链

实现顺序必须保持为：

```text
media/run/source refs + court/identity/ball observations
  -> world_model/state_builder.py（唯一 FrameState writer）
  -> typed Fact/RunBundle + official context
  -> PlayerAgent / WindowRace / other derived sidecars
  -> ClaimGraph + ClaimGate
  -> VisualSpec / CommentaryPlan（按 occurrence）
  -> overlay / static page / read-only Agent
```

`tracks.jsonl`、`events.json`、标定 CSV、公开 API 和 `bus/default` 都不能成为 consumer 的第二事实源。页面可以先用 schema fixture 并行做布局和交互，但 fixture 只能证明 UI 合同，不能作为真实验收。`EXISTS`、`WIRED`、`GATE-PASS` 分开记账。

本次 fresh 对比的仓库状态如下：C 工作树 HEAD=`1febbb3e08294b0c4e8275ec7ba19cb6b4602ba1`，13 个 status 条目（1 tracked modified、12 untracked）；D:\Desktop\NBA AWS HEAD=`6c3ad6131354fd4e1851efcbff141e2b3e59bc48`，97 个条目（14 tracked modified、83 untracked）。D HEAD 的提交时间是 2026-10-06 21:50，主题为 T4 预审；`claims/`、`visual_spec/`、`counterfactual/window_race.py` 和对应测试在 D 当前工作树中仍是 untracked，不能按 HEAD 单独复现。D 的 `artifacts/gold/` 被 `.gitignore` 忽略；产物存在也不能代替提交或 runtime 证据。

## 证据等级

- **E0**：路径缺失，仅为合同/拟新增项。
- **E1**：源码或静态产物存在，可指出入口；未证明同一 run 的上下游接线。
- **E2**：有本地调用/产物链线索，但未 fresh 重跑或仍有旁路；不能算 Gate。
- **E3**：同一 run 的 producer、consumer、manifest/hash 和负例报告齐全；本轮没有为任何 AWS runtime 宣称 E3。
- **E4**：真实服务 invoke、日志、页面与 GateReport 同 run 可回放；本轮未执行云调用、训练、测试或部署。

### 现有/改造/拟新增模块表

| 模块与实际路径 | 入口/当前证据 | 状态与最小改造 | Owner / 2h 任务归属 |
|---|---|---|---|
| **时间与唯一引用**：`world_model/schema.py`、`world_model/state_builder.py`、`world_model/pipeline_entry.py` | `state_builder.build()`（42）、`pipeline_entry.build_worldstate()`（31）；D `schema.py` 仍是 v1，`FrameState.frame_id=int(t*100)`，没有 `run_id/seg_id/source_frame_index/PTS`；`make_demo.py:121-128` 已调用 `pipeline_entry`。E2（入口接入），不是强事实闭环。 | **改造**。保留唯一 writer 和 v1 兼容；为 StateRef/EntityRef、单位、cut/PTS、source refs 做最小 sidecar/版本化输入，先限定一个黄金回合。不要另建 `builder_v2.py`。 | **A**。第一个 2h：冻结 schema diff、正/负例和 sole-owner；第二个 2h：builder 输出一个带 refs 的 FactBundle。B/C 只 review，不并行改同一 schema。 |
| **球场/投影**：`cv/spatial/calibrator.py`、`cv/spatial/alignment.py`、`cv/spatial/court_model.py`、`tools/court_v2/kpt_spec.py` | `CourtCalibrator`、`CalibrationTimeline`；英尺半场投影和 court_v2 语义点定义存在。合同要求 27/W48/NBA template、轴向、valid interval、reprojection/ground error；D 报告中的 52.6/148.8px 是历史未重跑数字。E1/E2。 | **复用 + 受约束改造**。B 只产 `CourtLandmarkObservation`/calibration observation；A 的 builder 决定是否写 `court_xy_m`。没有有效 H 时保留 image 点并写 null/reason，不能用比例缩放补米制。 | **B 生产观测，A 接入**。2h：B 给一个 segment 的 template/H/质量包；A 接 StateRef 与 null 规则。 |
| **球与持球**：`world_model/ball_possession.py` | `load_tracks_wrist()`（21）、`frame_hsv_ffmpeg()`（43）、`main()`（76）；橙色 blob + 3 帧投票，无票时 `possessor or last_holder`，并把 player possession 写成 bool。`worldstate_ball.jsonl` 只是后来 sidecar。E1。 | **改造 P0**。candidate、image/ground/projected 三种球位置、四态 null/reason、source-time TTL、cut/replay reset、ambiguous 都必须由 A 接入 builder；当前 blob 不能称真实球，旧 holder 不能续作当前事实。 | **A sole owner，B 提供 detector 评测**。2h：A 写状态表/TTL/negative；B 给持球/遮挡/空中/切镜评测清单。 |
| **姿态/注意/空间/图**：`world_model/attention_cone.py`、`graph_builder.py`、`space_control.py`、`event_detector.py` | 各自 `main()` 依次写 `worldstate_cone/graph/space/event_candidates` sidecar；graph 和 space 当前以广播像素为主，`attention_cone` 只允许称 Probabilistic Attention Cone。E1，多个 sidecar 尚无统一 provenance。 | **可复用但不回写 canonical**。B 负责 pose/geometry 质量与人审；A 将派生结果标作 versioned sidecar，按 StateRef/occurrence 接入；event detector 只做候选，不能把事后结果喂回 T0。 | **B 感知/评测，A 集成**。10/7 每 2h 一块：cone/graph/space 各做一个黄金回合输出，Gate 前只报告像素退化档。 |
| **局部 PlayerAgent**：`world_model/player_agent.py` | `observation()`（34）、`rule_policy()`（77）、`value_block()`（105）、`decide()`（123）。目前从单帧 players 构造局部近邻，缺 trailing 2s mask/recompute；unknown possession 会落到 false/`hold`，rule score 不是 calibrated probability。E1。 | **改造 P1**。A 负责 `[T0-2s,T0]`、同 run/seg、mask/recompute、unknown abstain 和 stable envelope；无 held-out Brier/ECE 时 probability=null。 | **A**。10/7 08–12 两个 2h 块；C 提供 20 个状态的人审 action labels，B 提供 visibility/occlusion metadata。 |
| **反事实/WindowRace**：`counterfactual/window_race.py`、`tests/test_window_race.py` | `main()` 支持 `episode`/`single`；D 当前源码与测试 untracked，历史 `artifacts/gold/.../window_race.json` 存在，输入中 `seg_id/pts/builder_version` 可 null。E1/E2，不能写成 Gate 通过。 | **保留**。先补 StateRef/no-future/no-hidden/unknown 负例，再由 A 生成 rank/strength；不把 rule score 叫 probability，不把 xFG 当动作概率。C 只消费 scenario claim 写叙事。 | **A engine，C narrative**。10/7 18–22 做 candidate/DecisionValue；22–24 Gate 6 只在上游负例通过时演示。 |
| **Claims/撤回**：`claims/claim_graph.py`、`claims/claim_graph.json`、`artifacts/gold/episode_houdal_0201/withdrawal_report.json` | `build_graph()`（330）、`withdraw()`（668）、`run_all_ablations()`（888）、CLI `episode/build/withdraw`。D 当前源码和 JSON dirty/untracked；artifact schema=`claim_graph/v1`，11 active claims（10 observed、1 scenario）、4 unknown、official layer disabled；withdrawal report 6 ablations、purity/idempotence/result=`PASS`。E1（静态产物），未接生产 narrator。 | **已有 slice，需接线**。C 只消费 T3 sidecar；保留 unknown、official quarantine 和 calibrated_probability=null；接 ClaimGate/withdrawal 输出到同一 RunBundle。不要重复实现 T4。 | **C sole owner**。10/7 00:45–02:45 做 claim refs/fixture；10/8 08–10 清理高质量 event。A 只提供 typed evidence，不改 claims 文件。 |
| **VisualSpec/画面编译**：`visual_spec/spec.py`、`artifacts/gold/episode_houdal_0201/visual_spec.json` | `build_spec()`（565）、`validate_spec()`（492）、内部 `_build_occurrences()`（405）、CLI `build/validate`。D 源码 untracked；artifact schema=`visual_spec/v1`，4 occurrences（play/freeze/rewind/resume）、14 layers，V8 result=`PASS`，verdict=`indeterminate`、probability=null。E1（生成物存在，测试本轮未运行）。 | **已有 slice，需接线**。VisualSpec `renderer_contract.sole_input` 已明确；C 保持 `occurrence_id`/layer whitelist/future isolation。当前没有独立 occurrence mapper；先在现有 `spec.py` 明确 occurrence→source range/anchors 接口，不急着新文件。 | **C 编译契约，B renderer consumer**。10/7 16–18 定义 consumer contract；10/7 18–20 B 将 overlay 改为只读 spec 的实施任务。 |
| **Renderer**：`cv/render/overlay.py` | `OverlayRenderer.__init__()`（80）、`render()`（229）、CLI `main()`（355）；当前 83–101 直接读 `events.json`、`tracks.jsonl`、`team_map.json`。E1，raw 旁路已由 fresh 源码确认。 | **改造 P0**。B 接受 `visual_spec.json`/VisualSpec object 为唯一输入；保留原片解码与视频输出，去掉 renderer 对 raw tracks/events 的事实读取。`make_demo.py` 已 builder 但后续仍 raw renderer，不能算闭环。 | **B sole owner**；C 提供 spec fixture/expected layer，A 提供 artifact refs。 |
| **Commentary/ClaimPlan**：`agent/commentator/agent.py`、`agent/commentator/hero/gatekeeper.py`、`hero/withdraw.py`、`agent/commentator/runtime/cli.py` | `build_commentary_prompt()`（18）和 `commentate()`（47）仍读取 bus events，输出裸 `{t,text}`；`gatekeeper`/`withdraw` 是可复用纯模块，但未见 `commentary_plan.py` 生产出口。E1（模块存在），无 occurrence/ClaimRef 闭环。 | **拟新增合同/最小改造**。C 先把 active claims 编译成 `CommentaryPlan`（每句 claim_ref/occurrence_id/evidence_refs/withdrawal_reason）；复用数字守门和撤回，不让 LLM 重新算事实。可以先落同一 `visual_spec.py` 输出旁边的 JSON，不立刻拆网络服务。 | **C**。10/7 16–20 接 Claim→Plan→caption；10/8 08–10 让 narration 只读 plan。 |
| **官方指标**：`cv/metrics/official_adapter.py`、`aws/tool-lambdas/official_metric.py`、`aws/tool-lambdas/_common.py` | `OfficialMetricsAdapter`（60）调用 `api.nba.cn`，`align_shots()`（128）按命中/估距滑窗模糊匹配；AWS `official_metric.handler()` 读 S3 `official.json`。E1；正式 packet 缺席，不能升级为 Portal official。 | **A 负责 typed adapter**。先保存 packet inventory/mapping manifest；聚合 context 可展示，逐事件 overlay 仅 exact typed join；没有 packet 时 G5=`NOT_RUN`、官方层关闭。C 只消费 status/metric refs。 | **A**。10/9 14–16 检查 mapping/region；10/10 18–18:25 做 packet schema discovery，不做模糊强配。 |
| **真实前端**：`aws/web/index.html`、`aws/cdk/nbaws/frontend_stack.py` | 这是静态 HTML/CSS/JS，不是 React/Next。页面 JS 127–200 调 `/api/upload`、`/api/jobs`、`/api/jobs/{id}`、`/api/chat`，状态只渲染 `video_url/events`；FrontendStack（27）是 S3+CloudFront。E1。 | **复用页面，改消费合同**。C 增加 run/status/mode/source/manifest、timeline occurrence、evidence drawer、unknown/degraded 状态；先用 schema fixture 并行排版，最终验收必须读真实 versioned RunBundle。不要编造新 React 站。 | **C 页面，A 提供 API/RunBundle**。10/7 00:45–02:45 fixture；10/9 08–14 接真实 manifest 后做 Gate 9。 |
| **控制 API**：`aws/api-lambdas/submit.py`、`status.py`、`raw_event.py`、`finalize.py`、`chat.py`；`aws/cdk/nbaws/backend_stack.py` | `BackendStack` 定义 POST `/api/upload`、POST `/api/jobs`、GET `/api/jobs/{job_id}`、POST `/api/chat`；`status.handler()` 只返回 DDB status/video/events；`chat.handler()` 调 AgentCore runtime ARN。E1/E2（代码合同），本轮未部署/调用。 | **A 负责控制面与幂等**。把状态与 artifact version/run_id 分开，增加 manifest/failure/QA/publish 合同；Lambda 不跑逐帧 CV。现有 `finalize.py` 只搬 staging→media，不能等同发布指针。 | **A**。10/7 18–20 定义 runner I/O；10/9 14–16 做实际环境验证计划（本轮不执行）。 |
| **Pipeline Worker**：`aws/pipeline-worker/worker.py` | `main()`（36）；默认 `PIPELINE_MODE=cloud-demo`，47–52 读 `bus/default/events.json`，缺失只输出 banner，81–87 写 `staging/{job}/output.mp4/events.json`。E1。 | **改造 P0**。A 固定 run-scoped input/output、failure.json、stage status；B 供应本地 CV command/runner profile；禁止将 banner worker 写成 full analysis。 | **A 控制合同，B 运行时能力**。10/8 22–24 记录各 stage wall time；10/9 10–12 新视频端到端。 |
| **AgentCore read bus**：`aws/agent-runtime/commentator/tools/_bus.py`、`runtime/http_server.py`、`aws/tool-lambdas/_common.py`、`aws/cdk/nbaws/agent_stack.py` | 本地 `_bus.bus()` 读 `settings.ANNOT_BUS` fixture；AWS `_common.py` 读 S3 `bus/default/*`；`handle_invocations()`（22）调用 `build_agent`；AgentStack 有 Runtime/Gateway/Memory/Lambda tool 声明。E1，资源定义不等于 invoke；无 current RunBundle 证据。 | **A 接 run/version read contract，C 接语义**。最小工具为 manifest/claims/evidence/official context/replay/degradation；每次调用携带 run/version，空/fixture 返回 `NOT_AVAILABLE`。 | **A 负责真实只读数据回路，C 负责回答/引用**。10/9 14–18 做同一 run invoke 计划；若未证实则页面不宣称 Agent 已接入。 |
| **发布指针与 CI/CD**：`published/current.json`、`release.json`、`aws/cdk/app.py`、`aws/cdk/nbaws/*.py`、`.github/workflows/aws-ci.yml`、`aws-deploy.yml` | D 没有 `published/current.json` 或根 `release.json`；`cdk-outputs-20261006.json` 存在但不是 deploy/invoke 证据。CDK/deploy 默认 `us-east-1`，CI `aws-ci.yml:14` 仍默认 `ap-southeast-1`。E0/E1。 | **拟新增发布合同，修 CI**。A 先在 immutable `runs/{run}/{version}/` 完成 hash/QA，再条件写一个 current pointer；DDB 只作状态镜像。统一 CI/deploy `us-east-1`；不 bootstrap。 | **A**。10/9 08–10 锁 digest/config；14–16 做区域/stack/source 检查；C 只读 pointer。 |

## 当前可复用的验证入口（全部未执行）

以下命令只从当前源码的 docstring/argparse/test 入口推得，作为 2h 节点的建议时标；本轮没有运行它们，也没有运行训练、视频推理、Gate、CDK synth/deploy、云 API 或 Agent invoke。

| 用途 | 可复用入口 | 建议节点 |
|---|---|---|
| builder/no-bypass | `python world_model/no_bypass_guard.py`；`python world_model/state_builder.py --run-dir artifacts/runs/<id> --asof-window 2` | 10/7 08–12，A |
| 全场适配（仅在 P0 允许后） | `python world_model/fullgame_adapter.py full --src <tracks_all.jsonl> --out-dir <dir> --shards 8 --workers 8` | 10/8 或赛后；不作为 10/10 首跑依赖 |
| cone/graph/ball/space/events | `python world_model/attention_cone.py --run-dir <run>`；`python world_model/graph_builder.py --run-dir <run>`；`python world_model/ball_possession.py --run-dir <run>`；`python world_model/space_control.py --run-dir <run>`；`python world_model/event_detector.py --run-dir <run>` | 10/7 B/A 分段验证；顺序依赖前一产物 |
| WindowRace / claims / VisualSpec | `python counterfactual/window_race.py episode`；`python claims/claim_graph.py episode`；`python visual_spec/spec.py build`；`python visual_spec/spec.py validate --spec artifacts/gold/episode_houdal_0201/visual_spec.json` | 10/7 18–24；10/8 08–10 |
| 现有单元/合同测试 | `python -m pytest tests/test_window_race.py -q`；`python -m pytest tests/test_claim_graph.py -q`；`python -m pytest tests/test_visual_spec.py -q`；`python -m pytest cv/tests/test_spatial.py cv/tests/test_metrics_adapter.py -q`；`python -m pytest aws/tests/test_static_contracts.py aws/tests/test_job_contracts.py -q` | 各 owner 的 Gate 前；本轮未执行 |
| renderer 当前入口（预期会暴露 raw 旁路） | `python cv/render/overlay.py --run-dir <run> --t0 <t0> --t1 <t1> --out <path>` | B 改造后再验；改造前只作为已知缺口证据 |

命令中的 `<id>`、`<dir>`、`<tracks_all.jsonl>` 是待由真实 run manifest 解析的占位符，不是已验证路径；正式 packet 到达前不能用历史 run 伪造 G5。

## 从 10/6 22:45 到冻结日的 2h 节点与三人负载

下面把冠军手册的 P1/P2 计划按当前 fresh 事实重排。每一块最后 15 分钟只做共同 Gate/证据登记；任何块发现 P0 truth/page 不成立，都停止 P2 和新模型。

| 时间 | A：事实集成 / AWS | B：感知分析 / 评测 | C：页面 / 可视叙事 | 退出条件 |
|---|---|---|---|---|
| 10/6 22:45–10/7 00:45 | 冻结 StateRef、唯一 builder、RunBundle/manifest 字段；认领 schema/builder/API sole-owner | 列出一个黄金回合所需 court/identity/ball observation 与负例 | 认领 claims/VisualSpec/page；把现有 11-claim、4-occurrence 产物登记为 fixture | 依赖图和文件 owner 清楚；没有第二 writer |
| 00:45–02:45 | 定义 `run_id+artifact_version` read bus、ClaimRef/occurrence/evidence refs、failure/publish 状态 | 给 overlay 消费的 VisualSpec geometry/anchor 输入清单；不改 schema | 用现有静态 `aws/web/index.html` 做 fixture 版状态/证据抽屉与 occurrence 跳转 | fixture 能展示 schema、unknown、degraded；不声称真实 Gate |
| 08:00–10:00 | schema/builder 的 stable refs、as-of、units 最小 slice | court/identity 观测包和固定 camera 质量门 | 页面顶栏 source/run/mode/status；只读 fixture | G0/G1 负例至少登记 |
| 10:00–12:00 | ball state 四态/TTL/reset 接 builder；official observation 保持 typed | 持球/遮挡/传投/切镜评测集；不得把 blob 当球真值 | claims/VisualSpec 输入 manifest 与 unknown 文案 | G2 不出现 holder 矛盾；未通过则停 P1 |
| 12:00–14:00 Gate | 输出一个黄金回合 FactBundle/WorldState timeline | 核对约 9 个 tiny-gold 时点的 source/identity/geometry | 页面证据抽屉能回 StateRef/MetricRef；人工 review 只看这一个回合 | G0–G3 状态逐项写 PASS/FAIL/DEGRADED/NOT_RUN |
| 14:00–16:00 | PlayerObservation 2s mask/recompute；rule 仅 score | visibility/occlusion/passing lane 评测 | VisualSpec layer/occurrence consumer 契约 | unknown 进入 abstain；score 不显示百分比 |
| 16:00–18:00 | occurrence/source/presentation refs 接入 RunBundle | 实际帧几何与 spec anchor 对齐检查 | Claim→CommentaryPlan/caption；复用 gatekeeper/withdraw | 每句 narration 有 claim_ref/occurrence_id |
| 18:00–20:00 | API/worker 的 run-scoped stage I/O、failure bundle、Agent read-only contract | 给 runner 一条可执行本地命令和 wall-time 记录模板 | `overlay.py` 接 VisualSpec；页面接 `/manifest`/claims fixture | renderer 零 raw tracks/events 读取的代码验收准备 |
| 20:00–22:00 Gate | 组合一个 local RunBundle，准备 current pointer 条件写 | 复核 5s 原片→2D/overlay 的稳定性 | 20s story v0：play→freeze→options→narration→resume | 一条纵向切片可回源；高级失败可降级 |
| 22:00–00:00 | 记录 dependency/hash/remaining gap，禁止偷偷补写 truth | 10 个黄金回合只做 regression 选择与失败簇 | claims/VisualSpec/CommentaryPlan fixture 重放 | 失败样本保留；不 cleanup/unlink |
| 00:00–02:00 | 准备 10/7 Gate report 模板 | 自动导出 perception/geometry summary（不跑大训练） | 导出页面可见状态与 caption snapshot | 只进入 10/7 已注册 backlog |
| 10/7 08:00–10:00 | PlayerObservation 合同、动作空间 schema | visibility/occlusion 补注 | action taxonomy 与页面动作卡 | 一个 state 可序列化 |
| 10:00–12:00 | Rule Policy v0 统一 `predict(observation, action_space)` | passing lane/geometry candidate | 50 个状态标 best/second/wrong（人工时限 30–40m） | Gate 5：Top-3 + score，不叫 probability |
| 12:00–14:00 Gate | 汇总局部 Agent/反事实输入 | 人审 Top-1/Top-3 对照 | 页面显示 score/abstain/unknown | Gate 5 report 有 evidence refs |
| 14:00–16:00 | JEV adapter 只保留可替换接口；没有资源证据就 rule fallback | H800 minimal inference 作为条件任务 | 20 benchmark state 与 human label | adapter latency/shape 可记录，失败不阻断 |
| 16:00–18:00 | 记录 Rule/JEV/Human 的比较 manifest | 评估 latency/可见性/校准输入 | 结果只输出可解释 score | 不把 JEV 当事实或叙事模型 |
| 18:00–20:00 | Candidate generator + 0.5–1.5s constant-velocity 规则 | 轨迹前向误差/遮挡失败簇 | alternatives 解释模板 | candidate 有 source/as-of |
| 20:00–22:00 | DecisionValue/CreationValue sidecar，保持概率 null | space/gravity proxy 边界复核 | 贡献/限制语句模板 | 数值均能回 Claim/Metric |
| 22:00–00:00 Gate 6 | Actual/A/B/C 只在上游通过后汇总 | 10 黄金回合失败记录 | freeze→options→resume 画面 | 能回答“有哪些选择”，否则 P1 未成立 |
| 00:00–02:00 | 生成回归 bundle/失败包 | 只做已注册样本 | 只修显示/撤回文本 | 进入 10/8 backlog，不扩功能 |
| 10/8 08:00–10:00 | state summary 与 version refs | keyframe/clip 清单 | 清理 Teacher dataset，优先 200 个高质量 event | dataset 有 provenance/人工修正者 |
| 10:00–12:00 | Qwen3-VL smoke 仅在 P0 页面/事实链稳定时做 | 准备输入 clip | Teacher→CommentaryPlan 对齐 | 训练链路可跑即止，不追效果 |
| 12:00–14:00 Gate 7 | 记录 model/config/dataset digest | 评测样本隔离 | 展示一条带 refs 的解说 | LoRA/Teacher 失败仍可降级字幕 |
| 14:00–16:00 | 输出 2.5D JSON（若 P0 全绿） | 单关键帧 skeleton | commentary 接 PlayerAgent | P2 为可选，禁止阻塞 P0 |
| 16:00–18:00 | Blender input manifest | 静态 half-court/10 stick players | 转场 storyboard | 只做 5s 片段 |
| 18:00–20:00 | occurrence/presentation timing | 视觉一致性抽检 | Real→Freeze→Digital→POV transition | occurrence 与 source 时间能回源 |
| 20:00–22:00 Gate 8 | 组装完整 RunBundle | 记录 CV/geometry/runner 耗时 | 20s story v1 | 页面、证据、解说、降级同 run |
| 22:00–00:00 | performance manifest | 找最大耗时阶段 | UI 加载/失败态 | 不把两次彩排写成 p95 |
| 00:00–02:00 | 锁定可交 baseline | 保留失败/临时件 | 最小字幕/TTS 选择 | 只保留 P0/P1 可交项 |
| 10/9 08:00–10:00 | 锁 schema/config/model/image digest；修 CI 区域计划 | 锁 perception profile | 锁页面 asset/fixture 版本 | 建 release candidate，禁止新功能 |
| 10:00–12:00 | new-video run manifest→FactBundle | 未知片段 smoke | 页面读同一 run | 禁止手改中间 JSON |
| 12:00–14:00 Gate 9 | 编排 GateReport/remaining gaps | random unseen clip 验收 | evidence drawer/withdrawal | 失败自动降级，不回放旧 run |
| 14:00–16:00 | CloudFront/API/CDK/Agent invoke 证据计划，统一 us-east-1 | runner wall-clock/冷启动清单 | 页面显示实际/未验证服务 | resource output 不当 invoke 证据 |
| 16:00–18:00 | competition runbook 与 owner/回滚 | 现场校准/unknown 处理 | 评委操作路径、问答脚本 | 人工审核时间锁定 |
| 18:00–20:00 | MODE A/B/C/D 开关与 artifact 选择 | failure cluster → fallback | 页面明确 mode/degraded | 任一高级模块失败仍可交 baseline |
| 20:00–22:00 | 仅保存 golden demo 与 release bundle | 质量抽检 | 页面无痕/播放器/字幕检查 | 不清理任何文件 |
| 22:00–24:00 | 只修 P0/crash/deployment；不改架构 | 同上 | 同上 | freeze 完成 |

## 10/10 18:00–20:00 正式 packet/video 调优窗口

这是比赛日的固定 120 分钟时钟，所有路径都从新输入生成新 run，不能复用旧 H/holder 或旧 pointer：

| 时间 | 动作 | 最晚产物/负责人 |
|---|---|---|
| 18:00–18:10 | A 只读接收视频与 packet，记录 path/size/SHA/PTS/schema/grain/unit；B 探测编码与球队；C 打开 Inspector | InputManifest、packet inventory；G5 在 schema 未知时 NOT_RUN |
| 18:10–18:25 | B 跑已锁定 perception profile；A 记录 stage/status；C 准备页面 source/run header | observations/runtime profile |
| 18:25–18:40 | B 检查 2D/identity/homography/unknown；A 判定 builder 允许的 valid interval；C 标出可展示/withdrawn 层 | geometry/identity quality；失败时 Baseline/Access |
| 18:40–19:00 | A 唯一 builder 生成 WorldState/FactBundle，事件只到 T0；B 做事件候选；C 选 1–3 strongest occurrences | FactBundle、invariant report、candidate list |
| 19:00–19:15 | 三人共同选回合；C 建 ClaimGraph/ClaimGate；A attach manifest refs；B 附观察证据 | displayable/withdrawn claims |
| 19:15–19:30 | A 运行 rule Agent/反事实；B 复核 geometry/space；C 写 CommentaryPlan | score/rank + evidence refs；概率未知保持 null |
| 19:30–19:40 | C 生成受 Claim 约束字幕/可选 TTS；A 检查 source/run/version；B 抽检同步 | caption/audio + claim refs |
| 19:40–19:50 | B renderer 只消费 VisualSpec；C 页面装载同一 RunBundle；A 生成 release candidate | `VisualSpec`、视频、manifest、failure/degrade state |
| 19:50–20:00 | A 条件写 release/current pointer；三人无痕 QA、视频/字幕/证据回跳；只替换更好 candidate | 可提交 baseline；不得 19:55 才首次 render |

## 负载与 sole-owner 约束

1. A 是 `schema.py/state_builder.py`、StateRef/RunBundle、official typed join、API/worker/publish、Agent read bus 的 sole owner。A 不能同时承担 C 的 claim 文案和 B 的逐帧人工标注。
2. B 是 perception/court/ball 观测、quality report、renderer 消费适配和 CV regression 的 sole owner。B 不改 canonical schema；把 observation 提案交 A。
3. C 是 claims/VisualSpec/CommentaryPlan、静态页面、叙事/withdrawal/UI regression 的 sole owner。C 不从 raw tracks/events 取事实；页面 fixture 与真实 RunBundle 分开标识。
4. 每个 2h 块最多分配 45 分钟人审给一个人；9 时点 tiny-gold、50 action labels 和 200 event 清洗不能挤占同一人的接线时段。共同 Gate 预留 15 分钟，人工标签须登记 operator/manifest SHA。
5. `claims/claim_graph.py` 与 `visual_spec/spec.py` 已有 slice，不重复实现；`overlay.py` raw 旁路、commentary plan、occurrence consumer、run-scoped bus、release pointer 才是当前缺口。若 P0 页面/Truth/Run 未闭合，2.5D、LoRA、RAG、JEV 都降级或暂停。

## 12–15 个关键路径哈希（D fresh；status 与提交边界分开）

以下只记录关键源码/产物的 SHA-256，不读取凭证；D HEAD 为 `6c3ad613`，D dirty/untracked 状态按表列出。哈希是文件字节证据，不是接入/Gate 证据。

| 路径 | SHA-256 | D status / 说明 |
|---|---|---|
| `world_model/schema.py` | `313A1BCE8B5EDE72065B7CAC7E429F67AE974BBACC598A4A3BDB23AAC86AF91D` | clean；v1 语义仍有单位/unknown/StateRef gap |
| `world_model/state_builder.py` | `A761C1DCA509C79FC1E843BFE94A96AAD11FF0F4D1243DA0EE576CF9E8F918C5` | clean；唯一 writer，但裸 t/track |
| `world_model/ball_possession.py` | `AB8EC83B89ECCEE79FD5A9FF0E7A936C3F0F74628FD04020AB63557C460EDDC2` | clean；blob/last_holder prototype |
| `world_model/player_agent.py` | `893439DC023F2F941D74953092AC5D7CD774D5EBCAFFB1D76E101B9A300FBD64` | clean；单帧/false fallback gap |
| `claims/claim_graph.py` | `30CBAA319F2678932393C072801DCB521970E066E71E6577604BF7670AD9133C` | `??`；D HEAD 不含此源码 |
| `claims/claim_graph.json` | `FABD9B5DB5C8CDE44E123E822AA44BA8F76294426610C0ADEEF416226D390AB5` | `??`；静态 11-claim artifact |
| `visual_spec/spec.py` | `3CADAEAEEA138BC0E0FC2A1E626EACF2B61E0DF869A16E0009F3879F7C4AB079` | `??`；D HEAD 不含此源码 |
| `artifacts/gold/episode_houdal_0201/visual_spec.json` | `2061FBF88174E8B3B109933C2DC3D3004DAF34EA73909B516D964220BBEB47FA` | ignored artifact；V8 PASS 仅静态证据 |
| `cv/render/overlay.py` | `13312925D868A03318DBF2AC1455C71C064C57D757B3391000879290FA7EA13D` | clean；raw tracks/events bypass |
| `agent/commentator/agent.py` | `FFB331908D486105AE27FBBCC2D83EF4D6881256FE3577500C05738B47E0947B` | clean；raw bus → bare t/text |
| `aws/web/index.html` | `29C34C98EBE690C19EF865B27C0B4F1ABA484F37AF0065CE12BAC475B6BE9815` | clean；真实静态前端 |
| `aws/pipeline-worker/worker.py` | `CDF6263F49968B54D017FDDF71F70CC9DAC27E3010BC0A6644BF2FB17E76F4E2` | clean；cloud-demo/bus/default |
| `aws/agent-runtime/commentator/tools/_bus.py` | `220516AB2442396E235F7F2BD3C71B80D5D98AA24D20070F19B48483CBA43821` | clean；local fixture bus |
| `aws/cdk/nbaws/frontend_stack.py` | `62545134CB8A5119DC1CAF73113F059A0D53B0E0CF9E8C36626CC13DC8C0AC5A` | clean；CloudFront/S3 resource declaration |
| `.github/workflows/aws-ci.yml` | `82976890E3F92AC15AB63A58F51AF2A68B5A740AFB04AD33A9304C96AA85B3FB` | `M`；default region still `ap-southeast-1` |

C 与 D 的 `schema.py/state_builder.py/player_agent.py` 字节哈希不同，说明不能把旧 C 版本当 D fresh；D 的 `ball_possession.py` 哈希相同。这里没有读取任何 credential/secret 文件，也没有云端查询。

## 文档 ACK 与 remaining gap

- 已完整读取 C `AGENTS.md`、`docs/CHAMPION_ROADMAP.md`、10/5–10/9 手册、CV Agent 逐字稿、`docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`、两份 10/6 P0 spec，以及 Handoff §39 末段。
- WorldState 合同 SHA-256（C 当前）：`A5788E8B0335A24F1CB97A2507F6276896144B1B73190EE2A69B281B037FB20F`；路线图 `25D96BFEFABC49C96197C92897972A50523BBD4696A20CD1BA2D75631B28B66A`；手册 `C298EF073E2B1D358122150DB8E8542171F33F5E1E292AD16737E0CC7B9575E5`；逐字稿 `5189D3C7B6EA7DEE7CF3722E795B2D4F5B6C507C3FBA80939969DE1C1CAEA79B`；P0 主文 `15349403F7A2805CE72EC056BDC946FBB4C4DC9DF19B8179F0ADECA38C2564B7`；P0 现状 `75D1CF0157C4B8BD4C202E7013DCEDA8521BEDB4D6A4473E78DE2F2FC6D8539B`。
- 当前 remaining gap：StateRef/units/unknown 尚未闭合；ball/court/official 仍是 observation/sidecar 或 rehearsal；renderer、commentary、page、Agent 没有同一 versioned RunBundle 消费证据；occurrence 只存在 VisualSpec 内部编排；无 release/current pointer；CI 区域口径冲突；AWS resource output 不能当 deploy/invoke；正式 packet、现场 wall-clock、Agent read bus 和 CloudFront fresh run 均未实测。
- 所有 Gate 证据必须落在 run/commit/config/media/schema/model/gold hashes、positive/negative/tiny-gold、failure bundle 和 remaining gaps；不以资源定义、台账时间、历史测试绿或产物存在替代接入。

