# SCENARIO_ANNOTATION_SPEC.md — 场景化战术标注规范 v2

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 上游：[ANNOTATION_GUIDE.md](./ANNOTATION_GUIDE.md)（球场标定 v1，已完成）· [DATA_CONTRACT.md](./DATA_CONTRACT.md) · [../annotation_spec.md](../annotation_spec.md)
> 术语来源：`knowledge_base/processed/seed/tactics_glossary.md`（战术术语体系，智谱 glm-4-flash 知识库提炼）+ `positions_roles.md`（现代五角色）
> 平台：CVAT（http://localhost:8080）· 标注执行人：Charles

---

## 0. 设计总纲：为什么这样分层

**痛点**：court 标定已收口（v1），但对抢断、盖帽、快攻反击、无球跑位、空间拉扯等**篮球战术场景**没有统一的标注语言——模型看到的是"17 个人框"，不是"西班牙挡拆后的底角空位"。

**设计原则（三条，贯穿全规范）**：

1. **术语一一对应知识库词条**：每个标注标签都能在 `tactics_glossary.md` 找到中英对照与一句话定义——标注员标的不只是框，是知识库认可的概念。禁止自造术语（与 DATA_CONTRACT §6.2 受限词表同一纪律）。
2. **人标判别，机器算度量**：人工只做**分类与关系判断**（这是挡拆吗？封盖角度是正面还是侧方？引力等级几档？）；**像素/英尺/角度等度量值全部由管线计算**（YOLO 姿态 + L2 单应 + F1-F5 特征），人工只确认/修正档位。这是大批量标注质量与效率的平衡点——人不量像素，人判别语义。
3. **一帧只过一遍**：场景 tag 附加在 court 标注任务上（同一帧完成球场点修正 + 场景分类），投篮细节走独立"事件卡"任务（只看出手时刻附近帧）。

**与官方指标的对位**（人工 55 分 = 标注准确度）：

| 用户点名维度 | 落地方式 | 来源 |
|---|---|---|
| 球员骨骼图 | S3 任务：COCO-17 skeleton（rtmlib 预标注+人工修正） | annotation_spec §1.2 |
| 起跳高度 / 出手高度 / 出手角度 | S2 事件卡：人工标**档位**，管线算精确值（F5 几何） | annotation_spec F5 |
| 防守封盖角度 / 干扰距离 | S2 事件卡：contest_angle / contest_dist 档位（F1/F6） | annotation_spec F1/F6 |
| 距篮板 / 距篮筐距离 | 管线从 L2 单应算英尺值，人工只确认 zone | cv/spatial/court_model.py |
| 预期命中率 xFG | S2 填官方值（api.nba.cn inside/shot），空则留空不猜（I-2） | cv/metrics/official_adapter.py |
| Gravity 引力 | S2 事件卡：对位防守人引力 1-5 档 | 官方 Gravity 口径 + F3 |

---

## 1. 三层场景体系（Scene Taxonomy）

### 层 1 · 回合阶段 phase（帧级 tag，**每帧必标且只标一个**）

| tag | 中文名 | 判据（一句话） |
|---|---|---|
| `phase_fast_break` | 快攻反击 | 抢断/盖帽/防守篮板后 3 秒内推进前场，防守未落位（含早攻 early offense） |
| `phase_halfcourt_off` | 阵地进攻 | 防守已落位的半场攻防（默认档——不确定时标这个） |
| `phase_second_chance` | 二次进攻 | 前场篮板后的补篮/重新组织回合 |
| `phase_dead_ball` | 死球 | 罚球/发球/暂停回放/争球（画面为特写或站位发球） |
| `phase_steal_turnover` | 抢断/失误转换 | 抢断、传球失误发生的瞬间及其直接后果 |

### 层 2 · 战术模式 tactic（帧级 tag，阵地进攻帧**必标 1 个 off + 1 个 def**；快攻帧可只标 phase）

进攻端（off_，术语←知识库"进攻基础"）：

| tag | 术语 | 判据 |
|---|---|---|
| `off_pnr` | 挡拆 PnR | 掩护人为持球人挡后顺下/外弹（含 Spain 三层配合，备注注明） |
| `off_dho` | 手递手 DHO | 持球人递球给借身体掩护的队友 |
| `off_offscreen` | 无球掩护 | 背/横/下/flare 掩护（在 S2 事件卡的 screen_type 细分） |
| `off_cut` | 空切 | 防守失位/赌博时向篮下空手切入 |
| `off_iso` | 单打 | 清空一侧一人解决 |
| `off_postup` | 背身低位 | 低位/中位背框接球 |
| `off_spread` | 拉开空间 | 一星四射/五外站位，强侧单打或弱侧清空 |
| `off_none` | 无明确战术 | 过渡/运球推进/待落位 |

防守端（def_，术语←知识库"防守体系"）：

| tag | 术语 | 判据 |
|---|---|---|
| `def_man` | 人盯人 | 一对一负责制（默认档） |
| `def_drop` | 沉退 | 护框者挡拆后收缩保护篮下，放中距离 |
| `def_hedge` | 延阻 | 掩护人对持球人上抢延误再回位 |
| `def_switch` | 换防 | 掩护发生即换人对位 |
| `def_trap` | 包夹 | 两人夹击持球人 |
| `def_ice` | 底线诱导 | 底线侧堵路，逼持球人走边线 |
| `def_zone` | 联防 | 区域阵型（2-3/3-2/1-3-1） |
| `def_help` | 协防轮转 | 弱侧第二人上前 + 后续补位链条 |

### 层 3 · 高光瞬间 highlight（帧级 tag，**见到才标，可多标**）

| tag | 判据 |
|---|---|
| `hl_steal` | 抢断发生（断球瞬间帧） |
| `hl_block` | 盖帽发生（封盖触球瞬间帧） |
| `hl_alleyoop` | 空接（传球到扣篮之间的帧） |
| `hl_buzzer` | 压哨/节末出手 |
| `hl_off_rebound` | 前场篮板争抢 |

**数量预算（TRAIN-B + 全场 137 帧）**：预期 phase_halfcourt_off ≈60%、fast_break ≈15%、dead_ball ≈20%、其他 ≈5%。若实测分布偏离过大 → 扩帧采样（脚本按 tag 统计自动提示）。

---

## 2. S2 投篮事件卡（Shot Event Card）——多维标注 schema

> **对象**：L4 检测的每个 shot/make 事件 ±2.5s 帧（≈90-100 帧，`S2-shot-cards` 任务）。
> **标注单元**：每个事件 = 一个 `shot` rectangle（射手）+ 0-2 个 `defender` rectangle + 属性。属性全部是**档位判别**，精确值由管线回算（见 §4 回灌）。

### 2.1 `shot` 标签（射手框）attributes

| 属性 | 类型 | 枚举 | 判据（对应维度） |
|---|---|---|---|
| `shot_type` | select | `jump`(跳投)/`layup`(上篮)/`dunk`(扣篮)/`floater`(抛投)/`hook`(勾手)/`ft`(罚球) | 出手方式 |
| `zone` | select | `paint`/`mid`/`left_corner`/`right_corner`/`left_wing`/`right_wing`/`top`/`backend` | 距篮筐的**区域档位**（精确英尺由 L2 算；zone ↔ 知识库"空间与位置语言"） |
| `release_height` | select | `low`(腰下)/`chest`/`head`/`above_head`(头上)/`peak`(最高点) | **出手高度** |
| `release_angle` | select | `flat`(平)/`normal`/`high_arc`(高弧) | **出手角度**（管线回算腕-肘-肩向量） |
| `jump_height` | select | `none`(没起跳)/`low`/`normal`/`high`(明显腾空) | **起跳高度**（管线回算髋部位移，F5） |
| `contest_dist` | select | `smothered`(<1ph)/`contested`(1-2.5ph)/`open`(>2.5ph)/`wide_open`(无人 4ph+) | **干扰距离**（F1 nearest_opp_ph 分档，管线回算） |
| `contest_angle` | select | `front`(正面)/`side`(侧方)/`behind`(身后)/`no_defender` | **封盖角度**（防守人手相对射手-篮筐连线的方位） |
| `gravity_at_shot` | select | `1`..`5` | **引力档**：1=无人在 3ph 内，3=1 人正常站位，5=被包夹（官方 Gravity 档位化） |
| `make` | select | `yes`/`no`/`unknown` | 结果（make 事件与官方 inside/shot 交叉，不一致仲裁） |
| `xfg_official` | number | 可空 | 官方逐投 xFG 值（**查到才填，查不到留空**——I-2 禁猜） |

### 2.2 `defender` 标签（防守人框）attributes

| 属性 | 类型 | 枚举 | 判据 |
|---|---|---|---|
| `role` | select | `on_ball`(对位)/`help`(协防/轮转)/`screener_def`(防掩护人)/`irrelevant` | 防守角色（F6 结构分解） |
| `block_attempt` | checkbox | — | 是否做出封盖动作（**hl_block 瞬间的直接证据**） |
| `gravity` | select | `1`..`5` | 该防守人当前被拉扯程度（拉出 = 高档） |

### 2.3 事件卡标法（每事件 4 帧：准备/蓄力/出手/跟进）

1. 浏览事件全部帧，先打整体判断（shot_type/zone/make）；
2. 出手帧：画射手框 `shot` + 填出手属性（release_height/angle/jump_height）；
3. 最近防守人框 `defender`（on_ball）+ 填 contest_dist/contest_angle/gravity；协防人若明显参与再加一个 `defender`(help)；
4. 事件级 tag（phase/tactic 若此前未在 task 2 打过，这里补）。

---

## 3. S3 球员骨骼（Pose-17）任务

- **口径**：COCO-17（`kpt_shape:[17,3]`，annotation_spec §1.2），**不上 133 点**（COCO-WholeBody 仅参考，v3.0 决策）。
- **预标注**：rtmlib（免 mmcv 路线）推理 → **球场边界过滤**（§3.1）→ CVAT skeleton 预标注 → 人工修正。
- **标注纪律**：与 court 任务同帧复用；遮挡点 v=1（推断位置），不可见 v=0（outside）——**I-2 禁猜**。
- **下游**：YOLO-pose 域内微调（域偏移实证：必须用本片 1080P 帧）+ F5 出手几何的精确回算源。

### 3.1 球场边界锁定（v1.2，官方映射表方案）

**原则：只标界内 10 名球员；观众/替补/裁判一律不进 S3。**

**v1.2 关键变更（2026-10-03，用户裁定"用现成开源方案"）**：关键点→世界坐标映射弃用自制表，改用 **basketball-court-detection-2 官方表**（来源：[Ahmed-M0hamed/Basketball-Scoring-Analysis](https://github.com/Ahmed-M0hamed/Basketball-Scoring-Analysis) `visualizations/homography.py` 的 `points_mapping`，全场 50×94ft，与我们 court_kpt.pt 同一 Roboflow 数据集训练）。此前 v1.1 自制"可信四点"实为**四点全在近端底线**的病态解（官方表证实 p27/p29/p31=(0,0)/(17,0)/(3,0)），远场外推必然崩坏。

| 步骤 | 规则 |
|---|---|
| ① 单应（两级） | **机位聚类**（近端底线四特征点像素构型距离<0.05 聚簇，转播主机位长静态）→ **簇内池化 RANSAC**（全部帧对应点合并，模板空间 20px/ft × 10px=0.5ft 阈值，内点≥8，深度展布≥15ft）→ 稳健 H；**逐帧精化**（池化 H 为种子，本帧 <25px 一致点 LSQ，展布/角点一致性双护栏防退化） |
| ② 界内判定 | 脚点投全场世界坐标 ∈ X[-2,52] × Y[-2,96]（2ft 容差）|
| ③ 身高门 | 球员尺寸 110-340px（features_all 先验；远端 H 误差漏入的远处观众被确定性拦截） |
| ④ 十人遴选 | 按 `0.6×界内深度 + 0.4×球衣颜色`（灰衣裁判 0.05 被挤出）取 10 |
| ⑤ 时序借位 | 无检测帧 ±60s 借最近有效 H |
| ⑥ 比赛性门控 | 兜底帧 <6 个球员尺寸人影 → 置空（I-2 禁猜，非比赛画面） |

**实测（2026-10-03 v1.2）**：111/137 帧边界锁定（含 50 借位）+ 26 帧 ROI 兜底 + 10 空帧；kept p50=10/帧。视觉 QA：**近端/左右边贴合白线 ~5-15px；远端边仍外扩 20-40px**（模型在 CCTV 域的远端检出精度极限，即 L2 coverage 老问题），零星替补席站立人员可漏入——标注时一键删除即可。

**根治路径（已排程）**：用户完成 task 2 人工球场点标注后，用人工 GT 重建 H 替换本自动方案（同时反哺 keypoint_map 与 L2 标定层）。cv/spatial/keypoint_map.py 的 v1 表已证伪（p12/p14 等指认错误），**L2 标定复用须换用本文官方表**。

### 3.2 CVAT 内的可视锚

每帧附带 `court_poly` 多边形（全场矩形投影+画面裁剪）= 本帧使用的球场边界估计。**近端可信（±15px），远端仅供参考（±40px）**；标注员看到界内混入替补/观众骨骼 → 删除该 skeleton 即可（这正是人工修正环节的价值）。

## 4. 度量回灌（人标档位 × 机器算数值，互检）

```
S2 导出（事件卡档位 GT）
  └─ tools/shotcard_backfill.py        [建 S2 后我来写]
       ├─ 骨骼管线 → 髋部位移(起跳)、腕肘肩角(出手角)、头部相对高度(出手高)
       ├─ L2 单应   → 距篮/距篮板英尺、zone 复核
       ├─ F1 管线   → nearest_opp_ph（contest_dist 复核）
       └─ 一致性检查：人工档位 ⊇ 管线数值所在档？不一致 → 生成复核清单（不是自动改，人仲裁）
```

**这是 GoldenData v2 的核心机制**：人判档位、机器算数值，两者交叉验证——标注误差被双向钳制。

## 5. 质量门限（GoldenData v2）

| # | 检查项 | 门限 |
|---|---|---|
| S-G1 | phase 覆盖率 | task 2 内每有效帧恰有 1 个 phase tag（100%） |
| S-G2 | 阵地帧战术覆盖 | phase_halfcourt_off 帧的 off_/def_ tag 各 ≥1（≥95%） |
| S-G3 | 事件卡完整度 | 每个 shot 事件卡 ≥7/10 属性已填（make/zone/contest_dist 必填） |
| S-G4 | make 与官方一致 | 与 inside/shot 序列交叉 100%（不一致人工仲裁留痕） |
| S-G5 | 档位-数值互检 | §4 回灌不一致率 ≤10%，超限全量复核 |
| S-G6 | tag 一致性 | 抽 20 帧隔天重打，phase/tactic 一致率 ≥85%（Cohen κ≥0.75） |
| S-G7 | 术语纪律 | 标签只能取自 §1/§2 枚举，新增须先改本文档并升版本 |

## 6. 标注员操作顺序（一图流）

```
第 1 遍（task 2，137 帧，~1.5h）：court 15 点修正 + phase tag + tactic tag + 高光 tag
第 2 遍（S2-shot-cards，~90 帧，~2h）：投篮事件卡（框 + 档位 + gravity）
第 3 遍（S3-pose-17，137 帧，~2h）：骨骼修正（rtmlib 预标注后）
每完成一个任务：导出 zip → 通知跑回灌脚本 → 质检报告 → 修正 → 训练
```

## 7. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版：三层场景体系 + 事件卡 schema + 回灌互检机制 | ZCode 会话 |
