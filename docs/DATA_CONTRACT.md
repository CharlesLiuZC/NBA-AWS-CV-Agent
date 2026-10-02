# DATA_CONTRACT.md — Annotation JSON 总线数据契约

> 版本：schema v0.1（本文档 v1.0）｜ 生成：2026-10-02 ｜ 上游：[README.md](./README.md)（口径声明）
> 角色定位：**全系统唯一事实源（SSOT）**。整个系统 = 一条生产本 JSON 的管线 + 一切消费本 JSON 的呈现层。
> 引用关系：TECH_STACK 每层的输出契约、PRD 的功能验收、GATES_ACCEPTANCE 的门禁测量点全部引用本文字段。

---

## 0. 设计原则（不可违背的五条契约不变量）

| # | 不变量 | 违反后果 |
|---|---|---|
| I-1 | `ball.z_state="unknown"` 的球**禁止**映射地面坐标、**禁止**画轨迹（含战术板投影） | 伪轨迹=解说事故，评委逐帧可查 |
| I-2 | 任何无法判定的量一律 `null` 且对应 `*_src` 为空，**禁止猜值**（尤其 `offense_direction`/`team`/`xFG`） | 准确度分崩，NBA 专家一票否决 |
| I-3 | `stale=true` 或超龄状态**禁止**进入展示与解说（详见 §5 freshness 语义） | 展示过期状态=违背"真实在线"赛规精神 |
| I-4 | 转场（segment 切换）即 track 强制 reset；`track_id` 只在 segment 命名空间内有效，跨段引用须走身份重关联 | 跨段轨迹拼接=张冠李戴之源 |
| I-5 | `run.badge` 为一等字段；REHEARSAL 与 FINAL_ACCEPTANCE 在成片与网页 UI 上必须**视觉不可混淆**（颜色+文字+角标三重区分） | 彩排录屏被误当验收证据，评委真会倒放检查 |

**三条派生规则**（来自《技术路线全景》§3，评审视角的"工程严谨性"直接来源）：
1. **渲染层 = 纯函数**：`overlay(frame_idx, json) -> pixels`。Remotion 版与 OpenCV 版共用同一 JSON 与视觉规范 → 双渲染器天然一致互为备份。
2. **解说层 = 只引用 JSON 内数字**：事实校验 pass 扫描解说词中每个数字，必须能在 JSON 中找到出处，找不到即改写或删数字（IBM 温网教训的制度化）。
3. **Agent 工具 = 只读 JSON / 触发再渲染**：问答、相似回合、重放全部走同一事实源，杜绝"网页说的和视频说的不一样"。

---

## 1. 顶层结构

```json
{
  "meta":        { ... },   // §2 视频元信息 + time_map + run 徽章
  "segments":    [ ... ],   // §3 镜头段（含单应矩阵与攻守方向）
  "tracks":      [ ... ],   // §4 球员轨迹（像素+球场双坐标+身份）
  "ball":        { ... },   // §5 球（受 I-1 约束）
  "events":      [ ... ],   // §6 语义事件（叠加与解说的原子单位）
  "metrics":     { ... },   // §7 指标（官方优先+自算兜底+置空）
  "game_state":  { ... },   // §8 比分/节次/时钟（Leverage 前置依赖）
  "narration":   [ ... ],   // §9 解说词与音频
  "provenance":  { ... }    // §10 溯源
}
```

所有时间戳单位 = **秒（float，保留 3 位小数）**，一律为源视频时间轴（src 时间）；成片时间轴只存在于 `meta.time_map`。

---

## 2. `meta` — 视频元信息与 run 徽章

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `video_id` | string | ✅ | 输入视频唯一 id（建议 `sha256[:12]`）；抽签队标注也在此（`team_drawn`: "HOU"\|"DAL"） |
| `fps` | int | ✅ | 源视频帧率（默认 30） |
| `src_duration` | float | ✅ | 源时长（约 48.0） |
| `out_duration` | float\|null | ⬜ | 成片时长（含定格插入后 ≠ src_duration），渲染完成后回填 |
| `time_map` | array | ✅ | **原时间→成片时间映射表**，见下 |
| `run` | object | ✅ | run 徽章，见下 |
| `analysis_hz` | float | ✅ | 实际分析采样率（如 10.0 = 逐 100ms 一帧；**holdout 段必须逐帧 30.0**，见 I-5 关联的赛规） |

### 2.1 `time_map`（音画不漂移的唯一保障）

```json
"time_map": [[0.0, 0.0], [17.8, 17.8], [17.8, 19.3, "freeze#1"], [19.3, 20.8]]
```
- 每项 = `[src_t, out_t]` 或 `[src_t, out_t, "freeze#n"]`（第三个元素标记该区间为第 n 次定格插入）；
- 字幕、音轨、网页 seek **必须**经此表换算，禁止直接用 src 时间定位成片；
- 定格插入规则：每次高光定格 1–2 秒，成片时间轴在插入点非线性增长。

### 2.2 `run`（一等徽章）

| 字段 | 类型 | 枚举/说明 |
|---|---|---|
| `id` | string | run 唯一 id（uuid 或 `日期-序号`） |
| `badge` | string | `REHEARSAL` \| `FINAL_ACCEPTANCE`（**没有第三种状态**；DEV 剪辑演练也归 REHEARSAL） |
| `cache_bypass_reason` | string\|null | 值 `competition_holdout` 表示该 run 因 holdout 段强制绕过缓存 |
| `online_first_pass` | bool | **true = 本次为该视频首次运行且逐帧在线计算**（holdout 段必须为 true，这是赛规硬要求，见 PRD NFR-7） |

---

## 3. `segments` — 镜头段

```json
{
  "seg_id": 1,
  "t": [0.0, 23.4],
  "angle": "main",
  "H": [[...4x4...]] ,
  "reproj_err_px": 2.1,
  "conf": 0.98,
  "calib_origin": "auto_motion",
  "offense_direction": "left",
  "offense_direction_src": "rule",
  "valid": true,
  "validity": {"coverage": 0.93, "foot_err_m": 0.42}
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `seg_id` | int | 段序号；**track 命名空间 = (seg_id, track_id)** |
| `t` | [float,float] | 段起止（src 秒） |
| `angle` | string | `main`\|`closeup`\|`crowd`\|`other`（PySceneDetect + 启发式判别） |
| `H` | 4x4 array\|null | 像素→标准半场坐标的单应矩阵；null = 该段无标定（叠加层自动静默） |
| `reproj_err_px` | float\|null | 标定重投影误差（px）。**验收阈值：≤8px 可用 / ≤15px 边缘（置低 conf）/ >15px 置 H=null**【待取证-v3.0原文：门禁数值出处】 |
| `conf` | float\|null | 标定置信度 |
| `calib_origin` | string | `auto_motion`（自动运动标定，主路径）\| `manual`（人工关键帧 fallback，**只能标注使用，不得是唯一主路径**——v3.0 复核 §1 第 7 条死守项） |
| `offense_direction` | string\|null | `left`\|`right`（进攻篮筐方向）；**null 时一切依赖方向的指标置空**（I-2） |
| `offense_direction_src` | string\|null | `manual_anchor`（人工锚定）\| `rule`（规则推断 = 该 segment 内攻方球员 x 坐标中位数半场聚类）\| null |
| `valid` | bool | 段有效性总门（时间占比 + 标定质量 + 覆盖率的 AND） |
| `validity` | object | 门控明细：`coverage`（标定覆盖帧占比，验收 ≥0.90）与 `foot_err_m`（脚点平均误差，验收 ≤0.60m）【待取证-v3.0原文：门禁数值出处】 |

**切镜静默规则**：段边界 ±0.5s 内不叠加任何标注（转播惯例，观感反而专业）。

---

## 4. `tracks` — 球员轨迹

```json
{
  "seg_id": 1, "track_id": 7,
  "team": "HOU", "team_src": "jersey_palette",
  "jersey": 7, "name": "Alperen Sengun",
  "identity_conf": 0.93, "identity_src": "ocr+roster+manual",
  "k": [
    {"t": 6.2, "px": [1011.3, 309.5, 1076.5, 542.1], "conf": 0.77,
     "kpts17": [[x,y,c]×17],
     "court": [12.4, 8.1], "speed_mps": 4.1,
     "state_age_ms": 96, "stale": false}
  ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `seg_id` + `track_id` | int | 复合主键（I-4） |
| `team` | string\|null | `HOU`\|`DAL`\|`REF`（裁判）\|null（未知 → 相关指标置空，I-2） |
| `team_src` | string\|null | `jersey_palette`（预注册球衣色板 HSV+直方图）\|`siglip_kmeans`（零样本）\|`manual` |
| `jersey` | int\|null | 号码 OCR 投票结果（每 5 帧投票、连续 3 次一致才确认） |
| `name` | string\|null | 名单映射后的真名；null = 未解析 |
| `identity_conf` | float\|null | 身份置信度（三级融合：OCR 投票 + 名单先验 + ReID 仲裁） |
| `identity_src` | string\|null | 融合来源串，如 `ocr+roster+manual`、`manual`（HITL 修正后强制写 `manual`） |
| `k[].t` | float | src 秒 |
| `k[].px` | [x1,y1,x2,y2] | 像素 bbox |
| `k[].conf` | float | 检测置信度（现存工作区实测分布 0.27–0.87，见 Gate 0 证据） |
| `k[].kpts17` | [[x,y,c]×17]\|null | COCO-17 姿态关键点（**现有 `_annot/work/tracks.jsonl` 已是该格式，可直接对接**【本工作区实测】）；P2 之前不做 29/133 点 |
| `k[].court` | [u,v]\|null | 经 `segments[].H` 投影的半场坐标（米制，原点=进攻篮筐中点）；H=null 时必为 null |
| `k[].speed_mps` | float\|null | 速度（m/s），court 滑窗差分；court=null 时必为 null |
| `k[].state_age_ms` | int | **freshness 核心**：该状态距其观测帧的年龄（ms）。播放/分析解耦后由状态机回填 |
| `k[].stale` | bool | 超龄标记（阈值默认 500ms，参数化）；`stale=true` → 不进展示/解说/指标（I-3） |

**身份修正闭环**：HITL 工具改的是 JSON 字段（`name`/`team`/`identity_src:"manual"`），不是改模型；修正后仅重渲染受影响 segment，3 分钟内生效。

---

## 5. `ball` — 球（最弱一环，受 I-1 强约束）

```json
{
  "k": [{"t": 18.1, "ball_image_xy": [842.0, 211.0], "z_state": "unknown", "vis": 0.4}],
  "conf": 0.55,
  "note": "低置信,事件不依赖;禁止画伪地面轨迹"
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `k[].ball_image_xy` | [x,y]\|null | 图像坐标（仅当检测置信 ≥ 阈值时非 null） |
| `k[].z_state` | string | 固定 `"unknown"`（v3.0 复核 §1：空中球不映射地面）。单目 48s 转播**没有可靠的 3D 球位**，物理抛物线拟合（ball3d/GraviCap 系）为 P2 演示项，启用前 z_state 不得变 |
| `k[].vis` | float\|null | 可见性/置信度 |
| `conf` | float | 整体置信度（公开权重对球 mAP≈0.18 为已知事实【已核实】） |

**事件设计球无关**：出手/进球/持球判定走"姿态 + 比分牌 + 音轨词检 + VLM"多源投票（§6），球检测只做"出手后 0.8s 弧线"锦上添花，失败不伤任何指标。

---

## 6. `events` — 语义事件（叠加与解说的原子单位）

### 6.1 事件结构

```json
{
  "id": "e7",
  "type": "shot",
  "t": [18.1, 18.4],
  "actors": [["seg1", 7]],
  "zone": "top",
  "conf": 0.97,
  "verify": "pose+scoreboard+audio",
  "narrate": true,
  "make": true,
  "shot": {"shot_type": "jump", "dist_ft": 24.3, "nearest_def_ft": 4.2,
           "xFG": 0.43, "xFG_src": "official"},
  "freeze": {"insert": true, "dur_s": 1.2}
}
```

- `actors` 引用 track 复合键 `(seg_id, track_id)`；
- `verify` = 参与投票的证据源串（`pose`/`scoreboard`/`audio`/`vlm`/`physics` 的组合，**三选二起判**）；
- `conf` < 0.6 的事件只叠加不解说（防解说事故）。

### 6.2 事件类型字典（v0.1，受限词表——战术命名与官方 Play Finder 术语对齐）

| type | 判定主源 | narrate 默认 |
|---|---|---|
| `shot` | 姿态（手臂上举+起跳）+ 篮筐邻近 + 音轨词检 三选二 | true |
| `make`/`miss` | **入网减速至自由落体 10–90%（遮挡免疫）** + 比分牌 diff + 音轨 | true |
| `possession_change` | 持球人变更（球位姿+面向软融合） | false |
| `on_ball_screen` | 几何规则（轨迹模板，自研 0.7 权重）+ R(2+1)D pick 类（0.3）【勘误：Kuo Sloan 2016 查无此文，见 TECH_STACK 勘误表】 | true |
| `off_ball_screen` | 几何规则 | false |
| `handoff`（手递手） | 几何规则 | true |
| `cut`（空切） | 几何规则 | false |
| `post_up`（背身） | 几何规则 | false |
| `crowd_peak` | YAMNet cheering/applause 概率峰值 | false（高光锚点用） |

> 战术命名扩展规则：LLM 只能从本词表 + 备选名（带 conf）中选择，**禁止自由生成战术名词**；新增类型须改本字典并升 schema 版本。

---

## 7. `metrics` — 指标（官方优先，自算兜底，未知置空）

### 7.1 结构

```json
"metrics": {
  "xFG": [{"event": "e7", "value": 0.43, "src": "official", "src_ref": "官方数据文件行17"}],
  "gravity": [
    {"player": ["seg1",7], "value": 12, "src": "computed_proxy",
     "proxy": "gravity_proxy_eq_defenders", "lambda_m": 1.2,
     "scope": "frontcourt_set", "split": "interior"}
  ],
  "leverage_timeline": [{"t": 18.1, "wp_home": 0.52, "delta": 0.06, "src": "computed"}],
  "defensive_pressure": [{"player": ["seg1",7], "nearest_defender_distance_m": 1.3, "src": "computed"}]
}
```

### 7.2 指标字典与来源瀑布

| 指标 | 来源瀑布（优先级从高到低） | `src` 枚举 |
|---|---|---|
| xFG% | ① 主办方官方数据（Portal）② `api.nba.cn/.../inside/shot`（**本项目实测可用**【本工作区实测】，Referer 带 china.nba.cn）③ 自算模型（LR/LightGBM，2015-16 SportVU shot detail 含 closest defender 距离 + 25-26 投篮日志训练）④ 启发式 exp(−d/τ) | `official` / `official_cn_api` / `computed` / `heuristic` / null |
| Gravity | ① 官方 ② `gravity_proxy_eq_defenders`（Σexp(−λd)，λ 校准区间 0.5–1.5m，**校准后冻结**） | 同上 |
| Leverage | ① 官方 ② 自算 PBP 逻辑回归胜率模型 → ΔWP（**前置依赖 `game_state`；无比分上下文时置空**） | 同上 |
| nearest_defender_distance_m | 纯几何自算（依赖 `offense_direction` + `team`；任一未知 → null） | `computed` / null |

### 7.3 `gravity_proxy` 向官方口径对齐的三条形态规则（v3.0 复核 §5.5，零成本加分项）

1. 只在 **5 人+球均过前场半线**的帧计算（对齐官方"仅前场阵地战"）；
2. 汇报值 = **球员均值 − 数据池均值**（above-expected 形态，对齐官方 GRAV 定义）；
3. 按 **20ft（6.1m）拆 interior/perimeter 两档**（对齐官方分界）。

> 叙事口径：解说词只能说"我们的引力代理指标"，**永不宣称复现官方 Gravity**（官方底层 DEF PS 为专有算法【已核实】）。

### 7.4 置空规则总表（I-2 的落地）

| 条件 | 置空字段 |
|---|---|
| `segments[].offense_direction = null` | `nearest_defender_distance_m`、Gravity proxy、一切含方向语义的 zone 标注 |
| `tracks[].team = null` | 该 track 的引力/防守压力/攻守角色标注 |
| `game_state.score = null` | `leverage_timeline`（整条） |
| `segments[].H = null` | 该段全部 `court`/`speed_mps`/zone |
| `ball.conf < 阈值` | 球弧线叠加（事件不受影响） |
| 检测 `conf < 0.3` | 该帧该 track 不进 JSON（宁缺勿滥） |

---

## 8. `game_state` — 比赛状态

```json
{"home": "HOU", "away": "DAL", "score": [21, 18], "q": 2, "clock": "4:12",
 "src": "scoreboard_ocr+manual", "conf": 0.9}
```
- 来源：固定 ROI 比分牌 OCR（数字模板匹配优先）+ 调优窗口人工修正兜底（`src` 追加 `+manual`）；
- **这是 Leverage 的唯一前置**；`score=null` 时 Leverage 整条置空（§7.4），解说词降级为纯战术流（PRD 降级链 D-2）。

---

## 9. `narration` — 解说词与音频

```json
[{"event": "e7", "text": "申京顶着两人防守，24尺出手，预期命中率仅四成三！",
  "chars": 24, "dur_s": 4.4,
  "voice": "cosyvoice3", "style": "tactical",
  "fact_check": "passed", "tts_audio": "s3://.../e7.mp3"}]
```

| 字段 | 约束 |
|---|---|
| `text` | **≤25 字/条**（中文 TTS ≈5 字/秒，48s 总预算 220–240 字）；事件驱动短脉冲，禁止连续播报 |
| `dur_s` | = `chars / 5.5`（+10% 语速），节奏布局 pass 强制校验与上一条不重叠 |
| `voice` | `cosyvoice3` \| `polly_zhiyu`（config 一键切换，双 TTS 共存是韧性演示点） |
| `style` | `tactical`（战术流）\| `popular`（大众流）\| `caption`（静音字幕流）——三风格完整轨并行产出 |
| `fact_check` | `passed` \| `failed_and_rewritten`；事实校验 pass 规则见 §0 派生规则 2 |

**数字引用规范**：解说词中的每个数字（距离/命中率/比分/号码）必须能在本 JSON 的 `events`/`metrics`/`game_state` 中找到同值出处；查无出处 → 改写去掉数字或删除该条。

---

## 10. `provenance` — 溯源

```json
{"official_data": "file.csv@row17",
 "pipeline_version": "v1.3",
 "schema_version": "0.1",
 "weights": {"detector": "runs/pose_finetune/weights/best.pt@sha256前8位",
             "court_kpts": "yolo11n-basketball-court-keypoints@hf"},
 "ultralytics_ver": "8.4.x（pip freeze 锁定）",
 "tracker": "bytetrack.yaml"}
```
权重 SHA 与版本号随 run 写入——评委问"用的什么模型"时 10 秒可答。

---

## 11. 版本化与兼容性规则

1. `provenance.schema_version` 语义化：**MAJOR**（删字段/改语义）.**MINOR**（加可选字段）.**PATCH**（枚举补值）；
2. 渲染层/解说层/Agent 工具必须容忍未知字段（向前兼容），但**不得容忍违反 §0 五条不变量的 JSON**（校验器 fail-fast）；
3. schema 变更流程：改本文件 → 升版本号 → 在变更记录登记 → 门禁跑一遍 JSON Schema 校验（`schemas/annotation.schema.json` 与本文同步维护，落地在 Gate 1）；
4. **冻结后（10/8 起）禁止 MAJOR/MINOR 变更**，只允许 PATCH。

## 12. 与现存工作区产物的映射

| 现存产物 | 映射关系 |
|---|---|
| `_annot/work/tracks.jsonl`（`{frame,t,players[id,bbox,conf,kpts17]}`，**2Hz 抽稀采样**）【本工作区实测】 | → `tracks[].k`（但注意：实时链必须逐帧重测，2Hz 是离线标注产物，不得冒充在线采样——PRD NFR-7） |
| `_annot/batch_state.json`（117 个 80s 窗口，`mean_players` 8–12，部分窗口 valid=0=切镜/暂停）【本工作区实测】 | → segment 切分与"主视角段"挑选的先验依据 |
| `_annot/out/yolo_export/labels/`（57 个 YOLO txt，class 0=player）【本工作区实测】 | → 微调训练集（pose 数据集 **1280 train/270 val**，实测 **Box mAP50 0.847 / Pose mAP50 0.837**，验证于 270 val 图/2571 实例；另有 det 模型 mAP50 0.765 但其 images 目录已空） |
| `_annot/spatial/`（`H_wld2px.npy` 世界→像素单应、`spatial.jsonl` 含 `court_xy_ft`/`zone`/`is_three_candidate` 字段、`minimap/` 8 帧、`court_kpt.pt`）【本工作区实测】 | → `segments[].H` 与 `tracks[].k[].court` 的首版现实参照（英尺坐标系 v1 禁区系） |
| `_annot/batch/features_all.csv`（2.72MB 全场特征矩阵）【本工作区实测】 | → `events` 判定规则的先验特征库 |
| `_annot/work/identity.json`（method=human_visual_jersey_reading，6 人 HITL 确认：331=Amen Thompson #1 HOU、359=Clint Capela #15 HOU、506=Naji Marshall #13 DAL、334=Klay Thompson #31 DAL 等）【本工作区实测】 | → `tracks[].identity_src="manual"` 的首批种子 |

## 13. 变更记录

| 日期 | schema 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v0.1 | 初版定稿：五条契约不变量、字段级 schema、事件/指标字典、置空规则总表 | 规划 agent |
