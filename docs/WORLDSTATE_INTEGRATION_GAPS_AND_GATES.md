# WorldState 接入缺口与完整 Gate（court / ball / possession / PlayerAgent / official metrics）

> **状态：必读实施合同；不是完成声明。** court、ball、possession、WorldState、PlayerAgent、official 及 Graph/Renderer/Narrator/Counterfactual 负责人开工前读完，并按 §14 在自己的日志 ACK；未收到 ACK 不能推定已读。
> **优先级：** 本文不替代 `AGENTS.md`、[路线图](CHAMPION_ROADMAP.md)与两份冠军原文。本周期范围/工时以[黄金回合规格](specs/2026-10-05-黄金回合纵向切片.md)和 ADR-0001–0006 为准，接口/Gate 强度以本文为准。保留用户“Gate1 已达”裁定，但只解释为结构进展，不外推为强事实闭环。
> **范围：** 本文只定义接入顺序、接口边界、证据和 Gate。没有修改生产代码，没有启动训练、全视频推理、部署、云模型/API，也没有读取凭据或删除文件。

## 0. 审计时点与结论

任务初始 HEAD `7710d3dc…`；742 帧统计来自 2026-10-05 04:42–04:45 扫描，定稿校验于 17:03 +08:00、fresh HEAD `13c57ffac82d3736d97f63d94a95352a3b1d2248`。标签：**CURRENT**=直读，**REPORTED_NOT_RERUN**=仓库报告未复跑，**HISTORICAL**=旧审计，**PROPOSED**=未进生产。

根因是上下游合同未闭合：空间、时间和身份键不唯一；球观测/地面点/控制混用；unknown 被 false 或旧 holder 吞掉；Agent 使用单帧与全局派生量；rehearsal 模糊对齐而正式 packet 未知。

### 0.1 三层状态，禁止混写

| 层级 | 可以宣称什么 | 最低证据 | 当前判断 |
|---|---|---|---|
| **存在** | 文件/产物可读 | path/commit/SHA/smoke | 四类原型均存在 |
| **接入** | 唯一入口调用并进入同一 WorldState，无旁路 | RunManifest/refs/版本/E2E | 尚未闭合，742 帧产物互相矛盾 |
| **Gate 通过** | 预注册正例、负例、小金标都满足 | GateReport/gold/指标/失败包/SHA | 完整 Gate 尚无通过证据 |

“Gate1 已达”仍是用户有效裁定：它确认 `world_model/`、FrameState 流和 742 帧结构产物已经建立。本文只收紧其边界：Gate1 不自动证明米制全场坐标有效、球地面位置有效、持球一致、官方数据接入、局部 Agent 无泄漏或概率已校准。

### 0.2 本周期范围裁剪：一个黄金回合，完整 Gate 不降级

[ADR-0001](adr/0001-冠军周期主轴-纵向切一个黄金回合.md)已把 10/5–10/9 主轴改为一个约 20 秒的挡拆黄金回合：人工小金标 → 唯一 WorldState builder → PlayerAgent → 规则反事实 → Renderer/Narrator。全场自动泛化、court_v2 追加训练和完整官方数据接入不是本周期承诺；不能因此把本回合结果写成全场 Gate PASS。

本文的 G0–G7、canonical 坐标、unknown、TTL、typed join 和局部性规则仍是强合同。当前交付只在所选 `run_id/seg_id/time interval` 内取得足够证据，并逐 Gate 标 `PASS/FAIL/NOT_RUN/DEGRADED`；范围外保持 unknown/degraded。正式 packet 未到时 G5 必须为 `NOT_RUN`。

## 1. 当前证据矩阵：已有、已接入、已验收必须分列

### 1.1 742 帧运行的 fresh scan

只读扫描 `artifacts/runs/20261002-164143-0362da728ad6/`：742 帧、7 个 `seg_id`、6 cuts、507 queue drops；平均约 6 人/帧，state age p50 469ms/p95 860ms/max 1422ms；47 个裸 `track_id` 跨段重复。它不能证明“十人全见”，也要求 TTL/速度/memory 使用源时间与 stale。

| 产物 | SHA-256 / 行数 | CURRENT 统计 | 能证明 | 不能证明 |
|---|---|---|---|---|
| `worldstate.jsonl` | `E5B757…` / 742 | 4,468 player rows；`court_xy` 0；ball xy 0；ball possessor 0；官方指标 742/742 为 none；ball source 全为 `cv_track` | v1 FrameState 可落盘 | court、ball、official 已接入 |
| `worldstate_graph.jsonl` | `0C1BA0…` / 742 | court、ball、official 仍为空；Graph 可生成 | 离线 Graph 原型可运行 | Graph 使用可信场地米制或局部可见状态 |
| `worldstate_ball.jsonl` | `68D45A698BB9E50E045FFE8F7F029193EAD26CFBF5B8BA7C8D627DDBEF4BD96C` / 742 | ball 图像 xy 非空 593/742；court xy 仍为 0；possessor 非空 742/742；player possession true 493、false 3,975；官方指标仍全空；source 全为 `orange_blob` | 后加球/持球原型写出了图像观测 | 真实球、地面坐标、持球状态或官方接入通过 Gate |

旧“742 帧 ball=0”现为 **HISTORICAL**；fresh 是 **court ground=0，ball image=593，ball ground=0，official=0**。149 帧球点空但 possessor 非空，248 帧 possessor 不在玩家列表；旧 holder 被写成当前事实时，全员还可能为 false，形成帧内矛盾。

### 1.2 源码事实与接口缺口

| 模块 | CURRENT 代码证据 | 缺口 / 直接风险 |
|---|---|---|
| v1 schema/builder | [`schema.py:26-32,70-81`](../world_model/schema.py#L26-L32) 将 ball/player 坐标称 ft、possession 默认 false；[`state_builder.py:58-88`](../world_model/state_builder.py#L58-L88) 用 0.12s、裸 track、`int(t*100)`、±2s events | image px 与 ft 同名；缺 run/seg/source frame；unknown→false；未来事件可进 T0 |
| ball/possession | [`ball_possession.py:87-119`](../world_model/ball_possession.py#L87-L119) 以 HSV blob/手腕邻近投票，无票沿用 holder；[`43-53`](../world_model/ball_possession.py#L43-L53) 会 unlink 临时 JPEG | 候选≠真实球/控制；无 TTL/cut/unknown/同票 ambiguous；运行前改内存或保留临时件。这里的 unlink 不能解释其他原视频丢失 |
| PlayerAgent | [`player_agent.py:32-71`](../world_model/player_agent.py#L32-L71) 单帧、全局 pressure、unknown possession→false；[`74-106`](../world_model/player_agent.py#L74-L106) non-holder `hold` 与 holder 输出 shape 不同 | 缺 2s/mask 重算；全局/未来泄漏；无球动作错误；rule score 冒充概率 |
| Graph + freshness | [`graph_builder.py:7-112`](../world_model/graph_builder.py#L7-L10) 用像素/全帧；[`pipeline.py:120-145`](../cv/rtchain/pipeline.py#L120-L145) cut reset；[`state_store.py:20-58`](../cv/rtchain/core/state_store.py#L20-L58) 有 stale | graph 非米制/官方/local；seg/stale 未贯穿 holder、identity、Agent memory |
| official rehearsal | [`cv/metrics/official_adapter.py:1-20`](../cv/metrics/official_adapter.py#L1-L20)、[`128-174`](../cv/metrics/official_adapter.py#L128-L174) 使用公开 `api.nba.cn` fallback 和 make/miss 滑窗模糊对齐 | 正式 packet 字段仍未知；数组下标不是 official event ID；模糊匹配不得升级为官方事实 |

### 1.3 court_v2 的真实状态

`kpt_spec.py` 定义 27 个语义点、NBA/FIBA world table 和 W48 显式映射（[`2-68`](../tools/court_v2/kpt_spec.py#L2-L68)）。`court_v2.pt` 存在（SHA `BAFB4320…`）；`task10_v2.csv` 有 43,144 行（SHA `A84F16…`），但本轮未见 `task10_quads_v2.json`。预测存在不等于 H 求出或 WorldState 已消费。

[Handoff](../Handoff+对话记录.md#L969-L982)报告 GOLD-15 p50 **52.6px**/p90 **148.8px**，未达 [30/80px 目标](../tools/court_v2/README.md#L9-L17)；本轮未重跑。landmark pixel、H reprojection 与 held-out ground-m 是三类指标，不能互代；0.60m 仍待取证。

## 2. 集成根因与强约束

六个根因已经可定位：空间同名不同义（px/ft/m）；裸 t/track 缺运行与切镜命名空间；blob/轨迹/投影/holder 把观测和推断压成事实；unknown 被 false 或旧 holder 吞掉；局部 Agent 复用全局派生量和未来事件；正式 packet 未知而 rehearsal 又采用模糊匹配。

### 2.2 所有坐标输出的前置条件

输出 canonical metres 的共同前置条件是：source space、landmark schema/template、`H_image_to_court`、端线/原点/轴均明确；StateRef 落在 calibration 的同 `seg_id` 有效区间；没有 cut/zoom invalidation；quality 过门。任一不足即 `court_xy_m=null`，保留 image observation 和 missing reason；禁止猜 flip、默认半场或用比例缩放补值。

## 3. 唯一关联键：时间、片段、运行、轨迹和球员身份

目标链路必须把以下字段视为权威键，而不是展示字段：

| 层 | 权威键 / 字段 | 规则 |
|---|---|---|
| 媒体/运行 | `source_media_id,source_sha256,run_id,producer/config/schema version` | 同名≠同媒体；重跑建新 run，不覆盖证据 |
| 时间/片段 | `source_frame_index,source_pts?,source_t_s,fps_basis,seg_id,cut_id` | 解码器 frame；禁 `int(t*100)`；H/TTL/memory 不跨段 |
| 轨迹/身份 | `(run_id,seg_id,track_id)` + `player_id/team_id|null,interval,confidence,provenance` | track≠player；未知保持 null；颜色不等于队名；非球员分离 |
| 事件 | 内部 `event_id+seg/frame interval`；`official_event_id|null` | 两种 ID 不覆盖，join status 单列 |
| 回合/控制 | `possession_id|null,holder_state_id` | 边界未知不伪造连续 possession |

生产适配器的第一项负例是：两个 segment 都出现 `track_id=7`、两个 run 都出现 `t=100.0`，仍必须生成不同 EntityRef 和 StateRef。第二项负例是 replay/定格使 presentation time 前进而 source time 停住或倒退；Renderer/Narrator 需要 `occurrence_id`，不得只用 source t 做一一映射。

## 4. 目标数据流与接入顺序

```mermaid
flowchart LR
    V[media + StateRef] --> C[court / player / ball observations]
    C --> X[geometry + identity + ball-state adapters]
    X --> W[state_builder.py<br/>唯一 writer；v1 + flagged v2 shadow]
    O[official packet] --> M[manifest + typed join]
    M --> W
    W --> A[local 2s mask/recompute → PlayerAgent]
    W --> R[Counterfactual / Renderer / Narrator]
    A --> R
```

接口依赖顺序仍是：**geometry/timing/identity → ball state → `state_builder.py` 的 WorldState/compat → local observation/PlayerAgent 与 official adapter → Counterfactual/Renderer/Narrator**；下游不得从 `tracks.jsonl`、标定 CSV 或公开 API 再造状态。

当前周期按纵向切片交付：先冻结一个黄金回合和纯人工小金标，只把该 `seg/time interval` 所需的 G0–G4 做穿，再接规则反事实与 G6 画面；G5 在 packet 缺席时走 degraded，G7 记录范围与 remaining gap。依赖没有被颠倒，工作量被裁到一条可展示、可回溯的链；全场自动 Gate 留在合同 backlog。

## 5. 球场接入：27 个语义点、legacy 48、template 与投影质量

### 5.1 观测合同

检测器输出不可变 `CourtLandmarkObservation(state_ref,schema_id="court27_v1",source_template,points[{semantic_name,image_xy,visibility,confidence,source_ref}],model_ref,preprocessing_ref)`。语义名才是跨模块键，数组下标仅用于张量；持久化必须带 schema ID，防止排序变化让 H 静默错误。

### 5.2 27 与 legacy 48 的适配

- `legacy_w48` 只能通过 [`tools/court_v2/kpt_spec.py:17-45`](../tools/court_v2/kpt_spec.py#L17-L45) 已登记的 `old_w48_idx` 转成 27 个语义点；没有映射的点保留为 unknown，不顺序猜测。
- 任何输入若只写“48 points”却没有 schema/version，直接 quarantine；pose17 与 court48 也不能凭长度自动判断。
- 适配报告必须列出 `mapped_names`、`unmapped_source_indices`、`duplicate_names`、`source_schema_hash`。重复语义点或少于求解所需的非共线覆盖时，不求 H。

### 5.3 FIBA → NBA 的正确边界

FIBA 数据可作训练 provenance，但不能整体缩放成 NBA 投影。用同名 landmark 连接语义，推理时以 image points + **NBA target table** 重求 H，并在 NBA broadcast held-out gold 验收；弧线/关键区差异不能由 uniform scale 吞掉。适配器必须接收 source schema/template 与 target table hash，template unknown/混用或 hash 缺失即 quarantine。

### 5.4 H、原点、方向与质量

禁止字段名只叫 `H`：至少区分 `H_image_to_court/H_court_to_image`，并带 `origin/axis_direction/court_end/template/space/unit`、inliers/coverage/condition/reprojection、valid interval 和 source refs。四个非共线点只是数学底线；Gate 还验点分布、外点、数值条件、cut/zoom、端线和 held-out ground points。投影要求 finite、`abs(w)>epsilon` 且落入 valid domain；H 与 `-H` 等价，未声明 gauge 不能要求 `w>0`。同段有效区间内才可复用，cut 失效，pan/zoom 触发重估或 stale。

## 6. 球与持球：图像、地面、空中和控制权分层

### 6.1 球位置至少是三个不同字段

| 字段 | 来源/含义 | 限制 |
|---|---|---|
| `ball.image_xy` | detector/blob/manual + temporal filter 的图像球心 | 未校准也可有；带 visibility/source/confidence |
| `ball.ground_xy_m` | verified floor contact + valid H | 手中、离地运球、airborne 均为 null；才可作真实地面距离 |
| `ball.projected_xy_m` | valid H 的平面投影近似 | 带 method/reason；不作 ground truth 或精确距离/速度 |

单应性只适用于同一平面。手中、离地运球、投篮和空中传球均须 `ground_xy_m=null`；可保留 image/projection 近似与 z 状态，无高度证据则 `z_state=unknown,z_est_m=null`。持球者脚点只能进入带 provenance 的 future `control_proxy_xy_m`，不能冒充球 ground。

### 6.2 detector/blob 只是候选，不是球事实

`orange_blob` 只是 `BallCandidateObservation`；经时序、大小/速度、遮挡和干扰过滤并保留 candidates。ball visibility 只用 `visible/occluded/outside_view/not_detected`，持球缺失 reason 用 canonical 值；新状态必须升版。保留人体 pose/tracker，旁接独立球候选源；person-only pose 与手腕邻近都不能充当球事实。候选以同一 refs/seq 关联，复用解码缓存，经 filter→track→control state machine 后才写 WorldState。

### 6.3 四态 possession 与 ball-control 状态机

概念上每名球员有四态；落入现有提案时使用 `PlayerState.possession: BoolMeasurement`，不新增第三套枚举：

1. `observed_true` → `value=true, missing_reason=null`，必须有当前新鲜证据；
2. `observed_false` → `value=false, missing_reason=null`，必须有明确反证；
3. 概念态 `not_visible` → `value=null`，按证据写 canonical `outside_view|occluded`；
4. `unknown` → `value=null`，reason 为 `not_observed|not_detected|ambiguous|stale|unknown`。

canonical ball 字段见 §7。`control_mode/belief/age/candidates` 尚不在 `AE323…`，需 future schema diff，不能塞入拒绝额外字段的当前对象。

状态机按 `(run_id,seg_id)` 隔离，TTL 用 source time。遮挡期 `control_belief=inferred` 与当前 unknown 观测分列 confidence/evidence/age/candidates；超时清空。cut、replay、time 回退、长 gap、identity/source 失效立即 reset；TTL 由 gold 预注册。同票稳定返回 ambiguous/null，不让迭代顺序选 holder。

### 6.4 与生产 v1 bool 的兼容

v1 `PlayerState.possession` 是严格 bool，不能无损序列化 null。compat 只能写有当前证据的 true/false；null 时升级 schema，或用 sidecar 阻断旧消费者，不能默认 false。若 `ball.possessor=P` 表示当前观测，则 P 的 measurement 为 true；只有 TTL belief 时不得伪装当前 possessor。没有 holder 时不能保留旧 possessor 同时把全员写 false。

## 7. WorldState v1 → 拟议 2.0 的迁移边界

生产 v1 是半场英尺（[`court_model.py`](../cv/spatial/court_model.py#L2-L10)、[`alignment.py`](../cv/spatial/alignment.py#L37-L48)）。拟议 `court_m_fullcourt` 规定 x 沿宽 `0..15.24m`、y 沿长 `0..28.6512m`，原点是 template `court_end_a` 基线与指定 sideline 的交点，不随镜头翻转；`end_a↔home/away` 另行映射（[方案定义](champion_gap_analysis/2026-10-05/00-冠军路线缺口与完整技术实施方案.md#L97)）。schema SHA `AE323B…` 仍是 **PROPOSED、未集成生产**，自检不等于 production-valid。

### 7.1 schema crosswalk 与 future extensions

| 对象 | `AE323…` canonical | 文中旧称/新增需要 | 实施规则 |
|---|---|---|---|
| StateRef | `run_id,world_state_schema_version,seg_id,source_frame_index,source_t_s` | `segment_id` 是非 canonical 别名；PTS/cut 为扩展 | 生产字段用 `seg_id`；新增先升版 |
| EntityRef | `run_id,seg_id,track_id,player_id?` | identity interval/candidates 为扩展 | 裸 track 禁止跨段 |
| Calibration | `matrix_3x3,source/target_space,origin,unit,court_end,axis_direction,...` | 明确方向名、valid interval/quality 需扩展或 provenance | 不可把任意 `H` 当同一方向 |
| Ball | `image_xy,ground_xy_m,projected_xy_m,z_state,z_est_m,possessor,visibility,provenance` | control belief/age/candidates/proxy XY 为 future diff | 手中/空中不写真实 ground；推断不伪观测 |
| Player possession | `BoolMeasurement(value,confidence,provenance,missing_reason)` | 四态由 bool/null+reason 表达 | v1 strict bool 对 null 必须阻断/sidecar/升级 |
| PlayerObservation | `DerivedEnvelope` + `as_of,max_source,observation_mask,local_context...` | 2s window 是 semantic Gate | mask 后重算，`no_global_graph=true` |
| PolicyResult | `DerivedEnvelope` + `policy_objective,action_distribution,fallback,actual_action...` | availability/abstain/role/action-space 为 future diff | vNext 才能加字段；线上 T0 的 `actual_action=null`，事后 action 只在 eval/teacher 对照并带 as-of/source ref |
| Metric | `granularity/scope/event_id/official_event_id/player_ref/join_status...`；status=`matched/unmatched/ambiguous/not_applicable` | exact_unique/matched_exact 不存在 | 不造第三套枚举；精确方法写 method/provenance |

迁移顺序：冻结 v1 → 唯一 `state_builder.py` 接 manual/perception observations 并产生 flagged/versioned v2 shadow **输出** → 仅在 template/end/axis/H valid 时显式 ft-half→m-fullcourt，否则 null → 验 refs/identity/null/round-trip/consumers 后切 flag。“shadow” 是并行产物，不是第二 writer；禁止 `builder_v2.py` 或标定工具直吐 FrameState。

[ADR-0006](adr/0006-state_builder是FrameState唯一writer.md)规定 gold/live calibration 都是 observation source。demo、Renderer、Narrator、Graph、PlayerAgent、Counterfactual 只消费 builder；直吃 tracks/gold/CSV 都是旁路。manual 字段带来源，缺值仍为 null。

## 8. PlayerAgent：2 秒局部窗口、重算派生量和稳定输出

### 8.1 permitted observation

`T0` 只读同 run/seg 的 `[T0-2s,T0]`；不足报 coverage，不用未来补齐。要求 `max_source.source_t_s<=as_of.source_t_s` 且同 run/seg。只允许 self、可见实体/球、过去 memory、allowlisted priors；禁止未来、full graph、隐藏派生量和事后 identity。执行 **mask raw → past memory → recompute local**，验证 `actor_masked/recomputed_from_mask/no_global_graph`。

### 8.2 possession 不可用时的行为

当前新鲜 true 进入持球 action space；明确 false 进入无球 action space（cut/screen/relocate 等按实现声明），不能用 `hold` 代表无球决策。null/unknown 必须 abstain，不得默认 false 或进入持球建议。cone 缺失时视野/heading 特征 fail closed 为 unknown；team 未知的实体不能自动归为 opponent。

### 8.3 PolicyResult 的 shape 与语义

SHA `AE323…` 的 canonical shape 是 `DerivedEnvelope + subject_ref + policy_objective + action_distribution[{action,relative_score,calibrated_probability,probability_status}] + fallback + actual_action + provenance`。

三种 role state 保持同 envelope。availability/abstain/role/action-space/observation ref 是 future version diff；扩展前 unknown 由调用层阻断。在线 `actual_action=null`，事后动作只进带独立 refs 的 eval/teacher。rule 只写 `relative_score`；有 held-out gold 与 Brier/ECE/reliability 后才可写 calibrated probability。

`xFG` 只表示给定投篮上下文的命中概率；它不是动作选择概率，也不是整次决策价值。动作 score、behavior probability、xFG、DecisionValue 使用不同字段、单位和 evidence。

本周期 Counterfactual v0 由规则在 G3 坐标上算 `relative_score/rank/strength`，Teacher 只写 evidence-backed narrative。现有 `xfg_est` 仅可标 `not_for_display`，不得进在线输入、PolicyResult 或屏幕；未校准时 `calibrated_probability=null`，不展示百分比（[ADR-0004](adr/0004-反事实v0-规则算数Teacher说话不显百分比.md)）。

### 8.4 必需的 metamorphic 负例

隐藏实体或 `T0+ε` 结果改变时，T0 输出等价；可见对手改变时 local feature 应变化，防止“全 unknown”取巧。global pressure、`recomputed_from_mask=false`、StateRef 不同 run/seg 或 `max_source.source_t_s>as_of.source_t_s`、stale memory 均拒绝。三种 role state 保持同 envelope。

## 9. 官方指标：先发现 packet，再 typed exact join

### 9.1 当前边界

正式 packet 未到，字段、ID、时钟、单位、粒度、null 和更新频率均未知。公开 xFG/Gravity 不能替代主办方合同；现有公开 API 仅是 rehearsal auxiliary source（[核验 §2.6](champion_gap_analysis/2026-10-05/04-权威资料核验与方案勘误.md#L82-L94)）。

缺 packet 时 G5=`NOT_RUN`、`official_stats=[]`、官方层关闭；core 可 DEGRADED，不能称 Official Gate 通过。absent/schema_unknown 放 Run/Gate status 或升 schema，不能塞入严格 Metric。

当前 demo 入口不调用 builder、ball、PlayerAgent 或 official adapter，commentator bus 与 AWS `official.json` 亦分离；独立 CLI 仍只证明“存在”。

### 9.2 mapping manifest

先只读保存 packet/SHA，再建版本化 manifest：字段映射、dtype/null、单位换算、真实 grain/scope、clock/period/timezone、key role、revision、parser/owner/review/sample。每个 metric 按其 grain 选键；聚合值不强拼帧。未完成 manifest 只做 discovery。

### 9.3 typed exact join 与 quarantine

优先用 packet 定义的 `official_event_id`；否则只用文档定义、grain 相容且通过唯一性检查的 typed composite key。内外 event ID 数字相同不等于同一事件。

建立版本化 `TimeAnchor(source frame/t ↔ period/game_clock)`，记录来源、不确定度和区间；区分 `measurement_t` 与到达/修订 `observed_at`，后者不回流更早 T0。freeze/repeat/reverse 依 TimelineSegment+`occurrence_id`，不要求 source 全局可逆。anchor、grain、type、unit、identity、边界均相容才 join。

0 个候选写 canonical `join_status=unmatched`；多个候选写 `ambiguous` 并保留 candidates；类型/单位/粒度非法的记录进入 quarantine sidecar。重复 official ID 先按 packet 的 revision/supersession 规则解析，仍冲突才 ambiguous/quarantine。公开 rehearsal 的时间邻近、make/miss 或字符串 fuzzy 只能写在 method/provenance，不能升级为 `matched`。

`AE323…` 的 `join_status` 只有 `matched/unmatched/ambiguous/not_applicable`，不得另造 `matched_exact/exact_unique`。Renderer/Narrator 只消费经上述精确流程得到的 `matched` 且 evidence 可回溯的记录；其他状态隐藏或降级。官方 Gravity/Leverage/xFG 与自研 proxy 使用不同 metric_name/source，边界见[权威核验 §2.4–2.6](champion_gap_analysis/2026-10-05/04-权威资料核验与方案勘误.md#L54-L94)。

## 10. Owner / 路径 / 交付矩阵

这里的 Owner 是模块职责，不绑定个人名字。每个任务开工时由实际 Agent 在 ACK 中认领；同一共享 schema 同时只能有一个 merge owner，其他模块通过提案和 review 协作，避免并行改同一文件。

| 顺序 / Owner | 目标路径（未存在者为 future） | 必交接口 / 证据 | Gate |
|---|---|---|---|
| 1 source/timing | `world_model/adapters/frame_ref.py` | media hash、run/seg/frame/PTS/time、cut/stale | G0 |
| 2 geometry | `world_model/adapters/court.py`、`world_model/quality.py` | 27/W48 map、template、H axes/interval/quality | G0→G1 |
| 3 identity | `world_model/adapters/identity.py` | EntityRef、identity interval、unknown/quarantine | G0→G1 |
| 4 ball-state | `world_model/ball_state.py` | image/ground/projected、possession measurement、belief TTL/reset | G1→G2 |
| 5 schema/builder（唯一 writer） | `world_model/state_builder.py`；v2 schema 路径经 review 决定 | manual/perception inputs、feature-flag v2 shadow output、compat/validator | G0–G3 |
| 6 PlayerAgent | `agents/player/observation.py`、`policy.py` | trailing 2s、mask/recompute、stable result/abstain | G3→G4 |
| 7 official | `configs/official_mapping/`、`official_adapter_v2.py` | manifest、typed join、quarantine/degraded | G0→G5 |
| 8 consumers | renderer/narrator/counterfactual 既有路径 | versioned refs、无旁路、occurrence | G3–G6 |
| 9 integration | `artifacts/gates/<run_id>/` | evidence/tiny-gold/negative/remaining gaps | G7 |

不存在的路径不能伪装成现有命令。共享接口由唯一 merge owner 提交 schema diff、迁移、正/负例和消费者清单，经上下游 review 后更新版本/doc SHA；这是代码审查流程，不是用户许可流程。

## 11. 小金标边界与分级 Gate

### 11.1 小金标与现场标定不是同一资产

| 资产 / 用途 | 允许来源 | 使用边界 |
|---|---|---|
| 周期内小金标（约 1 回合、9 个关键时点） | 现有 CVAT/云标注器中从空白开始的纯人工直标；不显示 court_v2、GLM、Teacher 或其他模型预填 | 冻结行、StateRef、labeler、媒体/manifest SHA；作为冠军画面的可信 manual observation 时，不得同时用同一 target 字段给该 producer 判准确率 |
| Gate benchmark identity | 独立 manifest/run role 引用冻结 gold SHA；producer under test 看不到被评字段 | 模型预测落 prediction side，再与 gold 比较；若 demo run 已注入 gold，则该字段只验 builder 映射/来源，不得宣称模型 accuracy PASS |
| 10/10 现场标定 | 几何可由 `court_v2.pt` 预填、持球/号码可由 GLM-5.3-flash 预填，均须人工确认并保留 unknown | 与 tiny gold 使用不同 asset ID/path/manifest；预填未经人审不得进 builder；单段 H 不外推全场 |

这落实了 [ADR-0002](adr/0002-黄金回合事实来源-人工一次性标定.md)与 [ADR-0005](adr/0005-预标注只服务现场标定-小金标保持纯人工.md)：同一批人工事实可以支撑演示和评测，但两个角色、run、输入可见性与报告必须分开，避免“把答案作为输入再验自己”。

### 11.2 GateReport 与判定

`GateReport` 写 run/commit/config、媒体 path/hash、frame/PTS/time/seg/cut、schema/model/table/gold hashes、producer/version、gold role/input visibility、环境/时间。硬不变量：possession 矛盾、cut 后 holder、future/hidden 泄漏、混单位/伪 official 均为 0。其他阈值测试前冻结；未冻结=`NOT_READY`，事后调阈值不追认 PASS。另报 coverage/abstention，禁止全 unknown 取巧。

失败样本、临时件和日志保留/隔离；运行前扫描 `unlink/remove/rmtree/cleanup`。当前 `ball_possession.py` 有 unlink，改造前不得作为 Gate 命令。

| Gate | Positive / tiny gold | 必须捕获的 negative | PASS 证据 |
|---|---|---|---|
| **G0 来源/合同** | 连续/掉帧/cut/replay；可回 media hash、run/seg/frame/PTS/time，unknown 有 reason | 伪 frame、裸 track 跨段、混 schema/unit、unknown→false | validator 正负例 + evidence index |
| **G1 Geometry/identity** | 27 mapping、W48 adapter、NBA table/hash、H axes/end/interval、nullable identity；含 pan/zoom/遮挡 | uniform scale、混 template、共线点、跨 cut H、未知轴出 m、`H→-H` 改变 | rejection + held-out；landmark/reprojection/ground-m 分报；52.6/148.8px 为未重跑且未过线 |
| **G2 Ball/possession** | 持球/运球/传投、干扰、遮挡、loose、cut/id switch；人工 visibility/control/unknown | blob=球、空中写 ground、跨 cut holder、同票任取、unknown→false、帧内矛盾 | ball P/R/定位误差、control precision+coverage、TTL transition error，分 visible/occluded/cut；阈值预注册 |
| **G3 strong WS** | G0–G2 串联；stale/裁判/identity unknown；shadow refs/null/provenance 完整 | ft 静默变 m、px 写 ft、无 H 出 m、未来 event、旁路 | invariants、round-trip、consumer shadow diff；不改写既有 Gate1 裁定 |
| **G4 local Agent** | holder/off-ball/unknown、出画与未来反转；2s 同段、mask/recompute、stable envelope | hidden/future 影响 T0、global pressure、跨段 memory、unknown 进 policy、score=prob | metamorphic report；无 held-out Brier/ECE/reliability 时 probability=null |
| **G5 Official** | packet record/null/revision/clock/grain；值可回原行 | fuzzy→matched、混单位、聚合拼帧、重复任取、proxy 冒官方 | mapping/anchor/join/quarantine；packet 缺席=`NOT_RUN`，core 可 DEGRADED |
| **G6 Consumers** | freeze/repeat/reverse/replay 各有 occurrence；official 有/无两路；claim 有 refs | 绕过 WS、显示 unknown holder、airborne projection 当真值、ambiguous 发声 | overlay/narration ledger + degraded report |
| **G7 10/10** | 新短片只换 source/packet config，跑 manifest→WS→Agent→overlay/narration | 手改 JSON、复用旧 H/holder、硬编码、缺 packet 显官方、unlink/delete | RunBundle、失败包、逐 Gate 状态与 remaining gaps |

## 12. 可实施任务卡（纵向切片优先，合同依赖不变）

每张卡先写 positive/negative/tiny-gold，再实现；未来路径尚不存在时不得伪造“当前可运行”命令。下表本周期只对**冻结的一个黄金回合**交付，范围外条目进入 backlog/degraded，不用模块完成度百分比伪装全场能力。

| ID / Owner / 依赖 | 交付与 Done |
|---|---|
| `WS-VS-00` selection+gold / 无 | 按规格冻结同一 seg 的约 20s PnR；纯人工约 9 时点；输入/benchmark 两种 manifest role 与 SHA 分开 |
| `WS-INT-01` source/timing / 00 | 本回合 refs、media/frame/PTS/time/seg/cut/schema hashes 可回源；裸 t/track 负例被拒绝 |
| `WS-INT-02/03` geometry+identity / 01 | 本段人工语义点求 H；27/W48/NBA axes 合同不降级；三类误差分报；nullable identity 不串段 |
| `WS-INT-04` ball-state / 01–03 | 本回合 candidate→track→control belief；四态/TTL/reset；处理 unlink；G2 无矛盾且 source 可追溯 |
| `WS-INT-05` sole builder / 01–04 | `state_builder.py` 读 manual/perception observation，feature-flag v2 shadow output；线上事件止于 T0；G3 round-trip/no-bypass，不称 `AE323…` production-valid |
| `WS-INT-06` PlayerAgent / 05 | trailing 2s、mask/recompute、stable envelope、score-only、metamorphic；未校准 probability=null |
| `WS-VS-CF` Counterfactual v0 / 06 | 规则输出 rank/strength，Teacher 仅 narrative；Teacher 数值与所有 percentage 不进 PolicyResult/画面 |
| `WS-INT-07` official / 01、05 | 当前 packet 缺席即 G5 `NOT_RUN` + DEGRADED；到场后才做 manifest→time anchor→typed join/quarantine |
| `WS-INT-08` consumers+integration / 05–07 | 禁旁路，贯穿 refs/space/occurrence/degrade；黄金回合 RunBundle、G6/G7、失败包；不宣称全场自动 Gate |

## 13. 比赛日换料 Runbook

1. 只读记录正式视频/packet 的路径、大小、SHA、接收时间，不覆盖预演素材；完成 schema discovery/mapping manifest。
2. 创建与周期内 tiny gold 不同的 live-calibration asset/run；几何允许 court_v2 预填，持球/号码允许 GLM-5.3-flash 预填，但每项须人工确认或 unknown 后才进入 builder observation。
3. 由唯一 `state_builder.py` 生成 versioned FrameState 与 v2 shadow output；依序过 geometry/identity、ball/control、no-bypass。单段 H 只在其 valid interval 内有效。
4. official 只做 typed join；歧义则图层 DEGRADED。先跑 future/global-leak 负例，再启 renderer/narrator；claim 回链。
5. 保存 manifests/reports/logs/failures/temp/isolation/hashes，不 cleanup/unlink；G0–G7 分别标 `PASS/FAIL/NOT_RUN/DEGRADED`、owner 和 remaining gap，不给无依据总体百分比。

## 14. 所有相关 Agent 的读取 ACK

### 14.1 适用范围

读取门覆盖 court、ball/track、possession、WorldState/identity/timing、PlayerAgent、official、Graph/Counterfactual、Renderer/Narrator。交接或首次修改前，在自己的 `conversations/<own-conv>/Input&Output.md` ACK，不写其他会话日志。

ACK 未收到不等于已经读取；只可报告“必读规则已发布、哪些 Agent 已提交 ACK”。本轮没有识别到可验证承担这些模块的外部 active chat，因此不能宣称“所有历史/外部 Agent 已读”。后续由任务协调者在真实认领时收集。

### 14.2 ACK 模板

```markdown
## WORLDSTATE_INTEGRATION_GAPS_AND_GATES 阅读 ACK

- agent / conversation：<name + own log path>
- 阅读时 commit：<git HEAD>
- 文档 SHA-256：<docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md hash>
- 认领模块与路径：<court / ball / possession / WorldState / PlayerAgent / official / consumer>
- 我将修改的接口：<schema + producer + consumer>
- 将提供的 Gate 证据：<G0...G7；positive / negative / tiny gold>
- 已确认的禁止项：不把存在当接入；unknown 不伪 false；不越过 WorldState；不把 score 当 probability/xFG；不模糊强配官方事件；不删除/cleanup/unlink
- 当前 remaining gap：<具体缺口；没有则写待复核，不写笼统“无”>
```

文档后续发生实质修改时，Owner 更新 hash；已经 ACK 旧 hash 的 Agent 需要读 diff 并在自己的日志追加新 hash。导航链接本身不算 ACK。

## 15. 证据索引与边界

入口：[路线图](CHAMPION_ROADMAP.md)；[纵向规格](specs/2026-10-05-黄金回合纵向切片.md)；[ADR](adr/)；[历史包](champion_gap_analysis/2026-10-05/README.md)；[v2 schema](champion_gap_analysis/2026-10-05/contracts/nba_world_contracts.schema.json)（`AE323B…`，PROPOSED）；[官方边界](champion_gap_analysis/2026-10-05/04-权威资料核验与方案勘误.md#L54-L94)；[court27](../tools/court_v2/kpt_spec.py)；[v1 schema](../world_model/schema.py)、[唯一 builder](../world_model/state_builder.py)、[ball](../world_model/ball_possession.py)、[PlayerAgent](../world_model/player_agent.py)。历史包不改/重打 ZIP。

本文不把 future paths 当现有测试。实现后，Owner 才把真实命令、输入 hash、输出路径和结果写进 GateReport。
