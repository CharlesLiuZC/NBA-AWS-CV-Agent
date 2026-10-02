---
domain: seed
source: 项目内部文档(标注规范)
url: ""
license: 本项目内部资料
title: ANNOTATION_GUIDE.md
---

# ANNOTATION_GUIDE.md — 标注规范 · 工具选型 · GoldenData 标准 · 执行手册

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 上游：[README.md](./README.md) · [../annotation_spec.md](../annotation_spec.md) · [DATA_CONTRACT.md](./DATA_CONTRACT.md)
> 服务目标：HANDOFF §7.3 **D3 收口**（L2 标定 coverage 0.87 → ≥0.90）+ L3 身份层种子 + L4 事件评测集。
> **标注执行人：Charles（本手册假定标注者已打开 CVAT）。**

---

## 0. TL;DR — 现在就能开标

| 项 | 值 |
|---|---|
| 标注平台 | **CVAT**（本地 Docker）：http://localhost:8080 |
| 登录 | `charles` / `{CVAT本地密码已抹除-见tools/cloud_env.local}`（首次登录后建议改密码） |
| 就绪任务 | **task 1 `court-kpt48-137frames`**：137 帧 1080P，已带 48 点 skeleton 预标注（2315 个可见点） |
| 本轮要标什么 | **只标 15 个高价值球场点**（8 high + 7 mid），其余 33 点一律不管 |
| 预计耗时 | **约 1.5–2.5 小时**（137 帧 × 平均 15 点拖拽修正） |
| 验收门限 | 逐帧重投影 p50 ≤ 8px；抽 15 帧双标点位一致率 ≥90% |
| 标完之后 | 导出 → `tools/cvat_export_to_yolo.py` → 微调 `court_kpt.pt` → 重跑 `calibrate_video.py` 验证 ≥0.90 |

---

## 1. 为什么标注是当前最高杠杆（赛题联动）

1. **人工 55 分 = 标注准确度 + 观感 UX**（评分结构，见《夺冠作战手册》）：L2 球场坐标系是"战术板/minimap/防守压力弧/zone 叙事"的共同地基——L2 差 3pp，所有依赖世界坐标的展示都在带病运行。
2. **D3 门禁未过**（coverage 0.87 < 0.90）：根因是 `court_kpt.pt`（Roboflow 公开权重）在 CCTV 目标域的**检出率不足**（碎镜/遮挡帧 <4 点）。微调需要目标域 GT——这正是本轮 137 帧的用途。域偏移已实证（480p 腾讯域 players/frame≈0.1 vs 1080P CCTV 域 2.9），**训练帧必须来自本片 1080P 主镜头**。
3. **L4 事件层剩余误报**（看台近景举手）的修复 = 用 court 坐标过滤"foot 不在场内"的误报 → 依赖 L2 收口。**标注 T1 是在给事件层消误报铺路**。
4. **L3 身份层**需要号码→track 的 GT 种子（T3），这是"解说张冠李戴事故"（R4）的防线。
5. 比赛日闭环叙事：考试视频当晚用同一条管线标帧 → 反哺微调 → 模型变强。标注体系 = "训练-推理闭环"的技术地基（annotation_spec §1.4）。

**ROI 判断**：T1 ≈ 2 小时人力 → 直接抬 L2/L4 两层门禁；是全部可选工作中单位时间价值最高的一项。

---

## 2. 工具选型（四个包的定位结论）

| 包 | 性质 | 结论 |
|---|---|---|
| **cvat-develop.zip** | 全功能标注平台（Apache-2.0，Docker 部署） | ✅ **主力已部署**：视频 tracking + interpolation + skeleton 模板 + 任务/质检/导出生态最全。部署细节见 §10 |
| **supervisely-master.zip** | **Python SDK + 应用框架**（开源版早已不含可自托管平台本体，平台是 SaaS/企业版） | ✅ SDK 已装入 venv（`tools/venv_annot`），定位=**格式转换兜底库**（Supervisely ↔ COCO ↔ YOLO 互转生态成熟），不是标注平台 |
| **mmpose-main.zip** | 姿态估计训练框架（mmcv 全家桶） | ⏸ 源码已解压就位。**训练环境按 P2 冻结不装**（Windows+torch2.11 的 mmcv wheel 地狱；且 v3.0 口径 RTMPose 走 rtmlib 免 mmcv 路线——`rtmlib` 已装入 venv，可做 17 点人体预标注） |
| **COCO-WholeBody-master.zip** | 133 点全身姿态数据集仓库 | 📚 仅作规范参考。**v3.0 已明确不上 133 点**（COCO-17 够用），本轮不启用 |

**为什么是 CVAT**：本项目标注的三个刚需——① 球场 48 点 = **skeleton 模板**（自定义 48 子点）；② 身份 track = **视频 track + 插值**；③ 事件 GT = 时间段判定。CVAT 三项原生支持；Supervisely 开源版一项都给不了（只有 SDK）；Roboflow 快但云端传视频有数据出境+网络风险。

---

## 3. 标注资产盘点（已就位）

| 资产 | 位置 | 说明 |
|---|---|---|
| 137 帧 1080P | `tools/annot_frames/tXXXXXX.jpg` | 采样自全场有效秒（7≤人数≤14），**避开 HOLDOUT**（8490-8590 / 9600-9700 冻结段）；其中 27 帧属 TRAIN-B（3400-3500） |
| 帧清单 | `tools/annot_frames/manifest.csv` | t_sec / 文件名 / TRAIN-B·FULL-GAME 标记 |
| 预标注 | task 1 内（court_kpt.pt 推理，conf>0.3 计 2315 点） | 低置信帧（5-8 点）正是 D3 痛点帧，人工价值最高 |
| 预标注原始 CSV | `tools/pred_court/pred_court.csv` | 模型 48 点全量输出（含低置信），训练时可对比修正量 |
| 可视化抽检 | `tools/pred_court/viz_t*.jpg` | 前 5 帧模型预测叠图（点位语义核对用） |
| 48 点语义映射 | `cv/spatial/keypoint_map.py` + `schemas/court_keypoints.json` | 标注点位语义的权威定义（§4.1） |
| 世界坐标常量 | `cv/spatial/court_model.py` | NBA 半场英尺几何（禁区 16ft/FT 19ft/三分 23.75ft） |

**数据纪律（红线）**：
- HOLDOUT 两个窗口（8490-8590、9600-9700）**零触碰**——采样清单已避开；后续任何扩帧同理。
- 所有坐标以**源视频 1920×1080 像素系**为准（本批帧即源分辨率）。
- 遵守 DATA_CONTRACT I-2：**无法判定就置空，禁止猜值**——点位看不见就留 outside，不要"估一个"。

---

## 4. T1 球场 48 关键点（最高优先级，D3 收口）

### 4.1 点位语义速查表（CVAT 里显示为 p0–p47）

**你只需要管下面 15 个点**，其余 33 个索引（映射表 low/None）一律**不标**（训练时它们 v=0，模型与标定器都不消费）。

#### A 组 · high 8 点（必须精确，容差 ≤5px）

| CVAT 点 | 场地位置 | 世界坐标(ft) | 视觉特征（1080P 主机位） |
|---|---|---|---|
| `p29` | 罚球线左端 (elbow L) | (17, 19) | 禁区左侧线与罚球线交点 |
| `p12` | 罚球线右端 (elbow R) | (33, 19) | 禁区右侧线与罚球线交点 |
| `p31` | 禁区左下角（底线端） | (17, 0) | 禁区线与底线交点·左 |
| `p14` | 禁区右下角（底线端） | (33, 0) | 禁区线与底线交点·右 |
| `p22` | 罚球线中点 | (25, 19) | 罚球线中点，自对称轴上 |
| `p27` | 三分左 wing | (≈3, 14.2) | 左三分直线段与弧的交点 |
| `p38` | 三分右 wing | (≈47, 14.2) | 右三分直线段与弧的交点 |
| `p37` | 三分弧顶 | (25, 25.75) | 三分弧最高点（轴上） |

#### B 组 · mid 7 点（尽量标，看不清可 outside）

| CVAT 点 | 场地位置 | 世界坐标(ft) | 备注 |
|---|---|---|---|
| `p30` | 禁区左线中点 | (17, 9.5) | 禁区左边线中点 |
| `p13` | 禁区右线中点 | (33, 9.5) | 禁区右边线中点 |
| `p8` | FT圆∩禁区顶线·左 | (21, 19) | 罚球圈与罚球线交点·左 |
| `p34` | FT圆∩禁区顶线·右 | (29, 19) | 罚球圈与罚球线交点·右 |
| `p28` | 左底角三分点 | (3, 0) | 三分直线段与底线交点 |
| `p39` | 右底角三分点 | (47, 0) | 三分直线段与底线交点 |
| `p35` | 底线右端∩边线 | (50, 0) | 部分视角易误配，谨慎 |

**历史教训（keypoint_map 注释）**：mid 档的 35/28/39 曾在部分视角产生错误对应（seg5 误差 307px）。**拖这些点前先在画面里找到明确交点，找不到就 outside，不要硬拖**。

### 4.2 标注规则（GoldenData 判据直接嵌入操作）

1. **精确点位 = 线与线的交点**（不是线中间）：elbow 拖到两条线交汇的中心；弧顶拖到弧的最高点。放大到 200%+ 校准（滚轮缩放）。
2. **可见性三态**：
   - 清晰可见 → 点到位（outside=false）；
   - 被球员/裁判**遮挡但几何可推断**（如禁区角被脚挡住但线的走向明确）→ 拖到推断位置（outside=false）。**推断属允许行为**（这是几何标注，不是猜测量值）；
   - **完全看不见/画外** → outside=true（快捷键 `Q`），**禁止估位置**。
3. **无关 33 点不处理**：预标注里它们大多 outside；若模型把 low 点标成了可见（预标 outside=false 的非 15 点清单点），**拖出画面外或设 outside 即可**，训练时会以 v=0 消化。快速判别：点位名不在 §4.1 表内的 → 一律 outside。
4. **特写/切镜帧**：篮筐特写、球员特写、观众席帧——场地点不可见即全部 outside（或跳过该帧不进训练集，导出脚本会自动剔除"可见点<6"的帧）。
5. **禁止**：修改点位索引语义（p29 永远是 elbow L，不许标到别处）；删除 skeleton（只动点）。

### 4.3 CVAT 操作步骤（键盘级）

1. 浏览器开 http://localhost:8080 → 登录 → Tasks → **court-kpt48-137frames**（task #2）→ 点 **Job #8**（frames 0-19）。
2. 每帧操作流：
   - 点位已在（预标注）→ **拖拽修正**（单击点选中，拖到交点）；放大镜：`Ctrl+滚轮` 缩放，按住空格+拖 = 平移。
   - 点是 outside（空心）→ 双击该点或拖出来即变实心；快捷键切换 outside：选中后按 `Q`。
   - 误删了点：`Ctrl+Z` 撤销。
3. 完成一帧 → `F` 下一帧（`D` 上一帧）。**不需要每帧点 Save**——CVAT 自动保存草稿，每 10 帧按一次 `Ctrl+S` 落库。
4. 标完 Job 1 → Jobs 列表进 Job 2（frames 20-39）……共 7 个 job，每个 17-20 帧。
5. 全部标完 → 任务页 Actions → **Export task dataset** → 格式选 **`Ultralytics YOLO Detection 1.0`**（pose 需转换脚本）或 **`CVAT for images 1.1`**（推荐，转 YOLO 由本地脚本做，见 §9）→ 下载 zip 放 `tools/cvat_export/`。

**效率提示**：先浏览一轮（`F` 快进），只标画面清晰的主镜头帧，特写/切镜帧直接跳过——有效帧预计 90-110。

---

## 5. T2 球员框/姿态/类别（P2 选做，为 referee 类与域多样性）

- **口径**：四类目 `0:player / 1:referee / 2:ball / 3:hoop`（annotation_spec §1.1 既有），姿态 COCO-17（§1.2，`kpt_shape: [17,3]`）。**明确不上 COCO-WholeBody 133 点**（v3.0 决策）。
- **范围**：同 137 帧。player 框已有 dataset v0.3 全量（14774 框），本轮增量价值 = **referee 200+ 框**（spec §6 局限#2：裁判亮度分类有误判）+ hoop 锚点复验。
- **最小执行**：建 rectangle 任务（labels: player/referee/ball/hoop），每帧画 referee 框（哨子/黑灰制服特征）；hoop 每帧一个框（篮筐+篮板区域）。
- **GoldenData**：框 IoU 修正后自检 ≥0.9；referee 与 player 边界情形（穿队服的教练）→ 保守标 player 并在备注记帧号。
- 预标注可复用 `_annot/run_track.py`（YOLO11n-pose+ByteTrack）输出转 CVAT——需要时我来跑。

---

## 6. T3 身份 track（L3 身份层种子，高价值中优先）

- **目的**：扩充 `_annot/work/identity.json`（已有 6 人：331=Amen#1、359=Capela#15、506=Marshall#13、334=Klay#31、7=HOU#10、303=HOU#30），给号码 OCR+ReID 提供 GT。
- **工具**：CVAT **video 任务**（不是 images）：投喂 80s 切片（如 TRAIN-B 3400-3480），开 tracking mode。
- **操作**：主镜头段内，对每个可读号码球员建 track（rectangle + label=`jersey_<号码>`），用插值（选中两关键帧后 `Shift+N`? 实际：右键 track → switch interpolated）保持到号码不可读为止；**切镜即止（track 断开正常，契约 I-4：track_id 只在 segment 命名空间内有效）**。
- **GoldenData**：号码可读帧 ≥3 帧才建 track；同一物理人在一段内只许一条 track；不确定号码 → label=`unknown_<首次出现秒>`，禁止猜号。
- 产出表：`identity_v2.json`（track_id ↔ jersey ↔ 出现时段 ↔ 置信）。

---

## 7. T4 事件 GT（L4 评测集，验证三源融合）

- **目的**：给 `cv/events/` 三源投票器一个 precision/recall 评测底座——现在是"150s 段 3 个 conf=1.00 make 与比分变化吻合"的单段证据。
- **形式**：**表格标注**（不进 CVAT，回放+秒表式记录更高效），模板 `tools/events_gt.csv`：
  ```
  t_start,t_end,type,actor_jersey,zone,make,verify_note
  3351.2,3351.6,shot,7,three,true,pose+scoreboard+audio 三源齐
  ```
- **词表**（与 DATA_CONTRACT §6.2 受限词表一致，禁止造新词）：`shot / make / miss / possession_change / on_ball_screen / off_ball_screen / handoff / cut / post_up / crowd_peak`。
- **时间戳纪律**：以**源视频时间轴**（src 秒，3 位小数）为准；shot 区间=起跳→出手释放；make 时刻=球入网（与 scoreboard diff 时刻比对，容差 ≤0.5s）。
- **交叉验证**：`inside/shot?gameId=0022500491`（官方逐投序列）与人工 make/miss **必须 100% 一致**，不一致的逐条回看仲裁。
- **范围**：t=3250-3500（覆盖 L4 已跑段 + TRAIN-B），250s 约 30-40 个事件，≈40 分钟。

---

## 8. GoldenData 标准（全部任务的验收门限）

> 定义：**GoldenData = 可被下游直接消费、且通过自动质检的标注集**。光"标了"不算数，过门限才算。

### 8.1 硬门限（自动化检查，导出后跑 `tools/check_golden.py`）

| # | 检查项 | 门限 | 方法 |
|---|---|---|---|
| G1 | 帧级重投影误差 | p50 ≤ 8px（对齐 calibrator 门限） | 标注点→映射表世界坐标→RANSAC 单应→反投影残差 |
| G2 | 有效帧数 | ≥80 帧（137 中特写/切镜剔除后） | 可见点<6 的帧剔除 |
| G3 | high 8 点覆盖率 | 每有效帧 ≥6/8 可见 | 训练信号密度下限 |
| G4 | 点位语义错标 | =0 | 抽 15 帧人工复核 + G1 残差异常自动暴露 |
| G5 | HOLDOUT 泄漏 | =0 | 帧名清单比对（t∈冻结窗口 → fail） |
| G6 | train/val 划分 | 按**镜头段**切（seed42，80/20） | 禁止随机帧切（同镜头相邻帧泄漏会虚高 val） |

### 8.2 一致性协议（人是一致的吗？）

- **双标抽检**：随机抽 15 帧，隔天重标一遍；同点位一致率 ≥90%，中位偏移 ≤4px。不达标 → 回看规范 §4.2 的交点定义，全量复核 A 组点。
- **边界判例沉淀**：遇到"这算不算"的情形（遮挡推断、特写帧、弧顶歧义），记录到 `docs/annotation_cases.md`（一行一条：帧号+截图+裁定），下一次同情形直接查表——**判例库就是标注规范活的附录**。

### 8.3 置信与溯源（契约 I-2 落地）

- 导出数据每帧带 `provenance`：`{"pred_conf": 模型置信, "corrected": true/false, "annotator": "charles"}`。修正过的点 `corrected=true`——微调时可以对"修正点"加权采样（模型错得多的地方学得多）。

---

## 9. 数据流转（标完之后发生什么）

```
CVAT 导出 zip (CVAT for images 1.1)
  └─ tools/cvat_export_to_yolo.py      [待写，标注完成即写]
       ├─ 只取 §4.1 的 15 点（其余 v=0），生成 YOLO pose txt（kpt_shape[48,3]）
       ├─ 按 G6 镜头段切 train/val，写 data.yaml
       ├─ G1-G5 质检报告 → tools/cvat_export/quality_report.json
       └─ 输出 dataset/court_v1/
  └─ 微调 court_kpt.pt（ultralytics pose，初始权重=现权重；4070 ~20min）
       └─ 重跑 cv/scripts/calibrate_video.py → coverage ≥0.90 ? (D3 门禁)
             ├─ 达标 → L2↔L4 集成（court 过滤误报，HANDOFF §7.2）
             └─ 未达标 → 判例库+§7.4 映射表精化（补 mid/low 语义）
```

**回灌纪律**：每轮标注 → 训练 → 评测的 artifact 落 `artifacts/annot/`（数据集版本号 court_v1/v2…，跑 train 时锁定），保证"哪个模型吃了哪些帧"可追溯。

---

## 10. 环境运维备忘（CVAT 本地实例）

- **部署形态**：`tools/cvat-develop/` + Docker（mirror 走 daocloud/1ms/dockerproxy 拉取后 retag），核心 15 容器（analytics 的 vector/grafana 未启，不影响标注）。镜像=CVAT 2.77.0（2026-09-29 build，含前端修复）。
- **现役任务**：task 2 `court-kpt48-137frames`（Job 8-14）。旧 task 1 因建任务时 skeleton label 缺 SVG 模板已删除重建——**坑记录：skeleton label 创建必须带 48 节点 svg 模板（`data-label-name` 引用子标签），否则前端 addSkeleton 报 `Cannot read properties of undefined (reading 'attr')` + "Could not receive image data"；label 存在后 svg 只读，只能删任务重建**。
- **启动**（重启后）：`cd tools/cvat-develop && CVAT_VERSION=latest docker compose -f docker-compose.yml up -d cvat_db cvat_redis_inmem cvat_redis_ondisk cvat_server cvat_worker_utils cvat_worker_import cvat_worker_export cvat_worker_annotation cvat_worker_webhooks cvat_worker_quality_reports cvat_worker_chunks cvat_worker_consensus cvat_ui traefik cvat_opa`
- **账号**：charles / {CVAT本地密码已抹除-见tools/cloud_env.local}（superuser）。
- **任务管理脚本**：`tools/cvat_setup_task.py`（create / upload_annot；API 登录-建任务-传数据-传标注全流程，版本坑：新版 API 无 /v1 前缀、annotation PUT 只收 LabeledData JSON、labels 是 url 引用需二次拉取）。
- **资源**：约 3.5GB 内存常驻；标注时建议关掉其他 Docker 负载。
- **数据安全**：标注库在 docker volume（cvat_db/cvat_data）；每完成一个 job 导出一次 zip 做备份（防容器状态丢失）。

---

## 11. 与门禁/文档体系的挂接

| 文档 | 挂接点 |
|---|---|
| `GATES_ACCEPTANCE.md` D3 | 本轮 T1 完成即 D3 收口的主路径（§8.1 G1 达标 = 证据） |
| `HANDOFF-ZCODE.md` §7.3 | 平台选型结论 = CVAT（推翻"倾向 Supervisely/Roboflow"的预判——开源版 Supervisely 无平台本体） |
| `annotation_spec.md` | 本手册是其 §5 HITL 流程与 §7 下一步#1（HITL 标定工具）的具体化；类目/词表/置信策略完全继承 |
| `DATA_CONTRACT.md` | I-2（禁止猜值）贯穿所有任务；T4 词表对齐 §6.2 |
| `REFERENCE_ASSETS.md` §1 | 四 zip 的启用时机与结论更新（本文档 §2） |

## 12. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版：CVAT 部署 + 137 帧预标注就位 + T1-T4 规范 + GoldenData 门限 | ZCode 会话 |
