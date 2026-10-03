# ANNOTATION_PLAYBOOK.md — NBA×AWS 数据标注总方案（执行手册）

> 版本：v1.0 ｜ 生成：2026-10-03 ｜ 适用：独行侠vs火箭 1080P 目标域素材（CCTV/腾讯转播域）
> 上游文档：[ANNOTATION_GUIDE.md](./ANNOTATION_GUIDE.md)（球场标定 v1）· [SCENARIO_ANNOTATION_SPEC.md](./SCENARIO_ANNOTATION_SPEC.md)（场景标注 v2 规范）· [DATA_CONTRACT.md](./DATA_CONTRACT.md)
> 标注执行人：Charles ｜ 平台：本地点选工具（:8124）+ CVAT（:8080）

---

## 0. 标注体系全景

```
源视频（1080P 全场）
  │
  ├─ FFmpeg 每15s抽帧 565 帧 ──► court检测 ──► 机位聚类 33 簇
  │       └─► 【作业B0】边界点选(8124)：每簇8击画线 ──► 精确边界多边形(人工真值)
  │                                              │
  ├─ 137 有效帧(7≤人数≤14,避开HOLDOUT) ◄────────┤ 边界传播→骨骼过滤
  │       ├─► 【作业T1】task2: 球场15点修正 + 26场景tag
  │       └─► 【作业T3】task4: S3骨骼(已预标注+边界过滤,人工修正)
  │
  └─ L4事件检测 25个出手事件 ±2.5s = 100 帧
          └─► 【作业T2】task3: 投篮事件卡(多维属性档位)

标注产物 ──► 回灌管线(档位-数值互检) ──► 微调训练 ──► 赛日闭环
```

**三个标注原则**（贯穿所有作业，源自 annotation_spec）：
1. **人标判别，机器算度量**：人工只做分类/关系/档位判断；像素、英尺、角度由管线计算。
2. **I-2 禁猜**：看不见、判不了就留空/outside/skip，禁止估。
3. **术语受限**：场景标签只能取规范枚举（对齐知识库 tactics_glossary），禁止自造词。

---

## 1. 作业清单与执行顺序

| 序 | 作业 | 平台/入口 | 规模 | 预计耗时 | 优先级 |
|---|---|---|---|---|---|
| B0 | 球场边界点选 | http://localhost:8124 | 33 机位簇（已完成 3） | 15-25 分钟 | 🔴 最高（T3 的前置） |
| T1 | 球场15点+场景tag | CVAT task 2 | 137 帧 | 1.5-2.5 小时 | 🟠 高 |
| T2 | 投篮事件卡 | CVAT task 3 | 100 帧（25事件） | ~2 小时 | 🟠 高 |
| T3 | 骨骼修正 | CVAT task 4 | 137 帧 | ~2 小时 | 🟡 中（等 B0 完成重传后再做） |

**推荐节奏**：B0（今天）→ 通知 ZCode 跑传播 → T1 → T2 → T3。每完成一项导出备份 zip。

---

## 2. 作业 B0：球场边界点选（人工真值）

### 2.1 为什么是手点

模型边界（官方映射表+聚类池化）实测近端 ±5-15px、**远端仍偏 20-40px**（域偏移极限）——用户裁定手动=真值。转播机位长静态 → **每机位只点一次**，33 簇即覆盖全场时段。方法对齐官方 court-registration（KaliCalib / SoccerNet GSR / supervision 教程）的**线对应**思路：角点缺失时用"线上两点"代替"角点"，交点由数学求交还原（画外也精确）。

### 2.2 线段模式协议（默认，每簇 8 击）

按顺序在**白色油漆线**上各点 2 点（同线两点隔开些更准）：

| 击序 | 目标线 | 怎么认 |
|---|---|---|
| ① ② | 近端底线 | 画面**下方**横贯的边线（底线，广告牌上缘旁） |
| ③ ④ | 左边线 | 画面**左侧**的纵边线（沿球员跑动方向延伸） |
| ⑤ ⑥ | 远端线 | 画面**上方**可见的边线/中线（常被广告牌部分遮挡，点可见段） |
| ⑦ ⑧ | 右边线 | 画面**右侧**的纵边线 |

每点一条线出彩色虚线延伸预览；8 击完成绿色多边形立即显示（**画外角自动求交还原**——你截图里右下角出画的场景就是为此设计）。

### 2.3 特殊情形

| 情形 | 操作 |
|---|---|
| 远端线整条不可见（特写/切角） | 勾选顶部"远端线不可见"，上边沿画面边缘封闭 |
| 非比赛画面（回放/暂停/观众/入场） | `K` 跳过 |
| 整场不可辨认（无法画线） | 紫色按钮"保留自动边界" |
| 点错 | `Z` 撤销逐点回退 |
| 四角全可见且想快点 | `C` 切四角模式（顺时针从画面下方靠左角起 4 击；可加⑤⑥中线两端供战术板用） |
| 翻回改某簇 | "上一簇"按钮（旧数据自动加载） |

**快捷键**：Z 撤销 / S 保存并下一簇 / K 跳过 / L 线段模式 / C 四角模式。

### 2.4 完成后（ZCode 执行）

```bash
cd tools
python cvat_boundary_apply.py apply    # 你的多边形→137帧骨骼重过滤+边界重算（画外角自动裁剪回画面内）
python cvat_boundary_apply.py upload   # 重传 CVAT task 4（骨骼+court_poly 绿色边界）
```

---

## 2.5 量产流（2026-10-03 新增：训练数据大批量标注）

**目标**：训练级数据量产（17fps 密集帧 + 秒级/帧审阅）。**工具：快速标注器 http://localhost:8127**（不经 CVAT）。

```
fastprep_extract.py b1 3300 3600   # 17fps 抽帧（300s→5100帧,1.1GB）
fastprep_pose.py b1                # 后台离线预标注（FTv3 逐帧+B0边界时间就近分配,200帧/块断点续跑）
fast_annotator.py → :8127          # 审阅式标注
```

**操作（每帧正常 1-3 秒）**：帧自带"边界过滤后骨骼" → `Space` 直接下一帧（自动保存）；拖拽框选误标者 → `D` 删除；漏检球员 → `X` 进补人模式，框住他（服务器对裁剪区跑 FTv3，17 点即刻出现）；`B` 上一帧、`U` 恢复自动、`J` 标非比赛帧。标签落 `fast_data/<batch>/labels.json`。

**扩量**：新批次=新时间窗重复三步（b2/b3…）；全场比赛（3300-11800）≈ 8.6 万帧 / 12GB / 预标注约 7h 后台。

## 3. 作业 T1：球场 15 点 + 场景 tag（CVAT task 2 `court-kpt48-137frames`）

### 3.1 只标 15 个点（其余 33 个不管）

**A 组 · high 8 点（必精确，放大 200%+，点在两线交点中心）**：

| CVAT 点 | 位置 | 世界坐标(ft) | 视觉特征 |
|---|---|---|---|
| p29 | 罚球线左端 elbow | (17,19) | 禁区左线∩罚球线 |
| p12 | 罚球线右端 elbow | (33,19) | 禁区右线∩罚球线 |
| p31 | 禁区左下角 | (17,0) | 禁区左线∩底线 |
| p14 | 禁区右下角 | (33,0) | 禁区右线∩底线 |
| p22 | 罚球线中点 | (25,19) | 轴上自对称 |
| p27 | 三分左 wing | (3,14.2) | 左直线段∩弧 |
| p38 | 三分右 wing | (47,14.2) | 右直线段∩弧 |
| p37 | 三分弧顶 | (25,29) | 弧最高点 |

**B 组 · mid 7 点（尽量，看不清 outside）**：p30(17,9.5) p13(33,9.5) 禁区线中点；p8(21,19) p34(29,19) FT圆∩罚球线；p28(3,0) p39(47,0) 底角三分点；p35(50,0) 底线右端。

> ⚠️ 注意：task 2 的语义按**本项目 keypoint_map v1 表**（近端半场 Y∈[0,47] 口径）。上轮发现的"官方表 vs 自制表"差异属 L2 标定层的口径选择，不影响本任务——你按表内世界坐标的**语义**点画面中对应地标即可。

**可见性三态**：清晰→点中；遮挡但线走向明确→点推断位；完全不可见→`Q` outside。

### 3.2 场景 tag（26 个，三层体系）

**层1 phase（每帧必标恰一个）**：`phase_fast_break` 快攻/早攻 ｜ `phase_halfcourt_off` 阵地（默认档）｜ `phase_second_chance` 前场板二次进攻 ｜ `phase_dead_ball` 死球/罚球/发球/回放 ｜ `phase_steal_turnover` 抢断/失误转换瞬间。

**层2 tactic（阵地帧标攻防各一）**：
- 进攻：`off_pnr` 挡拆（含西班牙挡拆）｜ `off_dho` 手递手 ｜ `off_offscreen` 无球掩护 ｜ `off_cut` 空切 ｜ `off_iso` 单打 ｜ `off_postup` 背身 ｜ `off_spread` 拉开一星四射 ｜ `off_none` 无明确战术
- 防守：`def_man` 人盯人（默认）｜ `def_drop` 沉退 ｜ `def_hedge` 延阻 ｜ `def_switch` 换防 ｜ `def_trap` 包夹 ｜ `def_ice` 底线诱导 ｜ `def_zone` 联防 ｜ `def_help` 协防轮转

**层3 highlight（见到才标可多标）**：`hl_steal` 抢断 ｜ `hl_block` 盖帽 ｜ `hl_alleyoop` 空接 ｜ `hl_buzzer` 压哨 ｜ `hl_off_rebound` 前场板。

**预期分布**：阵地≈60%、死球≈20%、快攻≈15%、其他≈5%；偏离过大 ZCode 会提示扩帧。

### 3.3 键位流

拖点修正 → `F` 下一帧 → 每 10 帧 `Ctrl+S`。特写/切镜帧：点跳过、phase 标 `dead_ball` 即可。7 个 job（Job #8-#14）按序完成。

---

## 4. 作业 T2：投篮事件卡（CVAT task 3 `S2-shot-cards`）

### 4.1 标注单元

每个出手事件 4 帧（准备/蓄力/出手/跟进），帧名 `e<事件号>_t<秒>.jpg`。25 个事件 ≈ 100 帧。

### 4.2 shot 框（射手，红）10 属性

| 属性 | 枚举 | 判据要点 |
|---|---|---|
| shot_type | jump/layup/dunk/floater/hook/ft | 出手方式 |
| zone | paint/mid/left_corner/right_corner/left_wing/right_wing/top/backend | 出手位置区域 |
| release_height | low/chest/head/above_head/peak | 球离手瞬间球的高度 |
| release_angle | flat/normal/high_arc | 出手弧线档 |
| jump_height | none/low/normal/high | 起跳腾空程度 |
| contest_dist | smothered(<1身位)/contested/open/wide_open | 最近防守人距离 |
| contest_angle | front/side/behind/no_defender | 防守人相对射手-篮筐连线方位 |
| gravity_at_shot | 1-5 | 1=无人管 3=正常对位 5=包夹 |
| make | yes/no/unknown | 结果（与官方逐投对齐） |
| xfg_official | 数值可空 | 仅查到 api.nba.cn 官方值才填，否则留空（I-2） |

### 4.3 defender 框（防守人，蓝）3 属性

`role`: on_ball 对位 / help 协防 / screener_def 防掩护人 / irrelevant；`block_attempt` 是否封盖动作（hl_block 证据）；`gravity` 该防守人被拉扯程度 1-5。

### 4.4 每事件流程

浏览 4 帧整体判断（shot_type/zone/make）→ 出手帧画射手框+填出手属性 → 最近防守人框+contest 属性 → 明显协防再加一个 defender(help)。

---

## 5. 作业 T3：骨骼修正（CVAT task 4 `S3-pose-17-137frames`）

**等 B0 传播重传后再开始**（当前在线的是模型过滤版，B0 完成后为你手定边界版）。届时每帧 Items = 10 骨骼 + 1 court_poly（你的手点多边形）。

修正要点：
1. **先看绿框**（court_poly）= 边界真值；框内混入的替补/观众骨骼 → 选中删除（一键）；
2. 漏检的场上球员：左侧 person skeleton 工具新画（17 点预标注质量好，主要是删/增而非画）；
3. 遮挡点拖到推断位（outside=false），不可见设 outside（`Q`）——I-2 禁猜；
4. 裁判已由"球衣颜色排序"挤出（灰衣得分 0.05），如仍有个别混入直接删。

---

## 6. 质量门限（GoldenData v2/v3，验收时 ZCode 自动检查）

| # | 检查项 | 门限 |
|---|---|---|
| B-Q1 | 边界点选覆盖 | 游戏 类簇 100% 完成（skip 仅限非比赛） |
| B-Q2 | 传播抽查 | verify 表 12 帧：绿线与白线目测偏差 ≤10px |
| G1 | 球场点重投影 | p50 ≤ 8px |
| G2 | 有效帧 | ≥80/137 |
| G3 | high 点覆盖 | 每有效帧 ≥6/8 |
| G5 | HOLDOUT 泄漏 | =0（8490-8590/9600-9700 零触碰） |
| S-G1 | phase 覆盖 | 有效帧 100% 恰 1 个 |
| S-G2 | 阵地帧战术 | off_/def_ 各≥1（≥95%） |
| S-G3 | 事件卡完整 | ≥7/10 属性，make/zone/contest_dist 必填 |
| S-G4 | make 官方对齐 | 与 inside/shot 序列 100% |
| S-G5 | 档位-数值互检 | 不一致率 ≤10%（回灌脚本双向校验） |
| S-G6 | tag 复标一致 | 抽 20 帧 κ≥0.75 |
| 判例库 | 边界情形 | 记 `docs/annotation_cases.md`（帧号+裁定） |

---

## 7. 数据流转（标注之后）

```
B0 clicks.json ──► cvat_boundary_apply ──► task4 重传（边界真值版）
T1 导出(CVAT for images 1.1) ──► cvat_export_to_yolo ──► 微调 court_kpt.pt ──► L2 coverage≥0.90 (D3 收口)
T2 导出 ──► shotcard_backfill（骨骼/L2/官方三路回算档位）──► xFG 特征训练集
T3 导出 ──► YOLO11-pose 域内微调 ──► F5 出手几何精确回算
全部 ──► Annotation JSON 总线 ──► L6 语义层解说
```

## 8. 运维

| 项 | 命令/值 |
|---|---|
| 点选工具启动 | `cd tools && D:/anaconda3/python.exe boundary_annotator.py` → :8124 |
| CVAT 启动 | `cd tools/cvat-develop && CVAT_VERSION=v2.77.0 docker compose -f docker-compose.yml up -d cvat_db cvat_redis_inmem cvat_redis_ondisk cvat_server cvat_worker_utils cvat_worker_import cvat_worker_export cvat_worker_annotation cvat_worker_webhooks cvat_worker_quality_reports cvat_worker_chunks cvat_worker_consensus cvat_ui traefik cvat_opa` |
| CVAT 账号 | charles / <CVAT本地密码见tools/cloud_env.local> |
| 数据备份 | 每完成一个 job：CVAT 任务页 Export → CVAT for images 1.1 → zip 存 tools/cvat_export/ |
| 数据落盘 | clicks.json / pred_pose17/ / boundary_annot/（机器重启不丢；CVAT 在 docker volume，导出防丢） |

## 9. 变更记录

| 日期 | 版本 | 变更 |
|---|---|---|
| 2026-10-03 | v1.0 | 初版：B0/T1/T2/T3 四作业总方案（含边界点选线段协议） |

## 10. 黄金数据链路（2026-10-03 v2 上线）

```
云端审阅(fast_annotator) ──reviewed帧──▶ golden_harvest ──数据集──▶ golden_retrain(FTv3→FTv4, 本地GPU)
      ▲                                                        │
      └────────── ⚡队列(queue.json 低置信优先) ◀── golden_queue ◀┘
```

### 命令（全部在 tools/ 下，训练/打分用 anaconda python）
| 步骤 | 命令 | 说明 |
|---|---|---|
| ① 收割 | `python golden_harvest.py b1` | 拉云端 labels→YOLO-pose 数据集 tools/golden_data/b1/（≥50帧才值得训） |
| ② 重训 | `D:/anaconda3/python.exe golden_retrain.py golden_data/b1` | FTv3热启动，默认30epoch，产物写 golden_data/LAST_MODEL.txt |
| ③ 队列 | `D:/anaconda3/python.exe golden_queue.py b1 --deploy` | FTv4给未审帧打分：漏检帧>低置信帧>其余；queue.json 直传云端 |
| ④ 生效 | 标注器刷新 | 状态栏出现 `⚡队列N` = 帧序已按优先级重排 |

- 冒烟验证已通过（2026-10-03）：`--smoke` 链路 19帧/175人/2epoch/queue.json 全绿
- Python312 缺 matplotlib 依赖链 → **训练/推理一律用 `D:/anaconda3/python.exe`**（ultralytics 8.4.165 + cu128）
- 团队分工：云端 fast_annotator=量产审阅；云 CVAT(:8443)=球场点/投篮卡精标；两者共用 COCO-17 点表

### 批次扩产一键流水线（2026-10-04）
```
bash tools/run_batch.sh b2 0 300        # 抽帧→pose→scp→OSS→清理→验证 全自动(约2-3h)
```
- 源视频硬编码于 fastprep_extract.py：**独行侠vs火箭全场回放**(11750s)，与赛题聚焦一致
- 段位建议：开局 0-300(阵容齐)/3600-3900(接 b1)/末节决胜段——按需改 t0 t1
