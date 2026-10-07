# NBA Broadcast Code：AWS GPU 训练数据集完整规范与 YOLO/RF-DETR PK 执行方案

**日期**：2026-10-07
**状态**：AWS GPU 数据准备、训练、评测和完整链路执行规范
**目标**：确认数据是否齐全；不齐时按优先级扩充；冻结后用同一数据和同一下游链路公平 PK YOLO 与 RF-DETR。
**生产约束**：YOLO11-pose 继续作为可回滚主线；RF-DETR 和 YOLO26 先作为 challenger。

## 1. 执行结论

目前数据足以启动第一轮 player/referee detection 对照，但不足以宣称球员、裁判、球、篮筐、球场关键点、记分牌、姿态、脚点、跟踪、投影、WorldState、WindowRace 和解说链路已经完整齐套。

训练侧必须按以下顺序执行：

1. 统一任务级类别、COCO-17 和 NBA court27 合同；
2. 以视频/比赛为单位冻结 train/val/test/holdout，禁止相邻帧泄漏；
3. 为文件、标签、来源和许可证生成 SHA-256 manifest；
4. 在 ml.g5.xlarge/ml.g6.xlarge 上做数据审计和训练 smoke；
5. 用同一 frozen manifest、tracker、WorldState evaluator 比较 YOLO11、YOLO26、RF-DETR；
6. 只有通过端到端 Gate 的模型才进入比赛候选。

### 1.1 数据就绪判断

| 能力 | 当前判断 | 下一步 |
|---|---|---|
| player bbox/pose | 有历史 pose 集和目标域素材，可启动第一轮 | 重建 manifest，复核 COCO-17 和视频切分 |
| referee bbox/pose | 目标域、小目标、遮挡仍不足 | 优先扩充真实广播裁判人工真值 |
| ball bbox/track | 有 Roboflow 候选和历史训练包，合同未闭合 | 独立 ball 任务，补模糊/遮挡/false ball |
| hoop bbox | 无统一生产包 | 目标域关键帧人工标注，配合 court 验收 |
| court keypoint | 27 点候选和 legacy 48 点并存 | 固定 court27，提供 48→27 mapping |
| scoreboard/OCR | 有 ROI 观察，无统一训练 manifest | 建立 ROI、字符、节次、比分和 shot clock 数据 |
| identity/jersey | 有 roster/号码方向，无统一 crop manifest | 建立号码 crop、球队、球员、来源 |
| temporal event | 有规则原型，无完整事件金标 | 先标 6 类关键事件小金标 |
| clean holdout | Q4 段曾被检测级特征触碰 | 优先使用未触碰备选段并冻结 |

## 2. 当前资产与证据边界

当前资产记录来自 [数据资产审计](../../artifacts/audits/gate0/DATA_ASSETS_AUDIT.md)、[数据合同](../DATA_CONTRACT.md)、[统一标注规范](../../annotation_spec.md) 和现有训练脚本。历史 mAP、远端 GATEREPORT、旧权重和 AutoDL 结果均为 HISTORICAL/UNVERIFIED，AWS 必须重跑。

| 资产 | 已知记录 | 可用方式 | 主要缺口 |
|---|---|---|---|
| 官方 NBA 中国渠道素材 | 约 37 个视频、8 场比赛、多视角 | 目标域训练、验证、压力测试 | 授权、SHA、比赛 ID、机位需入 manifest |
| 目标域主素材 | 独行侠 vs 火箭 1080P 全场约 11,750 秒 | 按比赛时间段切片 | 含赛前、赛后和新闻插播 |
| 抽帧池 | _corpus 约 10,818 张 | 标注和 hard case 池 | 必须保留源视频/timestamp |
| pose/FTv4 | 早期约 1,280/270；历史 FTv4 约 1,899/362 | YOLO11-pose warm start | 版本、visibility、域泄漏待核验 |
| spatial | H_wld2px、spatial.jsonl、court_kpt.pt、minimap | 几何回归和 court 候选 | legacy48 与新 27 点混用 |
| 球候选 | basketball-player-detection-2/opencv_abu，历史约 14,985 图像 | 独立 ball warm start | 版本、许可证、目标域比例待核验 |
| tracks | _annot/work/tracks.jsonl，2Hz，含 kpts17 | 辅助回归 | track_id 仅在镜头段内有效 |
| holdout | Q4 9600–9700 秒，备选 8490–8590 秒 | Final acceptance | 前一段有检测级触碰记录 |

证据标签：EXISTING 表示当前仓库可定位；HISTORICAL/UNVERIFIED 表示未在当前 AWS 重跑；PROPOSED 表示本文建议。

## 3. 任务拆分与类别合同

一个 canonical Annotation JSON 作为事实源，再导出独立任务。不得把只有 bbox 的样本当 pose，也不得把球/篮筐写进 players。

### 3.1 person_pose

类别固定为：0 player、1 referee、2 audience。关键点固定 COCO-17：鼻、双眼、双耳、双肩、双肘、双腕、双髋、双膝、双踝。visibility 使用 0=无监督、1=不可见、2=可见。不可见点不填 bbox 中心或上一帧；双脚缺失时 footpoint 为 null 或低置信。

### 3.2 object_detection

类别固定为：0 player、1 referee、2 ball、3 hoop、4 audience。ball_detection、hoop_detection 和 scoreboard_roi 仍使用独立单类任务。类别 ID 只在任务内部有效，下游统一使用 entity_type。

### 3.3 ball、hoop、scoreboard

每个对象记录 bbox、center、visibility、occlusion/motion blur、size_bin、source 和 review_status。空中球 z_state 只能是 unknown；unknown 时不生成可信地面轨迹。篮筐增加 rim_center、backboard_bbox 和 camera_view。记分牌记录 ROI、两队、比分、节次、game_clock、shot_clock、字符置信度和 source；缺失写 null。

### 3.4 court27

生产 schema 固定为 nba_court27_v1，对应 [tools/court_v2/kpt_spec.py](../../tools/court_v2/kpt_spec.py) 的 27 个语义点。legacy_w48 只能通过 old_w48_idx 映射到 27 点；没有 schema/version 的“48 points”样本 quarantine。至少 4 个不共线、人工核验的点才允许计算 H；转场、回放、近景和遮挡期间 homography_valid=false。

### 3.5 identity、tracking、events

身份记录 track_ref、team_candidate、jersey crop、number、player candidates、confidence、source 和 valid_interval。track ID 只在 seg 内可信，不能跨镜头硬接。第一版事件金标包括 possession_change、catch、pass、drive、screen、shot、make/miss、rebound、closeout/switch，带起止时间、actors、evidence 和 future_isolation。

## 4. 数据规模与扩充

以下数量是 PROPOSED 最低目标，不能当作当前已有数量：

| 任务 | train | val | clean holdout | 关注难例 |
|---|---:|---:|---:|---|
| player bbox/pose | ≥10,000 人次、≥2,000 帧 | ≥1,500、≥300 帧 | ≥500、≥100 帧 | 全景、半场、变焦、遮挡 |
| referee bbox | ≥3,000 框、≥600 帧 | ≥500、≥100 帧 | ≥200、≥40 帧 | 远景、小目标、服装、遮挡 |
| ball bbox | ≥5,000 框、≥1,000 帧 | ≥800、≥160 帧 | ≥300、≥60 帧 | tiny、模糊、遮挡、出画 |
| hoop bbox | ≥2,000 框、≥400 帧 | ≥300、≥60 帧 | ≥120、≥24 帧 | 两端篮筐、广告干扰 |
| court27 | ≥1,000 帧 | ≥200 帧 | ≥100 帧 | 局部可见、共线、重投影 |
| scoreboard/OCR | ≥1,000 ROI | ≥200 ROI | ≥100 ROI | 数字、队名、节次、无牌 |
| jersey identity | ≥5,000 crop | ≥1,000 crop | ≥500 crop | 两队、替补、裁判、遮挡 |
| event gold | ≥300 回合 | ≥60 回合 | ≥60 回合 | 起止时间、actors、future isolation |

扩充优先级：

1. P0：官方授权 NBA 目标域、主素材 Q1–Q4、真实裁判/球/篮筐难例、干净 holdout；
2. P1：Roboflow player/referee/ball/jersey 补充数据，记录版本、下载日期、许可证和 URL；
3. P2：球/篮筐/记分牌合成与压缩/模糊/亮度增强，仅作 warm start 和压力测试；
4. 480p 腾讯/自媒体只进入 stress_external，不进入目标域训练或验收；
5. COCO/通用姿态只作 warm start，不替代篮球广播骨骼数据；
6. SportsMOT/SoccerNet 只用于 tracker 代码回归，不代表 NBA detector accuracy。

队友骨骼数据必须重新核验 COCO-17 顺序、visibility、player/referee 覆盖和授权。RF-DETR Plus checkpoint 的 PML 1.0 需要按具体权重确认，不能以仓库 Apache-2.0 代替权重许可。

## 5. 冻结 split

推荐使用：

~~~text
TRAIN-A   t≈3880–3960：已有人工/姿态/几何种子
TRAIN-B   t≈3400–3500：新增目标域标注
VAL       其他比赛段，按 video/game 分组
HOLDOUT-A t≈9600–9700：历史检测级触碰，使用需披露
HOLDOUT-B t≈8490–8590：干净备选，优先 Final Acceptance
STRESS    480p/自媒体/跨域素材，单独统计
~~~

同一比赛只能按不相邻时间段切分，至少留 30 秒间隔；不得随机拆相邻帧。调参只看 train/val，holdout 冻结后只跑一次。

split_manifest 必须记录 source_groups、video/game、时间范围、min_gap_seconds、holdout_locked_at、touched_history 和 SHA。holdout 一旦 FROZEN，不得被训练、调参或修标脚本写入。

## 6. S3 数据包与 manifest

~~~text
s3://<bucket>/datasets/nba_cv/v1/
  source/videos_manifest.jsonl
  source/media_sha256.txt
  source/licenses/
  canonical/annotations.jsonl
  canonical/schema/annotation.schema.json
  canonical/schema/keypoint_schema.json
  person_pose/images/{train,val,test,holdout}/
  person_pose/labels/{train,val,test,holdout}/
  person_pose/data.yaml
  person_pose/class_map.json
  person_pose/dataset_manifest.json
  object_detection/
  ball_detection/
  court_keypoints/
  scoreboard_ocr/
  identity/
  tracking/
  events/
  eval/golden_frames_manifest.jsonl
  eval/frozen_holdout_manifest.jsonl
  eval/expected_worldstate.jsonl
  eval/evaluator_config.json
  manifests/dataset_manifest.json
  manifests/split_manifest.json
  manifests/dependency_lock.json
  manifests/sha256sum.txt
~~~

顶层 manifest 最低字段：dataset_id、schema_version、git_sha、source_groups、tasks、split_manifest_uri、文件 count/bytes/SHA、每类/每 split 标签统计、licenses_uri、holdout_locked、readiness。

文件级 manifest 最低字段：URI、source_video_id、source_t_seconds、frame_index、split、宽高、image SHA、label URI/SHA、source license、annotation_status、camera_type、hard_case。

## 7. 数据就绪 Gate

训练前必须检查：

- image/label 一一对应，图片可解码，bbox 无非法值；
- keypoint 数量、顺序、visibility 和 schema 一致；
- 无空 label、NaN、未知类别、重复 frame ID；
- manifest count、bytes、SHA 与 S3 对象一致；
- 相邻帧不跨 split，同一 holdout 不在 train/val；
- 100% 文件有 source、license、SHA、timestamp；
- referee、ball、hoop 都有 tiny/small/medium 验证样本；
- court27 mapping、H/reprojection 误差报告齐全；
- scoreboard、identity、track、event 的 null/unknown 语义通过；
- holdout 在 training container IAM 中不可写。

状态只允许 DRAFT → AUDITED → FROZEN → RELEASED。输出 per-class、per-split、目标尺寸、遮挡、关键点可见性、camera_type、team/referee、重复 hash 和 source_video 统计。

## 8. SageMaker GPU 计划

| 资源 | 用途 |
|---|---|
| ml.g5.xlarge | YOLO11 baseline 或 RF-DETR detection |
| ml.g6.xlarge | YOLO26 或 RF-DETR challenger |
| Studio g5.16xl | 导出、profiling、golden frame 调试 |
| G5/G6 endpoint | 固定版本推理和延迟回归 |
| GPU Processing/Transform | 不假定可用；配额为 0 时使用 Training Job |
| EC2 GPU | 不使用 |

每个 Training Job 保存 job_name、model_family、git_sha、dataset_manifest_sha、split_manifest_sha、instance_type、image_digest、Python/Torch、input_size、seed、epochs、batch、precision、output_uri、model_sha。

训练顺序：

~~~text
T0 数据审计和 golden frame smoke
T1 YOLO11-pose baseline（G5）
T2 RF-DETR detection（G6）
T3 YOLO26 detection/pose（按配额排队）
T4 RF-DETR keypoint preview（T2 通过后）
T5 ONNX/TensorRT 导出和 PT/ONNX/TRT parity
T6 同一 golden/holdout 推理
T7 同一 tracker + footpoint + court projection
T8 WorldState/WindowRace/可视化回归
T9 PK 报告和候选冻结
~~~

## 9. 公平 PK

| 编号 | 模型 | tracker | 目的 |
|---|---|---|---|
| A0 | YOLO11-pose | 当前显式 ByteTrack | 生产基线 |
| A1 | YOLO26-pose，若真实可用 | 当前 ByteTrack | 姿态/轨迹 challenger |
| A2 | RF-DETR detection | 当前 ByteTrack | detector 增益 |
| A3 | RF-DETR detection | Roboflow ByteTrack | 区分 tracker 影响 |
| A4 | RF-DETR detection | OC-SORT/BoT-SORT | 遮挡和镜头变化 |
| A5 | RF-DETR keypoint preview | 同一 tracker | 姿态合同和下游可行性 |

固定：同一 manifest、视频级 split、采样帧、分辨率、增强预算、epoch、seed、val 阈值搜索、tracker、脚点、投影、WorldState、ClaimGate、硬件和 evaluator。

指标：

- 检测：player/referee/ball/hoop precision、recall、AP50、AP50:95、混淆、tiny/small/medium 分层；
- 姿态：COCO-17 AP/PCK、ankle/hip/knee pixel error、footpoint coverage、缺点率；
- 跟踪：HOTA、IDF1、MOTA、ID switches、fragmentation、track age、segment reset；
- 几何：court27 pixel error、homography reprojection error、projection_valid coverage；
- 产品：WorldState completeness、WindowRace accuracy/abstain/high-confidence error、space-control human agreement、event recall、false narration；
- 部署：PyTorch/ONNX/TRT p50/p95、G5/G6 warm/cold latency、显存、丢帧和 48s 完成时间。

只有 recall、混淆、小目标、轨迹、脚点、投影、WindowRace、延迟、导出一致性、许可证和回滚均不差于 YOLO11，模型才进入比赛候选。

## 10. 完整链路

~~~text
InputManifest
→ fixed frame sampler
→ YOLO11/YOLO26/RF-DETR adapter
→ NormalizedDetection
→ ByteTrack/OC-SORT/BoT-SORT
→ COCO-17 pose + footpoint
→ ball/hoop/court27
→ homography and projection_valid
→ unique WorldStateBuilder
→ event/WindowRace
→ renderer and ClaimGate
→ RunBundle
~~~

baseline smoke 命令：

~~~text
python cv/scripts/run_pipeline.py --video VIDEO --model YOLO11_WEIGHT --profile holdout --imgsz 960 --stride 1 --device cuda:0 --tracker bytetrack.yaml --out artifacts/runs/RUN_ID
~~~

历史 tools/court_v2/06_train.sh 和 tools/court_v2/_ball_train.sh 使用 AutoDL 路径，迁移到 SageMaker 时改为 /opt/ml/input/data/...、/opt/ml/model，并上传 S3。

必须产出 input_manifest、dataset_manifest、split_manifest、model_manifest、tracks.jsonl、worldstate.jsonl、events.jsonl、visual_spec、metrics、per_class_metrics、inference_benchmark、qa_report、release_manifest 和 sha256sum。

## 11. 数据缺口工单

| 缺口 | 扩充动作 | 完成标志 |
|---|---|---|
| referee 少/失衡 | 官方目标域远景、遮挡、不同位置人工框 | 3,000 目标域框且可分层评估 |
| ball 少 | 目标域抽帧，补模糊/遮挡/false ball | 5,000 框，tiny/small holdout |
| hoop 少 | 两端篮筐关键帧，篮板/广告牌负样本 | 2,000 框，镜头齐全 |
| court schema 混乱 | court27 唯一生产 schema，补 mapping | 27 点和 H 报告齐全 |
| scoreboard 缺 | 采集不同节次/比分/无牌 ROI | 1,000 ROI + 字符审核 |
| identity 缺 | roster + 号码 crop + 人工身份区间 | 关键球员和裁判可追溯 |
| event 缺 | 60–300 回合人工起止和 actors | event gold 可重放 |
| hard negative 缺 | 观众、教练、广告牌、字幕和场边球 | confusion matrix 可分层 |
| license 缺 | 补来源条款、项目版本、权重许可 | 100% 有 license_ref |

## 12. 交付顺序与 AWS 回传清单

Day 0 数据审计：源文件、权重、SHA、license、类别、COCO-17、court27、split，输出 D0–D3。
Day 1 目标域补标：referee、ball、hoop、scoreboard、hard negative 和队友骨骼复核，输出 D4–D7。
Day 2 baseline：G5 训练 YOLO11，100–300 golden frames 跑完整 adapter/tracker/WorldState。
Day 3 challenger：G6 训练 RF-DETR，另一 Training Job 排队 YOLO26，完成导出 parity。
Day 4 PK：同 tracker、投影、WorldState、WindowRace 跑短片和冻结 holdout，冻结一条主线。

训练侧必须回传：

~~~text
[ ] S3 bucket/prefix
[ ] dataset_manifest URI + SHA256
[ ] split_manifest URI + SHA256
[ ] 每个 task 的文件数、字节数、实例数
[ ] 每个 class 的 train/val/test/holdout 统计
[ ] COCO-17/keypoint_schema 抽检
[ ] court27/legacy48 mapping 和 H/reprojection
[ ] referee/ball/hoop tiny-small-medium 分布
[ ] scoreboard/identity/event 是否存在
[ ] 来源许可证和授权引用
[ ] container image digest
[ ] SageMaker job name、实例类型、region=us-east-1
[ ] YOLO11、YOLO26、RF-DETR 输出 URI
[ ] PT/ONNX/TRT parity
[ ] 端到端 run_id、WorldState、render、ClaimGate
[ ] 失败样本和 remaining_gap
~~~

最终路线：

~~~text
审计 → 补齐目标域真值 → 冻结 manifest/holdout
→ YOLO11 baseline → RF-DETR detection → YOLO26
→ 可选 RF-DETR keypoint → 同 tracker/WorldState/WindowRace PK
→ 通过 Gate 的模型候选冻结
~~~

关联文件：[annotation_spec.md](../../annotation_spec.md)、[DATA_CONTRACT.md](../DATA_CONTRACT.md)、[WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md](../WORLDSTATE_INTEGRATION_GAPS_AND_GATES.md)、[数据资产审计](../../artifacts/audits/gate0/DATA_ASSETS_AUDIT.md)、[RF-DETR 评审](2026-10-07-RF-DETR与YOLO篮球视觉架构评审.md)。

