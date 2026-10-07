# CONTEXT — 术语表

> 纯术语表。实现细节看 `docs/CHAMPION_ROADMAP.md`，接口合同看 `docs/WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md`。
> 规则：术语一旦敲定当场写入；改术语必须同步改所有引用处。

## AWS 架构黄金入口（2026-10-08）

所有 AWS 相关 Agent、对话和 collaboration 任务先读以下三份 canonical 文件：

1. `docs/AWS_FULL_MIGRATION_PLAN.md`：AWS-first 目标架构与迁移顺序；
2. `docs/AWS_SERVICE_PROOF.md`：声明/接入/runtime proof 证据矩阵；
3. `aws/optional_services/service_adapter.py`：RunManifest 统一适配边界。

服务数量不是完成度。必须把 `run_id`、资源或 job 标识、输出 SHA 和 CloudWatch
证据写回同一 RunBundle；自研模型继续容器化运行在 AWS 基础设施上，不能冒充
AWS 原生模型。详情和优先级以 `AGENTS.md` 顶部黄金文件规则为准。

## 交付节奏

| 术语 | 定义 | 出处 |
|---|---|---|
| **纵向切片** | 本周期（10/5–10/9）的交付主轴：把**一个黄金回合**从感知一路做穿到渲染+解说，而不是把每个模块都铺到"能用但不敢信"的程度。判定标准是这一回合的 20 步冠军画面，不是模块完成度百分比。 | ADR-0001 |
| **横向地基** | 与纵向切片相对的路径：先把 court/ball/possession/identity 四件套做全场自动化并过 G1–G3，再动上层。本周期**不采用**。 | ADR-0001 |

## 黄金回合与证据

| 术语 | 定义 | 出处 |
|---|---|---|
| **黄金回合（Golden Possession）** | 被选来做纵向切片的一次完整进攻回合，约 20 秒（T-2s 前置站位 → 出手/得分定格）。本周期只有这一个回合承诺"可信"，其余全场按降级处理。选型未定，候选必须是挡拆（PnR）回合。 | ADR-0001 |
| **小金标（tiny-gold）** | 黄金回合上人工一次性标定出的基准数据：球场语义点、关键时点（T-2→T+2，步长 0.5s）的持球者与球员身份。它同时是两个东西：① 这一回合的可信输入 ② G1/G2 的验收基准。两者混用视为违规。 | ADR-0002 |
| **人工标定** | 由人直接给出事实值、管线不做推断的取证方式。**不是**"人工兜底自动结果"——本周期黄金回合的坐标/持球/身份走前者。 | ADR-0002 |
| **现场标定** | 10/10 抽签视频到手后的分钟级标定动作，走标定工具：几何=`court_v2.pt` 预填 + 人拖动确认；持球/号码=glm-5.3-flash 预标 + 人点确认。**允许预标，因为它不充当验收基准。** | ADR-0005 |
| **预标注** | 模型先出候选值、人只做确认的取证方式。质量顺序铁律：**人审 > 模型预标 > 检测器原始输出**（`skills/cvat-rescue`）。禁止用于小金标——考核基准必须独立于被考核对象。 | ADR-0005 |
| **基准独立性** | 同一家模型不得同时充当：小金标预标者 + 画面标注者 + Teacher 复核者 + Student 蒸馏源。违反则 Gate PASS = 模型给自己打分。 | ADR-0005 |

## 状态层级（禁止混写）

| 术语 | 可以宣称什么 | 不得宣称 |
|---|---|---|
| **存在** | 文件/模块可读、能单独跑 | 已接入、已验收 |
| **接入** | 唯一入口调用、产物进入同一 WorldState、无旁路 | Gate 通过 |
| **Gate 通过** | 预注册正例+负例+小金标全部满足 | —— |

> 现成例子：`world_model/` 处于**存在**（742 帧产物可读），不是**接入**（无生产消费者，`tools/make_demo.py` 旁路它），更不是 **Gate 通过**（`court_xy` 0/4468、官方指标 742/742=none）。

## 坐标与单位

| 术语 | 定义 | 出处 |
|---|---|---|
| **court_xy（v1，遗留）** | 半场英尺坐标，`world_model/schema.py` 当前字段。单位与像素同名不同义，是六个集成根因之一。 | 缺口合同 §1.2/§7 |
| **court_m_fullcourt** | 拟议 WorldState 2.0 的 canonical 坐标：x 沿宽 `0..15.24m`、y 沿长 `0..28.6512m`，原点由 template 基线×sideline 定，不随镜头翻转。schema SHA `AE323B…`，**PROPOSED、未进生产**。 | 缺口合同 §7 |
| **image_xy** | 画面像素坐标。任何时候都不得与上面两者共用字段名。 | 缺口合同 §2.2 |

## 球与持球

| 术语 | 定义 | 出处 |
|---|---|---|
| **ball.image_xy / ground_xy_m / projected_xy_m** | 球位置的三个不同字段：图像球心 / 经确认的地面接触点 / 单应平面投影近似。手中球与空中球 `ground_xy_m=null`（单应只变换同一平面的点）。 | 缺口合同 §6.1 |
| **orange_blob** | HSV 橙色团候选，只是 `BallCandidateObservation`，**不是**球事实。当前 742 帧产物 ball source 全是它。 | 缺口合同 §6.2 |
| **持球四态** | `observed_true` / `observed_false` / `not_visible`(→null+outside_view\|occluded) / `unknown`(→null+原因)。当前 v1 严格 bool 无法无损表达 null——"unknown 一律写 false"是已登记的违规，不是可接受行为。 | 缺口合同 §6.3–6.4 |
| **旧 holder 沿用** | 反模式：本帧无球证据时把上一次持球者写成当前 possessor。742 帧产物中 149 帧球点为空但 possessor 非空、248 帧 possessor 不在该帧球员列表内。 | 缺口合同 §1.1 |

## 语义与指标

| 术语 | 定义 | 出处 |
|---|---|---|
| **Probabilistic Attention Cone** | 由肩线/髋线/头向+速度+遮挡推出的概率化视野锥（±35/60/90 三层，角度可校准）。**对外严禁称 eye tracking**。 | 地图 纪律#6 |
| **Gravity（官方）** | NBA/AWS 官方指标，Actual−Expected 范式。packet 10/10 才到手，字段未知；到手前只能称"未接入"。 | 缺口合同 §9.1 |
| **Gravity Proxy（自研）** | 自算代理：ActualPressure − ExpectedPressure(position, ball, context)。**不得用 nearest_defender_distance 冒名**，也不得与官方值共用 metric_name。 | 地图 纪律#5 |
| **xFG** | 给定投篮上下文下的命中概率。它**不是**动作选择概率，也不是整次决策价值。 | 缺口合同 §8.3 |
| **relative_score vs calibrated_probability** | 规则策略只允许产 `relative_score`；只有 held-out 真值报告出 Brier/ECE/reliability 后才允许填 `calibrated_probability`。未校准就显示概率 = 冒充。 | 缺口合同 §8.3 |
| **DecisionValue (DV)** | `V(actual) − E[V(alternatives)]`，本系统自研指标，非官方。 | 手册 §24.1 |
| **CreationValue / HCV** | 未得分球员的隐性贡献（空间创造、引力吸引、掩护价值、传球窗口、注意力转移）。回答"没得分的人为这个进球做了什么"。 | 手册 §24.5 |
| **反事实（Counterfactual）** | 关键时刻的 Actual + Top2/Top3 alternatives 及其价值比较。**当前仓库零实现**——`counterfactual/` 目录不存在。 | 地图 #13 |

## 关联键

| 术语 | 定义 |
|---|---|
| **StateRef** | 一帧状态的权威键：`run_id, world_state_schema_version, seg_id, source_frame_index, source_t_s`。禁止 `int(t*100)` 伪帧号、禁止裸 `t`/裸 `track_id` 跨段复用。 |
| **EntityRef** | 轨迹→球员的键：`(run_id, seg_id, track_id)` + 可空 `player_id/team_id` + 区间证据。track ≠ player，颜色 ≠ 队名。 |
| **occurrence_id** | 同一段源内容被 freeze/replay/倒放时的每次"呈现"的独立编号。呈现时间前进而源时间可停/倒退，Renderer/Narrator 不得只用 source t 做一一映射。 |
