# CVAT 骨骼标注体系全解析 —— 工具·原理·数据集

> **用途**:队友共享文档。讲清楚我们用什么工具做骨骼/球场标注、背后的技术原理、以及数据集从哪来到哪去。
> **生成**:2026-10-04 ｜ 依据:项目实测代码与部署记录(非转述,全部经过本机验证)
> **上游规范**:`docs/ANNOTATION_PLAYBOOK.md`(执行手册)· `docs/ANNOTATION_GUIDE.md`(球场标定)· `docs/SCENARIO_ANNOTATION_SPEC.md`(场景标签)

---

## 0. 一页速览(TL;DR)

| 问题 | 答案 |
|---|---|
| 骨骼标注什么 | **COCO-17 人体关键点**(鼻/眼/耳/肩/肘/腕/髋/膝/踝) |
| 谁来标 | 模型预标注(FTv3 YOLO11-pose / rtmlib)+ **人工审阅修正**(不是从零画) |
| 在哪标 | ①快速标注器 `https://buge.charlesliuzc.cloud/annot`(量产主战场)②云 CVAT `:8443`(精标辅助) |
| 球场怎么标 | **48 点体系**(官方 basketball-court-detection-2 映射表),人工只精标 15 点子集;边界=33 机位人工点选真值 |
| 数据从哪来 | 独行侠vs火箭 CCTV 全场回放(1080P/11750s),按时间窗抽帧(b1=3300-3600s, b2=0-300s…) |
| 标完去哪 | 黄金链路:审阅帧→`golden_harvest` 收割→`golden_retrain`(FTv3→FTv4 微调)→`golden_queue` 低置信队列→回到标注器 |
| 为什么这么设计 | 赛题要求"10.10 换视频即可跑"——整条链不依赖特定视频,换时间窗即可复制 |

---

## 1. 标注平台全景:双工具架构

我们**没有把鸡蛋放在一个篮子里**,两个平台分工明确(2026-10-04 用户六点裁定后的定型):

### 1.1 快速标注器(自研,主战场)——量产审阅

- **地址**:`https://buge.charlesliuzc.cloud/annot/?batch=b1&token=<见tools/deploy_token.txt>`
- **本质**:Flask 服务(`tools/fast_annotator.py`,容器 `nba-annotator:oss`,跑在腾讯云 1.14.209.83),图片走 OSS 预签名 302 直链
- **四模式**(2026-10-04 双模块重构):
  - **默认审阅模式**:帧自带"边界过滤后骨骼"→`Space` 过、`D` 删误标、`X` 框选补人(服务端对裁剪区跑 FTv3,17 点即刻出现)、`J` 标非比赛帧
  - **⚓锚点模式(A 键)**:右上自动弹 48 点参考图,左键放 P 序号十字,断点续放
  - **🔍R 审边界模式**:`→`=✓跳步进帧 / `F`=✗,可调步长(源视频 25fps=物理密度上限)
  - **✏T 战术图形模式**:拖拽画箭头(传球黄/跑动青/进攻红)、Shift+拖拽画色块——直接给可视化/解说层喂数
- **中文骨骼悬停**:17 点中文表(悬停→红圈+「左踝·#轨迹号」浮标);顺序=用户裁定的**自底向上**(踝→膝→髋→腕→肘→肩→眼→耳)
- **解说备注 NL 接口**:顶栏输入框回车随帧存,引力场景协议 `【引力】球员(球衣号) 位置/动作 吸引N名防守 → 受益人 获得空位 → 结果`
- **健壮性**:全局写锁+原子写(tmp+os.replace),并发压测 20/20 绿;首载 1.4s
- **教学三级触点**:登录首屏 30 秒引导层→任务名「📖先看手册」前缀→`/annot/guide` 完整图文手册

### 1.2 CVAT(开源平台,辅助精标)——球场点/投篮卡/边界四边形

- **地址**:`https://buge.charlesliuzc.cloud:8443/` ｜ 账号 `nba_admin`(密码在 `tools/cvat_pw.json`,已 gitignore);一键免密通道 `/annot/cvlogin?u=annotator01`(服务端代登种 Cookie 直达 jobs)
- **部署**:Docker Compose 9 容器(server/ui/db/redis-inmem/redis-ondisk/opa/utils/import/export/**chunks**——chunks worker 缺失会图片 429,这是实测坑),编排文件 `~/nba-deploy/cvat/cvat-compose.yml`
- **版本**:v2.77.0
- **现状任务**:
  | 任务 | 内容 | 规模 |
  |---|---|---|
  | task2 `court-kpt48-137frames` ⭐ | 球场 15 点修正+26 场景 tag | 137 帧 / 7 job |
  | task3 `S2-shot-cards` | 投篮事件卡(shot 10 属性+defender 3 属性) | 100 帧(25 事件×4 帧) |
  | task4 `S3-pose-17-137frames` | 骨骼修正(预标注+人工) | 137 帧 |
  | task10 绿色四边形边界 | 2500 帧×**预放绿框**(复活历史 court_poly 机制,四角拖拽即改) | 10 job 分 5 人 |
- **定位变迁**:原为主力,后因 2.77 版纯标注导出端点废弃(410,backup/export 是备份正道)等问题**降级为辅助**——骨骼量产完全走自研标注器

---

## 2. 骨骼标注原理

### 2.1 点表:COCO-17(代码实证 `tools/cvat_s3_pose.py:31`)

```python
COCO17 = ["nose", "left_eye", "right_eye", "left_ear", "right_ear",
          "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
          "left_wrist", "right_wrist", "left_hip", "right_hip",
          "left_knee", "right_knee", "left_ankle", "right_ankle"]
```

- **为什么是 COCO-17**:YOLO11-pose / rtmlib 的原生输出格式,预标注→训练零格式转换;`kpt_shape=[17,3]`(x, y, visibility)
- **可见性三态**:清晰→点中;遮挡但走向明确→推断位(outside=false);完全不可见→`Q` outside——**I-2 禁猜原则**(看不见就标看不见,禁止估)

### 2.2 骨骼系统:双引擎(代码逐行实证,2026-10-04 核对)

| 引擎 | 用在哪 | 代码证据 | 角色 |
|---|---|---|---|
| **YOLO11-pose(ultralytics)** | 量产预标注+标注器补人+重训 | `fastprep_pose.py:186` `from ultralytics import YOLO; YOLO(FTV3)` / `golden_retrain.py:36` / `fast_annotator.py:65` | **主线** |
| **rtmlib(RTMPose, onnxruntime)** | 137 帧精标任务预标注(CVAT task4) | `cvat_s3_pose.py:39-41` `from rtmlib import Body; Body(mode="balanced", device="cpu")` | 辅助(一次性) |
| CVAT skeleton 画布 | CVAT 平台上的点编辑 | 平台功能,点表自定义为 COCO-17 | 展示/编辑层,非推理 |

**主线的完整版本链**:
```
yolo11n-pose.pt (nano, COCO-17 预训练)                     ← 微调起点(args.yaml: model=yolo11n-pose.pt)
  └─ 自建 data.yaml 域内微调(100 epochs, imgsz 640)        ← _annot/runs/pose_finetune/
       ▼ = FTv3 = _annot/runs/pose_finetune/weights/best.pt
  ├─ fastprep_pose.py: b1/b2 批量预标注(17fps 密集帧)
  ├─ fast_annotator.py: X 补人模式(裁剪区推理)
  └─ golden_retrain.py: 审阅数据收割 → FTv3 热启动 30ep
       ▼ = FTv4(2026-10-04 二类数据集 686MB 一键包就绪: player 17,782 + referee 1,741)
```

**为什么双引擎**:rtmlib(RTMPose)走 onnxruntime 免 mmcv 依赖,适合当年 CPU 上跑 137 帧一次性预标注;量产线选 ultralytics YOLO11-pose 因为**预标注→人工审阅→重训是同一格式闭环**(kpt_shape [17,3]),标注数据可直接变成下一版模型——这是黄金链路成立的前提。

**未启用的候选**(评估过,存档于记忆):mmpose(P2 冻结,依赖链重)、COCO-WholeBody 133 点(仅参考——17 点够用于战术分析,133 点是手部精细场景的需求)、supervisely(定位是 SDK 非平台,留作格式转换兜底)。

### 2.3 预标注流水线(模型先画,人只修正)

```
源视频 1080P
  │ fastprep_extract.py b1 3300 3600        # 17fps 密集抽帧(300s→5100帧)
  ▼
fastprep_pose.py b1                          # FTv3(YOLO11n-pose 域内微调版)逐帧推理
  │  + B0 边界时间就近分配                    # 200帧/块断点续跑,后台离线
  ▼
边界过滤(见 §2.4) ──► 标注器/CVAT 上呈现"已过滤骨骼" ──► 人工 1-3 秒/帧审阅
```

- **FTv3 补人模式原理**:`X` 框选漏检者→服务端把裁剪区域单独跑一遍 FTv3(放大后检出率提升)→17 点即刻出现

### 2.4 边界过滤:把"场上的人"从"画面里的人"里筛出来(两阶段)

rtmlib 全场检测 7100 人,但画面里有观众/替补/裁判。`tools/cvat_s3_filter.py` 两级单应过滤:

1. **机位聚类**:转播机位长静态→近端底线四点像素构型相似(<0.05)聚簇,33 簇覆盖全场
2. **簇内池化 RANSAC**:模板空间 20px/ft、10px(=0.5ft)阈值、展布≥15ft → 逐帧最小二乘精化(双护栏)
3. **附加门**:身高门 110-340px(拦远处观众);0.6 界内深度+0.4 球衣颜色(灰衣裁判得分 0.05 挤出)
4. **人工真值兜底(2026-10-03 用户裁定)**:模型边界远端仍偏 20-40px(域偏移极限)→**B0 边界点选**=每机位簇 8 击画线(白油漆线上各点 2 点,画外角数学求交还原)→`cvat_boundary_apply.py` 传播到全部帧

### 2.5 数据格式:YOLO-pose 训练集

审阅完成的帧由 `golden_harvest.py` 收割成 ultralytics 原生格式:

```
golden_data/b1/
  images/train/*.jpg        # 审阅通过的帧
  labels/train/*.txt        # 每行: class x_center y_center w h kp1_x kp1_y kp1_v ... kp17_x kp17_y kp17_v(YOLO归一化)
  data.yaml                 # names + kpt_shape [17,3]
```

---

## 3. 球场关键点体系(48 点)

### 3.1 模型与官方映射表

- 检测模型:`court_kpt.pt`(数据集 **basketball-court-detection-2**,Ultralytics 宇宙的一个篮球场 48 关键点模型)
- **官方 48 点→世界坐标表**(关键情报,2026-10-03 从 GitHub `Ahmed-M0hamed/Basketball-Scoring-Analysis` 的 `visualizations/homography.py points_mapping` 找到):全场 50×94ft,如 p27=(0,0)、p29=(17,0)、p31=(47,0)=近端底线、p15/14/16=中线
- ⚠️ 教训:早期自制 keypoint_map.py v1 表**已证伪**("可信四点"实为全在近端底线的病态解)——复用必须用官方表

### 3.2 人工只精标 15 点(其余 33 点不管)

- **A 组 8 个 high 点**(放大 200% 点交点中心):罚球线左右 elbow(p29/p12)、禁区左右下角(p31/p14)、罚球线中点(p22)、三分左右 wing(p27/p38)、三分弧顶(p37)
- **B 组 7 个 mid 点**(看不清就 outside):禁区线中点(p30/p13)、FT 圆∩罚球线(p8/p34)、底角三分(p28/p39)、底线右端(p35)
- **用途**:人工 GT 重建单应 H → L2 标定层(球员像素坐标→英尺坐标→战术区域),这是"引力/空档/跑位"分析的几何底座

---

## 4. 数据集全景(从视频到训练集)

### 4.1 源视频(唯一主素材,赛题聚焦令)

`videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`(2.25GB / 11750s / HEVC / 25fps,CCTV-5 转播,DAL 110-104 HOU)

### 4.2 帧批次(量产)

| 批次 | 时间窗 | 帧数 | 内容 | 状态 |
|---|---|---|---|---|
| b1 | 3300-3600s | 7,500 | 第三节中段(密集攻防) | 审阅中 |
| b2 | 0-300s | 7,501 | 第一节开局(阵容齐整) | 审阅中 |
| b3+ | 按需 | — | 段位建议:3600-3900 接 b1/末节决胜 | 待排 |

一键流水线:`bash tools/run_batch.sh b2 0 300`(抽帧→pose→scp→OSS→清理→验证全自动,约 2-3h)

### 4.3 精标数据集(137 帧体系)

全场 565 帧(每 15s)→机位聚类 33 簇→**137 有效帧**(7≤人数≤14,避开 HOLDOUT 8490-8590/9600-9700 防泄漏)→三任务精标(球场点/事件卡/骨骼)

### 4.4 FTv4 训练数据集(二类,2026-10-04 就绪)

`_pack/ftv4_cls.tar.gz`(686MB 一键包,AutoDL 就绪):**player 17,782 + referee 1,741** 帧二类数据集(3D 脚点世界投影边界+Z 轴语义+裁判候选 cls+轨迹插值≤8 帧)——b1 审阅数据回笼后触发正式训练(连跑 6-8h 触发条件已成文)

### 4.5 HOLDOUT 纪律

8490-8590s / 9600-9700s 两窗**零触碰**(评测集),训练帧全部避开——G5 门限强制检查。

---

## 5. 黄金数据闭环(标注→训练→再标注)

```
云端审阅(fast_annotator) ──reviewed帧──▶ golden_harvest.py b1    # ≥50帧才值得训
                                              ▼
                                    golden_retrain.py golden_data/b1
                                    (FTv3热启动, 30epoch, 本地GPU, D:/anaconda3/python.exe)
                                              ▼
                                    golden_queue.py b1 --deploy
                                    (FTv4 给未审帧打分: 漏检帧>低置信帧>其余)
                                              ▼
                                    标注器刷新出现 ⚡队列N = 帧序已按优先级重排
```

**这是 LegoFlow 式"数据飞轮"的落地**:每审一轮→模型变强→下一轮把人的注意力导向模型最不确定的帧。冒烟已验证(19帧/175人/2epoch/queue.json 全绿)。

---

## 6. 质量门限(验收自动化)

| 门 | 检查 | 阈值 |
|---|---|---|
| G1 | 球场点重投影误差 | p50 ≤ 8px |
| G2 | 有效帧 | ≥80/137 |
| G3 | high 点覆盖 | 每帧 ≥6/8 |
| G5 | HOLDOUT 泄漏 | =0 |
| S-G1/2 | phase 覆盖 / 阵地帧战术 | 100%恰1个 / off_def 各≥1(95%) |
| S-G5 | 档位-数值互检 | 不一致率 ≤10%(回灌脚本双向校验) |
| S-G6 | tag 复标一致性 | 抽20帧 κ≥0.75 |

**三大标注原则**:①人标判别、机器算度量(人只做分类/档位,像素英尺角度管线算)②I-2 禁猜(看不见=outside/skip)③术语受限(枚举标签,对齐 tactics_glossary)。

---

## 7. 踩坑大全(队友必读,全是血泪)

| # | 坑 | 解法 |
|---|---|---|
| 1 | CVAT API 无 `/api/v1` 前缀 | 直接 `/api` |
| 2 | 标注 PUT 只收 LabeledData JSON(XML 415),label 要数值 id | 从 `/api/labels?task_id=` 二次拉取 |
| 3 | task 级 PUT 分发异常 | **逐 job PUT**(`/api/jobs/{id}/annotations`,绝对帧号) |
| 4 | **skeleton label 创建必须带 svg 模板**(48 个 circle 节点) | svg 空时前端 addSkeleton 崩溃,且 label 建后 svg 只读只能删任务重建 |
| 5 | 图片任务 ready 状态值 | 是 `annotation` 不是 `completed` |
| 6 | CVAT 2.77 纯标注导出端点已废(410) | 用 backup/export(含标注+图片);格式名"CVAT 1.1"无"for images" |
| 7 | 缺 chunks worker → 图片 429 | compose 必须含 `cvat_worker_chunks` |
| 8 | scp 目标路径 `\_` 产生字面反斜杠文件名,退出码 0 静默失败 | 统一 `${B}_img` 变量+预建目标目录 |
| 9 | 训练/推理 Python312 缺 matplotlib 链 | 一律 `D:/anaconda3/python.exe`(ultralytics 8.4.165+cu128) |
| 10 | 多标签页并发保存 labels.json 竞争 | 全局锁+原子写(已修复入工具) |
| 11 | 下划线容器名不能当 Host 头(Django 400) | 用连字符别名(cvat-server) |
| 12 | CVAT 卡 "waiting for migrations" | `docker exec cvat_server django-admin migrate` + migrateredis |

---

## 8. 快速上手(新队友 5 分钟)

1. **领任务**:打开 `https://buge.charlesliuzc.cloud/annot/?batch=b1&token=<deploy_token.txt>`(首次自动弹 30 秒引导;❓随时唤起)
2. **骨骼审阅**:`Space` 过正确帧 / 框选+`D` 删误标 / `X` 补漏人 / `J` 非比赛帧(正常 1-3 秒/帧)
3. **进球/关键回合**:顺手写引力备注(四要素协议,见 §1.1)
4. **CVAT 精标**(需球场点/边界任务时):走 `/annot/cvlogin?u=你的账号` 免密直达,按任务名里的「📖先看手册」链接先读规范
5. **有问题**:查 `docs/CVAT标注教学指引.html`(20 张截图的完整手册)/ `Handoff+对话记录.md` §9-§10

---

*本文档由主 Agent 依据项目代码、部署记录、记忆库与对话日志汇编(2026-10-04);素材源:`docs/ANNOTATION_PLAYBOOK.md`、`tools/cvat_s3_pose.py`、`tools/cvat_s3_filter.py`、CVAT 部署记忆(2026-10-02~04 实录)、审计 dumps。修正与补充请直接编辑并在变更记录留名。*
