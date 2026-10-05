# 2026-10-05 模块缺口与 Gate 证据矩阵

## 审计边界

- 观察窗口：2026-10-05 03:18:30–03:30:55（Asia/Shanghai）。仓库 HEAD：1190dc1ad19972ed39621e5f763e6d7ad571048c。观察开始时已有约 2,273 个 dirty 条目，末次计数约 2,278 个。源码和用户 dirty 内容未回滚、覆盖、删除。
- 范围：只检查当前工作区中 HOU–DAL 预演链路、world_model、cv、agent、aws、tests、小型 JSON/JSONL/CSV 产物。没有遍历大视频、权重、三方目录，没有读取密钥文件、调用外部 API、调用模型、部署或远端写入。
- 证据等级：E0=源码/入口存在；E1=本地产物存在且有路径、时间或 hash；E2=本轮直接读取、计数、hash 或本地 schema/test 校验通过；E3=入口在同一运行链真实连通；E4=满足路线图或门禁的量化验收且有可复跑日志。存在不等于接通，历史日志、合成 fixture、CDK synth 不能代替线上验收。

### 交付时点增量（不回写原观察窗口的证据等级）

共享工作树在交付复核时已推进到 HEAD `0d7ea20fc91f25d874e92d5b999213cff0e773cf`，并出现未跟踪的 `world_model/player_agent.py`（SHA-256 `B0A478A279F5D32EF8225B6C9918A7537D18B07A367D79029FCB5C7BA7E6EFC9`）和 `world_model/ball_possession.py`（SHA-256 `2DDEEFF9B3540071C6CCFAB6B7D2D45A59A4B35786B0FFEA2D21C8966B139E37`）。所以 Gate5/资产11中“未找到”的表述只适用于上面的原观察窗口。此次有界复核确认这两个文件存在并读取其接口，但没有执行、集成或质量验收：player v0 仍从完整帧派生并复用既有 pressure，把规则权重作为 `prob` 输出；ball v0.1 会沿用上次 holder，并把未持球队员写为布尔 false。它们不满足本方案的 v2 来源/时间合同、局部派生防泄漏、概率校准和 unknown 持球语义，且目标目录 `agents/player/`、`counterfactual/` 仍不存在。故新增代码只提升到“候选原型存在”的 E0，不能据此改判 Gate5/6 或下游闭环。

## 先给结论：Gate1 的真实边界

用户口径的“Gate1 已达”可以由一份真实 run 的统一 JSONL 结构来核实，但当前证据只支持 Gate1 结构输出达成，不能支持四项语义验收全部达成。

证据 run 是 artifacts/runs/20261002-164143-0362da728ad6。meta.json 明确指向 HOU–DAL 预演视频，run_id=20261002-164143-0362da728ad6、badge=REHEARSAL、online_first_pass=true、tracker=bytetrack.yaml、frames_written=742。worldstate.jsonl、worldstate_cone.jsonl、worldstate_graph.jsonl 均有 742 行；本轮用 world_model.schema.FrameState.model_validate 逐行校验，三份均为 742/742 通过。因此，Gate1 的“真实视频→统一 FrameState JSONL”证据是真实产物，不应被路线图仍然未勾选的 checkbox 否定。

但作战手册对 Gate1 的明确画面是：真实 3–5 秒视频、10-ish player detections、2D court dots、WorldState JSON。该 run 的分母为 742 帧和 4,468 条 player records：players_per_frame_mean=6.0；court_xy 有效值为 0/4,468；ball 的 xy 为 0/742；official_stats.source 为 none 的帧为 742/742。cone 和 graph 是后处理文件：attention_cone 有 4,460/4,468，graph 的 pressure_score 有 4,197、gravity_proxy 有 2,885、edges 有 18,050（587/742 帧），但都没有把 court XY、ball、官方指标补回来。第一行还可见多条 track_-1 REF 记录；这不是稳定身份。

可复核入口是 world_model/state_builder.py:5-10,37-99（读取已有 tracks.jsonl、events.json、team_map.json 后写 worldstate.jsonl）、world_model/attention_cone.py:3-11,45-67（读取 WorldState 后另写 cone 文件）和 world_model/graph_builder.py:3-6,60-116（读取 cone 后另写 graph 文件）。cv/rtchain/pipeline.py:5,80-147 当前只把感知结果写入 tracks.jsonl 和运行指标，没有导入 world_model。所以当前复现边界是“已有 run 可校验，三个离线入口可审查”，不是“rtchain 在线一次产生完整 WorldState”。

本轮没有用这些入口覆盖既有产物；这是因为工作区存在大量用户 dirty 内容，且 AGENTS 要求禁止未经确认的覆盖。若要复跑，应先复制到用户指定的新 run 目录，并记录原始输入 hash、命令、依赖版本和输出 hash。

## Gate 快照

| Gate | 路线图/手册原验收 | 当前直接证据 | 判定 | 最短阻塞链与降级 |
|---|---|---|---|---|
| Gate1 | 真实 3–5 秒 + 10-ish detections + 2D dots + WorldState JSON | 742 行 JSONL；FrameState 结构 742/742；均值 6.0 人/帧；court_xy 0/4,468、ball xy 0/742 | 结构 E2；总 Gate 未闭。用户所说“已达”应标为结构达成，而不是四项字段齐全 | 先把 calibration/ball 入口接到 state_builder；无法救时按模式 B（2D+规则）交付 |
| Gate2 | 原视频→Freeze→2D court→球员点→轨迹→压力/空间，稳定 5 秒 | 现有 render 读 tracks/events；没有有效 WorldState court XY/space；D3 主段 coverage 0.874 | 未达 E4 | 先交 2D tracks+人工单应标注，再展示压力/空间缺失提示 |
| Gate3 | 真实挡拆的 handler/screener/primary/help、distance、speed、edge relations | events-l2l4.json 只有 14 events（8 shots、6 makes）；没有 PnR 角色标注或 PlayerObservation | 未达 | 以一个人工确认的 PnR clip 做最小回归；失败则只交 shot/make 事件 |
| Gate4 | 一个挡拆回合输出 timeline+Graph+Cone+Gravity+Space | graph/cone 文件存在，但 court XY、ball、space {} 均无；gravity 是同帧中位 proxy | 未达 E4；有局部 E1/E2 | 明确显示 proxy/unknown，降为 Graph+Cone 解释，不宣称因果 |
| Gate5 | WorldState → Top-3 Action + Probability | 未找到 policy/action-space/PlayerAgent 入口或 Top-3 产物 | 未达 | Rule Policy v0，输出可追溯概率；没有概率就不展示 A/B/C |
| Gate6 | Freeze → Actual+A/B/C + probability/risk/xFG/space → resume | 未找到 counterfactual/value/contribution 代码或产物 | 未达 | 只做 Actual+证据卡片；不得把叙述性“如果传球”当反事实 |
| Gate7 | Teacher dataset→LoRA→inference 闭环；手册要求 200 个高质量 event，先 10–20 sample/1 epoch smoke | 391 个 GLM scene tags、108 个 mixed event candidates、4,658 个 MM pairs；Omni adapter 存在，但未发现 Qwen3-VL-8B tactical Student 的训练/推理闭环 | 未达；数据量不能替代 schema/训练闭环 | 先 HOU–DAL 200 event 严格 schema+人工审，再 tactical Student smoke；语音 Omni 单独标注 |
| Gate8 | 20 秒比赛→freeze→options→attention→counterfactual→contribution→result→commentary | overlay 仍读 tracks/events；narr_fixture.json 为 online_first_pass=false，现有 narration 含乱码；无 WorldState→planner→voice time map 证据 | 未达 | MODE D：official stats/已核事件+字幕；语音失败时字幕交付 |
| Gate9 | 未看过片段端到端 perception/world state/agent/counterfactual/commentary/render | 未见 holdout run 或不可修改中间 JSON 的全链日志；现有 run 是 3249.98 秒附近预演片段 | 未达 | 冻结 9600–9700s holdout，单命令新目录运行，保存全阶段 hash |
| D1/D8 | CDK/AgentCore、S3、CloudFront、API、frontend 和最终证据 | aws/cdk/cdk.out 有本地模板和 validation report；没有 deploy URL、AgentCore invoke log、CloudFront smoke 或 holdout 发布证据 | 本地 synth E1/E2；云交付未证实 | 先保持本地模式；账号到手后再按 runbook 部署，不能把 synth 写成 deployed |

## 24 资产矩阵

“本轮验证”列只记本轮实际读到或计算过的事实；“验收条件”列分为已有源阈值和新建议，标有[新建议]的不是仓库现行门禁。

| # | 资产/路线图 Owner | 源码、产物和真实连接 | 本轮验证与缺口 | 阻塞、降级、验收条件 |
|---|---|---|---|---|
| 1 | Court calibration / CV、B | _annot/spatial/、solver、cv/spatial/；artifacts/spatial/calibration-20261002-161807.json | 334 frames，main coverage 0.874，valid 98、edge 193、invalid 43，14 main segments、valid segments 8；尚未把 H 写入 WorldState | 已有源阈值 D3：reproj ≤8 px、edge ≤15 px、coverage ≥90%、脚点 ≤0.60m；当前整体 coverage 不过。降级人工单应并标 origin=manual，但不得让人工成为唯一主路径 |
| 2 | Player/Ball detection / CV、B | _annot/runs/pose_finetune/、cv/rtchain/perception/tracker.py；pose 模型解析 kpts17 和 bbox | COCO17 pose 训练存在；tracker 解析 pose/player 结果，没有 ball 类输出；WorldState ball xy 0/742 | “player 17”与 ball 不能混称。[新建议]在 10 个 HOU–DAL 片段逐类报告 player/ref/ball precision/recall，ball 未达阈值时走字幕/事件降级 |
| 3 | Tracking / B | ByteTrack 入口 cv/rtchain/perception/tracker.py:41-70；742-frame tracks/worldstate run | 真实 run 使用 ByteTrack；均值 6.0 人/帧；track_-1 多次复用，尚无 ID-switch/5s 统计 | 已有源目标 D2：主轨迹段 ID switch ≤2 次/段；[新建议]对 10 个 5s clip 给出每个 player/ref 分母和 switch count，不能用总帧数代替 |
| 4 | 2D court XY / B | cv/spatial/alignment.py、calibration artifact、detect_events.py 有局部投影 | worldstate*.jsonl 的 court_xy 0/4,468；150s 事件层局部投影不等于 WorldState 全场接入 | 阻塞 #1→#5；[新建议]目标帧中 valid H 和有效 foot 投影各 ≥90%，保存 raw keypoint/H/reprojection provenance |
| 5 | WorldState schema / A | world_model/schema.py（FrameState/PlayerState），state_builder.py；三份 JSONL | FrameState 结构逐行 742/742 通过；PoseLite 只留 ankle/hip/shoulder/nose 五个点；未含 provenance、edges/graph 字段；默认 null 让空字段看似完整 | 路线图 checkbox 仍未勾选是文档滞后，但 schema/产物确实存在。[新建议]schema validation、source/video/run/stage/hash 必填，要求 null 有原因码；Graph schema 单独版本化 |
| 6 | Kinematics / A | state_builder.py 写 pixel velocity；graph_builder.py 使用 dist_px | velocity 只有 119/4,468，最大 speed 13,619.85 px/s，median 43.32；无 acceleration、court-unit heading；当前值只能叫 px/s | 轨迹切镜/ID/像素单位未解决。[新建议]v1 兼容可用 ft/s（必须保留 unit/source/scale），拟议 WS2 canonical 为 m、m/s、m/s²、heading，raw/native ft 与 px/s 留 provenance/compat；在 3–5s clip 报 p50/p95 与 invalid reason，暂时只显示像素箭头 |
| 7 | Pressure/Space / A | graph_builder.py:32-88 有 nearest cross-team pixel distance、pressure_score、same-team median gravity；没有 space_control.py | graph pressure_score 4,197/4,468，gravity proxy 2,885/4,468；distance_ft、closing_speed 仍 null，space 742/742 为 {} | 不能将 pixel distance 叫球场压力或空间控制。[新建议]以 valid XY 做 Voronoi/distance field，10 个黄金片段人工标注 open/closed space，输出 precision/recall |
| 8 | Probabilistic Attention Cone / A | world_model/attention_cone.py；cone artifact 由离线入口生成 | attention_cone 4,460/4,468；固定 high/medium/peripheral ±35/60/90，依据鼻—肩/髋方向；未接 velocity、ball、occlusion/LOS | 只能叫 probabilistic cone，不能叫 eye tracking 或意图。已有源指标是 human judged target inside cone；[新建议]10 clips、每人每 clip 一个 target/unknown 标签并报告分母 |
| 9 | Gravity Proxy / A | graph_builder.py:76-88 以同队同帧中位距离计算 Actual−Expected | 2,885 条 proxy；没有官方 gravity source、没有贡献归因验证；公式是 pixel proxy | “official gravity”仍不可用，proxy 不证明因果或真实意图。[新建议]proxy 与 10 clips 人工“谁吸引防守”标签仅作相关性报告，禁止当 official/causal |
| 10 | Spatial Graph / A | graph_builder.py:90-116 输出 edges 到 graph JSONL | 18,050 edges/587 帧；节点只来自 players，dist 为 px；同帧跨队关系标记逻辑粗，缺 ball/basket/visibility/assignment | 不能验收 PnR graph。[新建议]至少一段人工确认 PnR 需有 handler/screener/primary/help 节点、edge provenance、单位和角色置信度 |
| 11 | Player Agent×10 / A | 未发现 agents/、PlayerObservation、10-agent入口；现有 agent/commentator 是事件解说 | 本轮目录扫描仅见 world_model 四个源码文件；无局部观测裁剪、visibility/occlusion、球员身份决策 | blocker。降级为无 Agent 的规则摘要；Gate5 前不得说有球员选择 |
| 12 | Policy 三层 / A | 未找到 rules/learned/JEV predict(observation, action_space) 的本地入口 | 没有 Top-3 action/probability 文件或 benchmark | blocker。先实现/验证 Rule Policy；[新建议]20 benchmark states 记录 Top1/Top3、latency、Brier、ECE，概率和=1 |
| 13 | Counterfactual Engine / A | 未发现 action_space/candidate/value/contribution、counterfactual/ | 没有 A/B/C、DecisionValue、CreationValue、0.5–1.5s short rollout | blocker。降级 Actual+evidence card；任何“如果传球会…”必须标作假设，不能进入 factual narration |
| 14 | Event Detector / A+C | cv/scripts/detect_events.py、events JSON、events-l2l4.json；pose/scoreboard/audio 多源 fusion | 当前 artifacts 有 25 events（旧 events.json）及 14 shot/make events、7 segments；没有 screen/pass/drive 完整 taxonomy | 事件层存在但未统一到 WorldState/17+ taxonomy。[新建议]30 real event clips，每条 source/provenance/conf/event-window 可回放 |
| 15 | Teacher strict JSON / C | tools/mm/tags_53_local.jsonl 391 rows；GLM-5.3-flash 391/391，parse/raw error 0 | schema 是 scene tag（shot_type/court_zone/action/offense/players_hint/excitement/scoreboard），不是手册 8-field event Teacher；内容含骑士、掘金、湖人、黄蜂、studio 等非 HOU–DAL | 不能把标签行数当 Teacher event。[新建议]200 HOU–DAL event，严格 schema、source frame range、human review、unknown policy、分层 train/holdout |
| 16 | Tactical Student / C | 未发现 Qwen3-VL-8B Student 代码、训练 run 或 inference artifact | 现有 Omni adapter 是语音/多模态输出资产，不能代替战术解释 Student；无 dataset→LoRA→inference 闭环 | blocker。手册已有 smoke 10–20 samples/1 epoch，正式 200–500 curated；缺失时走 Teacher/规则字幕 |
| 17 | Student 语音解说 / C | _annot/runs/omni_lora_v3_anneal/README.md、adapter_config 存在；历史 MAST-log 有训练叙述 | adapter artifact 可证明模型资产存在，但本轮未重跑训练或在线 inference；不等于已经接收 WorldState/narrate | 保留为历史/本地 artifact，不写成当前 Gate7。验收应为固定 held-out narration、引用 evidence id、文本时间戳与音频 time_map |
| 18 | RAG 球员知识 / C | knowledge_base/、AWS KB 相关代码/文档存在；agent/commentator 可读取 metrics/events | 本轮未把 KB 检索结果接到当前 WorldState；路线图已指出 36 源含跨对手混入 | 按 HOU/DAL、比赛日期、球员名过滤；[新建议]每句实体/数值保留 source_ref，跨队内容不能进入 target factual path |
| 19 | Renderer / B+C | cv/render/overlay.py 读 tracks/events，含 trail/marker/arrow/event card/shot fan/timeline | 这是可用的 tracks/events renderer，未读 WorldState；没有 cone/pressure field/A-B-C/space；shot fan 是 baseline，不是 official xFG | 交付可降级为现有 2D overlay+字幕。Renderer Gate 需固定输入 hash、输出时长、音画 sync；已有 D5 是 <5min 且无漂移 |
| 20 | TTS/语音 / C | agent/commentator/voice/bridge.py 为 Nova Sonic 接口，start/speak 抛 NotImplemented；tts_fallback.py 有 Polly 代码，MockBridge 可打印 | 本轮未见 Bedrock/Polly 真实音频 run、时长或 time_map；未发现专门的 time_map.py；schemas/annotation.schema.json 的 time_map 只是可选数组字段，overlay 使用源视频 t，不是 AV 漂移测量；现有 narration JSON 含替换字符 | 先字幕；若 Polly/Sonic 任一真实产物，必须保留 audio hash、句级 t0/t1、AV drift。不能把 Omni adapter 或 MockBridge 算云语音已接 |
| 21 | 2.5D+Blender POV / B | 未发现可验收 2.5D skeleton/Blender output 的当前链路 | current WorldState 无 court XY/ball，无法可靠填 player xyz；没有关键帧 provenance | P2 降级，优先做 5s 2D freeze。手册明确不牺牲 2D 追全场 3D |
| 22 | AWS 交付 / A | aws/cdk/ 三栈源码；aws/cdk/nbaws/backend_stack.py:74-78；aws/cdk/cdk.out 模板、manifest、validation report | 源码把 FargateTaskDefinition.cpu 写成 4、memory_limit_mib 写成 16384，synth 模板为 Cpu="4"/Memory="16384"，validator 报两个 warning。这里的 4 是 4 CPU units，不是 4 vCPU；按 CDK/ECS 语义 4 vCPU 应写 4096，4096+16384 才是有效容量组合。warning 不是 AWS 部署验证，也不等于已看到 ECS 注册错误；当前没有部署、CloudFront、AgentCore invoke、S3/API smoke | 仅本地 synth E1/E2。将 CPU 字段改为/复核为 4096 CPU units 后重新 synth；保留官方参考 https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_ecs/FargateTaskDefinition.html 和 https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html。必须在账号部署并保留 URL、invoke log、artifact hash，不能称 all green |
| 23 | 解说叙事模板 / C | agent/commentator/agent.py 以 events/game_state/metrics 产出带原事件 t 的 JSON；eval latest avg 9.5 是历史 commentary fixture | 没有 WorldState/PlayerAgent/counterfactual 输入；c3 仍缺 tactical event annotation；不能生成已证“谁创造” | 只叙述已有事件/官方锚点；反事实叙事等 Gate6 后再开。验收逐句 source/evidence id 和 unsupported claim rate |
| 24 | 数据飞轮 / 全员 | tools/mm/、_annot/runs/、golden/queue 相关路径存在；tags 391、mm_pairs 4,658、event_cand 108 | event_cand 分布 game_action 44、studio 20、timeout 20、replay 14、halftime 6、game_start 4，明显混合全场内容；mm_pairs consistency high 51、mid 4,607，没有 event-level human gate | 先 HOU–DAL event provenance→人审→Student；不能用 4,658 对替代 200 curated event 或云训练验收。失败时保留 Teacher/规则/字幕三段降级链 |

## 关键语义边界

### Pose17、court48、ball/ref/player

_annot/dataset/pose/data.yaml 和 pose run 是 COCO 17 点玩家姿态；_annot/spatial/ds.yaml 的 kpt_shape=[48,3] 是独立的 48 点球场关键点。两者不能以“关键点模型已训练”互相替代。world_model.PoseLite 只保留 5 个聚合点，属于 WorldState 的轻量投影，不是 17 点或 48 点的验收。

当前 tracker 的类别实际是 pose/player 结果，team_assign.py 通过躯干 HSV 聚类将轨迹粗分 HOU/DAL/REF；它不是 ball detector，也不是球员姓名识别。team_map.json 有 202 条轨迹映射（HOU 69、DAL 50、REF 83），但 WorldState 仍有 332 个 player_id、其中大量 track_-1，不能把 team label 叫作 player identity。_annot/work/identity.json 只有 6 条 HITL 身份确认（种子/待扫描），没有完整 roster、号码 OCR 投票、ReID 或 name-to-track 证据。

### 官方对标、可用数据、proxy

cv/metrics/official_adapter.py 是只读适配器：其文档明确 xFG 序列无时间/球员锚点，需按 CV shot pattern 对齐，并输出 src=official_cn_api；本轮没有网络调用或 adapter run。当前 742 帧 official_stats.source=none，所以不存在“官方 xFG/Gravity 已注入 WorldState”的证据。shot fan 也只是 renderer baseline，不能冒充 official xFG。

graph_builder.py 的 GravityProxy 是同帧同队距离中位数的 Actual−Expected，pressure 是 pixel distance 的归一化 proxy；这可以作为候选特征，但没有动作反事实、控制实验、球员意图标签或 causal estimate。Attention Cone 是头/肩/髋方向的概率扇区；它不证明真实注视、意图或“谁创造了空间”。

### Omni 训练资产、narrate、云部署

Omni v3 adapter 和 README 是模型资产/历史训练证据；没有把它接入当前 WorldState→planner→narrate 的闭环。agent/commentator/voice/bridge.py 的真实 Nova Sonic 方法仍为 NotImplemented，MockBridge 只打印；Polly 代码也没有本轮云执行日志。narr_fixture.json 的 online_first_pass=false，现有 narration 文本含替换字符。AWS cdk.out 只能证明 synth/template 生成，不能证明账号部署、AgentCore invoke、CloudFront 或云 TTS。

## 阻塞链与可落地的验收顺序

1. P0：输入与事实源。在新 run 目录复跑 target clip；保存源视频 hash、model hash、command、依赖版本。将 calibration H、valid foot/court XY、ball detector、track identity 和 events 以同一个 versioned WorldState 写出。必要字段 null 时写 reason/source，不能依靠 Pydantic 默认值掩盖缺失。
2. P0：Gate1/2 回归。先使用手册的 3–5 秒和 5 秒片段。每帧报告 players、ball、valid court XY、ID switch、scene cut；D3 继续使用既有 source threshold（reproj ≤8px、coverage ≥90%、foot ≤0.60m），不把当前 0.874 coverage 四舍五入为通过。
3. P1：Gate3/4。人工选择一段真实挡拆，标出 handler/screener/primary/help 和 frame window；只对该段输出 graph/cone/pressure/space。Gravity 只标 proxy，space/ball/official 缺失就显式 unknown。
4. P1：Gate5/6。先 Rule Policy，再 20 benchmark states；输出 Top-3、概率、latency、Brier/ECE。通过后才生成 A/B/C；每个 alternative 都要有 action assumptions、rollout horizon（手册 0.5–1.5s）、evidence refs，不能让 LLM 自由补事实。
5. P1：Gate7/8。清理 HOU–DAL 事件为至少 200 个高质量 event（手册已有数量目标），严格 schema+human correction；Qwen3-VL-8B tactical Student smoke 10–20/1 epoch 后再做 200–500 curated。20s Demo 要逐段保存 CV、WorldState、policy、teacher/student、render、audio time_map 的耗时和 hash。
6. P0 release：Gate9/云。锁定未看过的 9600–9700s holdout，禁止人工修改中间 JSON；单命令生成所有阶段 artifact。云门禁另行保留 CDK synth、deploy URL、real AgentCore invoke log、CloudFront/API/frontend smoke；本地证据不得填云证据。

### [新建议] 量化条件（与已有源阈值分开）

| 条件 | 建议的可测分母/结果 |
|---|---|
| Gate1 结构 | 一份新 run：source/run/model/stage hash 齐全；742 只是当前样本，不是目标数字；schema 逐行 100% 通过；在 3–5 秒目标帧中，10-ish player/ref/ball 类别和 valid court XY 各有明确分母 |
| Gate2 2D | 连续 5 秒有效帧比例 ≥90%；每个 track 有 XY/单位/来源；连续轨迹 ID switch 计数可复核 |
| Gate3/4 | 1 个真实 PnR，角色字段和每条 edge 都有 frame/source/conf；10 个黄金 clip 重跑一致 |
| Gate5 | 20 benchmark states；Top-3 概率和=1；报告 Top-1、Top-3、Brier、ECE、latency |
| Gate6 | 10 个黄金回合每回合 Actual+A/B/C；每个选项有风险/空间/xFG source 或 unknown；恢复到原片段时间戳 |
| Gate7 | HOU–DAL 严格 event ≥200；train/holdout 不重叠；tactical Student 训练→inference 可复跑；Omni voice adapter 单独报告 |
| Gate8 | 单个 20s clip 每个过渡节点有 artifact/hash/time；narration 每个事实有 evidence id；audio/subtitle 无漂移报告 |
| Gate9 | 固定 unseen holdout 端到端一次，无手改中间 JSON；生成 perception/world state/agent/counterfactual/commentary/render 全套日志 |

## 本轮检查记录

- D:/anaconda3/python.exe -m pytest cv/tests agent/tests --disable-warnings -p no:cacheprovider：44 passed in 3.79s。该套测试验证 contracts、queue、events、spatial、metrics adapter、state store 和 offline commentary，不等于 Gate1–9 端到端通过。
- aws/cdk/nbaws/backend_stack.py:77-78 和 aws/cdk/cdk.out/NbawsBackend.template.json 显示 WorkerTask 的源码 cpu=4、memory=16384，模板为 Cpu="4"/Memory="16384"。这里是 4 CPU units，不是 4 vCPU；官方 CDK/ECS 语义下 4 vCPU 应为 4096，4096+16384 是有效组合。CloudFormation Validate conclusion=success 但有两个 warning；warning 不是 AWS 注册或部署结果，不能写成“已拒绝”，也不能写成“已可部署”。需将 CDK CPU 字段按 4096 复核后再 synth。官方参考（本轮未联网抓取）：https://docs.aws.amazon.com/cdk/api/v2/python/aws_cdk.aws_ecs/FargateTaskDefinition.html、https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html。
- 未调用 OfficialMetricsAdapter、GLM/其他模型、AWS、浏览器或远程服务；未读取或写入密钥；未删除文件。所有产物均来自现有工作区读取和本轮只读检查。

## Windows Canvas 有界检查

C:\Users\Charles\.cursor\skills-cursor\canvas\sdk\index.d.ts 存在，大小 3,725 bytes，mtime=2026-06-24 07:31:28，SHA256=9FB5F6F59B8D98FE4C963496A63183A753F7B1E8E151829C51CC3BCE163D87AD；类型声明包含 Canvas API、组件和 useHostTheme 等导出，说明 SDK 类型文件可读取。

C:\Users\Charles\.cursor\projects 目录存在；只读扫描其 JSON/JSONL/MD/TXT 未找到能准确指向 D:\Desktop\NBA AWS 的工作区目录/映射。因此只能确认 Windows SDK 文件存在，不能确认该 workspace 的 Canvas project mapping；本轮没有安装、创建全局配置或启动 Canvas。

## 可追溯产物索引（主要 hash）

| 产物 | SHA256（本轮读取） | 用途 |
|---|---|---|
| artifacts/runs/20261002-164143-0362da728ad6/meta.json | 3A6E438FBE6CC70080BB403E9D1196B1B53C25AA0A9D624836C6A7BFA2D4979E | run metadata、入口/运行指标 |
| artifacts/runs/20261002-164143-0362da728ad6/worldstate.jsonl | E5B7572122BEAEE4D1B9A68EE550FF7AC2AF25B7CB23812E2F47492AE9969404 | Gate1 结构产物 |
| artifacts/runs/20261002-164143-0362da728ad6/worldstate_cone.jsonl | 2C69779C51E1EC6307A192D97F934B0BBDFB71C653DABD3A5207DC8ABF704B28 | cone 后处理产物 |
| artifacts/runs/20261002-164143-0362da728ad6/worldstate_graph.jsonl | 0C1BA0F97184C7CC5AFAB85BF7D37FD5EEB4D88F7F8F8F2C3E4D004AEB9D8F0A16 | graph/proxy 后处理产物 |
| artifacts/runs/20261002-164143-0362da728ad6/events-l2l4.json | 853DD323DCD01ACD5FE3D2A47D9C791889BB702C90E539CEB487A2ECCF74AD4 | 14 条 shot/make 事件 |
| artifacts/runs/20261002-164143-0362da728ad6/team_map.json | 1305231AA93942808E8529DAEAFCC0995F29AB55B23BD2BA4EDD0D41DDBB8937 | 202 条粗分队轨迹 |
| artifacts/spatial/calibration-20261002-161807.json | 4475287226A3B39B3253FEE2B2F25862CD9CE249A5BF8DF0132F18664BFAEC91 | D3 标定边界 |
| artifacts/benchmarks/bench-20261002-145908.json | 4D0355E053F11536C5BAFAC7C215FA5133712873B29B035EB80D2EE93478A78F | 640/960 live 与 full-block benchmark |
| tools/mm/tags_53_local.jsonl | 09188D6AB9A7D45D0030C9AF1F9EF92AD8F133CB9A46B16075DAC77F398171B1 | 391 scene tags，非严格 event Teacher |
| tools/mm/cloud_pairs/event_cand.jsonl | A1A09D2BC261FF9419BC7681461C3B7BCF0E288B00F721FE279D22D77370EF65 | 108 mixed event candidates |
| tools/mm/cloud_pairs/mm_pairs_v53.jsonl | ACB3B211140FD7272CE288EEDD03DE491E99437816E1C31A2A94BAB6A88E793E | 4,658 multimodal pairs，high 51/mid 4,607 |
| _annot/runs/omni_lora_v3_anneal/README.md | 14AC08ED0DAFE6B0AD07CD902F638B6190FC8103F7A24386ECD045DE1F15C012 | Omni adapter 训练说明，历史/本地资产 |

Hash 仅绑定本轮观察到的内容，异步会话继续写入后需重新取 hash。

