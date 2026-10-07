# NBA Broadcast Code：RF-DETR 与 YOLO 篮球视觉架构评审

**日期**：2026-10-07  
**状态**：方案评审，尚未授权切换比赛生产模型  
**适用范围**：球员、裁判、篮球、篮筐、球场关键点、姿态、跟踪、脚点、2D 投影、空间控制和 WindowRace 视觉链路  
**结论等级**：可立即做 challenger 实验；暂不直接替换 YOLO11-pose

## 1. 先给结论

当前项目不应因为 RF-DETR 在 COCO 或 T4 上的公开数字较好，就把 `YOLO11-pose → ByteTrack → WorldState` 整体切换为 RF-DETR。更稳妥且更容易在比赛中得分的方案是：

```text
生产主线（保持可回滚）
YOLO11-pose → 现有 ByteTrack → kpts17/footpoint → court projection → WorldState

独立 challenger
RF-DETR detection（player/referee/ball/hoop/court）
RF-DETR keypoint preview（仅在完成 schema、遮挡和 G5/G6 验证后启用）

可吸收的 Roboflow 工程
supervision.Detections 统一中间表示
Roboflow trackers 的 detector-agnostic 跟踪器
sports 中球、队伍、球场几何模块解耦和 radar/homography 可视化
```

RF-DETR 最适合先解决“检测器 challenger”问题，尤其是球员、裁判、篮球、篮筐和球场关键点的 bbox/instance detection。它的 keypoint 能力目前是 preview/early-access 形态，不能直接当作已经等价于 YOLO11-pose 的稳定生产姿态模型。最终切换必须由 NBA 广播域验证、下游 WorldState 回归、轨迹稳定性、窗口评分和 SageMaker 实测共同决定。

这不是对 RF-DETR 的否定，而是把它放在可度量的架构边界内：先替换单个感知组件，保留相同的数据合同、tracker、脚点算法、投影和事实门控；只有当 RF-DETR 在真实目标域端到端占优时，才升级为比赛候选主线。

## 2. 证据边界与审计版本

本评审审计了以下公开仓库的代码、README、文档和 notebook。版本号是本次审计时读取到的提交，不代表之后仓库不会变化。

| 仓库 | 审计提交 | 许可证/注意事项 | 对本项目的可用部分 |
|---|---|---|---|
| [roboflow/rf-detr](https://github.com/roboflow/rf-detr) | `179f0df` | 基础开源包及 Apache-designated 模型为 Apache-2.0；Plus 模型/组件可能为 PML 1.0，必须按具体权重核对 | detection、instance segmentation、preview keypoints、模型导出 |
| [roboflow/trackers](https://github.com/roboflow/trackers) | `e38b17a` | Apache-2.0 | ByteTrack、OC-SORT、BoT-SORT、McByte 等 detector-agnostic tracker |
| [roboflow/sports](https://github.com/roboflow/sports) | `42c80c0` | Apache-2.0 | 球、队伍分类、ViewTransformer、homography、radar/tactical view 的模块拆分 |
| [roboflow/notebooks](https://github.com/roboflow/notebooks) | `9b1a04f` | notebook 中的依赖和远程服务要逐项核验 | 篮球检测/跟踪/识别、投篮、三秒区、RF-DETR 和 tracker 实验方法 |

### 2.1 哪些是已确认事实

- RF-DETR 是 Roboflow 的实时 DETR 架构，采用 DINOv2 系列 backbone；Atto/Femto/Pico 使用 PE-Core-T 方向的轻量 backbone。
- 论文重点是面向实时检测器的 weight-sharing NAS，而不是一个只改变训练脚本名称的 YOLO 变体。
- 公开仓库包含 detection、instance segmentation 和 keypoint detection 能力；keypoint 文档明确仍属于 preview/early-access 路径。
- RF-DETR keypoint 输出为 `supervision.KeyPoints`，含 `xy`、关键点置信度、检测置信度、`class_id` 和附加数据；它不能直接假设与当前 `kpts17` 数组语义完全一致。
- `trackers` 通过统一的 `supervision.Detections` 接收检测结果，不负责姿态、球权、球队语义、篮筐几何或 WorldState。
- `sports` 主要是足球参考实现。仓库列出了篮球数据集和 notebook，但没有可直接当作 NBA 球场真值的完整 hoop/court schema。
- notebook 是实验和教学材料，部分流程依赖远程模型、API key、外部视频或 Roboflow inference 服务，不等于本项目的生产 API。

### 2.2 哪些不能直接当作本项目结论

- RF-DETR README 的 COCO/RF100-VL 指标和 NVIDIA T4 TensorRT FP16 batch 1 延迟，不能直接等同于广播篮球视频、SageMaker G5/G6 和本项目的 48 秒比赛片段。
- 足球场关键点、球场尺度、队伍颜色和球追踪参数不能直接复制到 NBA 半场/全场配置。
- RF-DETR keypoint preview 的 COCO 指标不能证明裁判小目标、遮挡球员、广播变焦和脚点定位已经达到 YOLO11-pose 的水平。
- 官方宣传中的 FPS、参数量或“NMS-free”不能单独决定生产替换；本项目最终评分依赖事实准确、可视化、解说和空间控制的完整链路。

## 3. 当前项目基线与迁移约束

本节把证据分成三类，避免把旧报告或远端指标写成当前 checkout 已验证结果：

| 标签 | 含义 |
|---|---|
| `EXISTING` | 当前仓库代码或当前依赖中可以直接定位、复现的事实 |
| `HISTORICAL/UNVERIFIED` | 旧 GATEREPORT、远端权重或历史 benchmark，当前未重跑 |
| `PROPOSED` | 本文建议新增的适配器、实验或验收门槛 |

当前审计还发现几个会影响“直接替换”判断的事实：

- `EXISTING`：`parse_track_results` 目前稳定输出的是 `id/bbox/conf/kpts17`，没有把 `class_id/class_name/entity_type` 传给下游。
- `EXISTING`：当前 `FrameRecord` 的 `players` 字段和部分 pipeline 逻辑会把检测对象按 player 处理；球、篮筐、裁判和球场关键点还没有在同一条生产合同中闭合。
- `EXISTING`：`WorldState` 已有 `BallState`、球场坐标和 unknown 语义，但从当前 CV 输出到这些字段的完整闭环仍需逐项验证；不能把 schema 中存在字段当成视觉能力已实现。
- `HISTORICAL/UNVERIFIED`：仓库中出现的历史 referee/ball/court 指标、远端 GATEREPORT 和旧 benchmark 未在当前 checkout 用冻结数据重跑，不能用来证明 RF-DETR 或 YOLO11 当前优劣。
- `HISTORICAL/UNVERIFIED`：当前 checkout 没有可供本评审直接调用的完整 RF-DETR pose 依赖、NBA 权重和可重复推理产物；本次没有训练、跑视频或部署。
- `PROPOSED`：RF-DETR 必须先经过 canonical Observation adapter，把类别、实体类型和关键点合同补齐，再连接现有 tracker/WorldState。

当前仓库已经有一条可回归的下游链路：

```text
视频帧
  → cv/rtchain/perception/tracker.py
  → Ultralytics YOLO11-pose + 显式 bytetrack.yaml
  → tracks.jsonl（id/bbox/conf/kpts17）
  → footpoint / court projection
  → world_model/state_builder.py
  → FrameState / spatial control / WindowRace / ClaimGate / renderer / 解说
```

关键接口位于：

- [`cv/rtchain/perception/tracker.py`](../../cv/rtchain/perception/tracker.py)：当前 Ultralytics 检测、姿态和跟踪适配器；
- [`cv/rtchain/contracts.py`](../../cv/rtchain/contracts.py)：`tracks.jsonl` 的 `players[id,bbox,conf,kpts17]` 合同；
- [`world_model/schema.py`](../../world_model/schema.py)：`FrameState`、`PlayerState`、`PoseLite`、球场系坐标和事实来源；
- [`docs/WORLD_STATE_SCHEMA.md`](../../docs/WORLD_STATE_SCHEMA.md)：单一事实源和 `derived/proxy/illustrative` 语义纪律。

因此 RF-DETR 的迁移问题不是“能否调用 `predict`”，而是以下合同是否成立：

1. 画面系 bbox 坐标是否统一为 `[x1,y1,x2,y2]`；
2. 类别是否能区分 `player`、`referee`、`ball`、`hoop`、`court_keypoint` 和 hard negative；
3. 关键点是否确实是相同的 COCO-17 或队友定义的 schema；
4. 关键点 confidence、visibility、缺失点和背景槽位是否有明确映射；
5. tracker 能否得到稳定的 `track_id`；
6. footpoint 和单应投影是否使用同一坐标系；
7. 当检测不可靠时，`WorldState` 是否写入 `null`/`unknown`，而不是让 Agent 猜测；
8. 所有模型的推理版本、权重 hash、图像尺寸、阈值和硬件是否进入 `meta.json`。

## 4. RF-DETR 的技术判断

### 4.1 为什么它值得做 challenger

RF-DETR 的核心价值不是“名字比 YOLO 新”，而是它在检测任务上具有几项可能与广播篮球相符的特点：

- **DETR set prediction**：通过集合预测表达目标，减少传统 NMS 依赖，理论上有利于相互遮挡、相邻球员和重复框处理；但实际误报、漏报和导出行为仍需在目标域验证。
- **DINOv2 backbone**：更强的视觉表征可能改善球衣、人体轮廓和场边背景的区分，尤其适合把 `player/referee/audience` 作为独立类别训练；实际效果取决于广播域微调数据，不应直接由通用预训练推断。
- **Weight-sharing NAS**：官方架构通过搜索实时检测的结构/速度折中，可以为端点额度有限的场景提供多个尺寸候选；必须在 G5/G6 上以墙钟、显存和端到端吞吐验证。
- **统一导出路径**：官方支持 ONNX、TensorRT、TFLite、CoreML、ExecuTorch、OpenVINO 等方向，便于把训练权重与 SageMaker endpoint 绑定；导出后的算子兼容和数值一致性必须单独验收。
- **关键点预览能力**：能够尝试把检测和姿态统一到 RF-DETR 体系中，适合做第二阶段研究；但 preview status、COCO-17 适配、可见性和遮挡稳定性决定了它暂时不能替换既有 pose 主线。

### 4.2 对篮球目标的适配性

| 目标 | RF-DETR 适配判断 | 训练建议 |
|---|---|---|
| 球员 | 适合作为 detection challenger | `player` 单类或与 `referee` 分类的联合检测；使用广播视角、遮挡和变焦 hard case |
| 裁判 | 值得重点测试 | 单列 `referee`，不要从 `player` 结果后处理猜裁判；评估远处小目标召回和误识别 |
| 篮球 | 可试，但不能只看 mAP | 单独 ball detector/threshold；优先保召回，再用时序和轨迹过滤闪烁 |
| 篮筐 | 可试 | 单独 `hoop` 类；配合球场关键点和镜头类型判断，避免把广告牌/篮板误报成篮筐 |
| 球场关键点 | 适合作为独立模型 | 训练 NBA court schema；足球 pitch keypoint 配置只能作为代码结构参考 |
| 人体姿态 | preview，风险高 | 先做 golden frames 和遮挡分层评测，再决定是否替换 YOLO11-pose |
| 记分牌/OCR | RF-DETR 不是 OCR 方案 | 用 scoreboard ROI 检测 + OCR/规则融合；RF-DETR 只负责 ROI 或元素检测 |

### 4.3 RF-DETR keypoint 的硬约束

当前下游期望的是：

```json
{
  "kpts17": [[x, y, confidence], "...共17点..."],
  "bbox": [x1, y1, x2, y2]
}
```

而 RF-DETR preview 的公开接口返回 `supervision.KeyPoints` 对象。接入前必须完成：

- keypoint 顺序映射：鼻子、眼睛、耳朵、肩、肘、腕、髋、膝、踝是否与 COCO-17 一致；
- visibility 语义映射：不可见、未标注、低置信度不能被默认为可见点；
- 坐标与 bbox 的缩放还原：letterbox、裁剪、batch 输出都要回到原始帧像素坐标；
- `class_id` 和 `class_name` 映射：不能把 `referee` 的类别写成 `player`；
- 缺点策略：脚踝缺失时不得生成高置信脚点，脚点应进入 `null`/低置信状态；
- 与 YOLO11 的同帧对比：同一帧、同一 bbox、同一关键点 schema、同一后处理阈值；
- ONNX/TensorRT parity：关键点坐标偏移、confidence 变化和输出排序必须有容差测试。

## 5. YOLO11、YOLO26、RF-DETR 的选择建议

| 维度 | YOLO11-pose | YOLO26（候选） | RF-DETR detection | RF-DETR keypoint preview |
|---|---|---|---|---|
| 当前仓库接入 | 已接入并有 `kpts17` 合同 | 需确认当前 Ultralytics 版本和权重 | 需新增 adapter | 需新增 adapter 和 schema 转换 |
| 姿态 | 当前主线能力 | 若版本提供 pose 才能公平对比 | 不承担姿态 | 有 preview，生产成熟度待证 |
| 检测 | 可复用 | 可做 detection/pose A/B | 检测候选强 | 依赖 preview keypoint 输出 |
| 跟踪 | 显式 ByteTrack | 需要验证输出兼容 | 通过统一 `Detections` 接入 | 同左 |
| 小目标球/裁判 | 需目标域调参 | 需目标域调参 | 可能受益于表征，但无目标域实证 | 姿态小目标风险更高 |
| 导出 | 当前路径已验证 | 需确认导出算子 | 支持多种导出，但需 SageMaker 实测 | 同左，preview 风险更高 |
| 许可 | 按当前 Ultralytics/权重核对 | 按实际权重核对 | Apache 或 PML 按模型核对 | preview/具体权重必须核对 |
| 现在的定位 | 生产基线 | 冻结 A/B challenger | detection challenger | 第二阶段研究 challenger |

YOLO26 的实验仍应保留，但要和 RF-DETR 使用同一个“模型适配器—tracker—WorldState”接口。若当前 Ultralytics 版本没有可用的 YOLO26 pose 权重或训练任务，就只能做 detection 对照，不能把 detection 结果标成姿态替代品。

## 6. 借鉴 Roboflow 的地方与边界

### 6.1 应借鉴：统一中间表示

Roboflow 生态普遍把检测结果归一到 `supervision.Detections`。本项目可以吸收这一思想，但不应把外部类直接扩散到所有业务代码。建议新增内部合同：

```python
@dataclass
class NormalizedDetection:
    frame_id: int
    xyxy: tuple[float, float, float, float]
    confidence: float
    class_id: int
    class_name: str
    model_family: str       # yolo11 | yolo26 | rf_detr
    source: str             # bbox | keypoint | court | ball
    keypoints: list[list[float]] | None = None
    keypoint_schema: str | None = None
    uncertainty: dict | None = None
```

所有模型先转换为该合同，再进入 tracker 和后处理。这样可以做到：

- 同一份 tracker 代码比较不同检测器；
- 同一份脚点、球场投影和 WindowRace 计算比较不同模型；
- `model_family`、权重 hash 和 schema 写入运行元数据；
- 不让 `supervision` 或 Ultralytics 类型泄漏到 `WorldState`。

### 6.2 应借鉴：模块解耦

参考 `sports` 的结构，把篮球视觉拆成独立的服务/模块：

```text
PersonDetector       player/referee/audience bbox
PoseEstimator        COCO-17 或队友骨骼 schema
BallDetector         球 bbox + 时序轨迹
HoopDetector         篮筐 bbox/keypoint
CourtKeypointModel   NBA 球场关键点
ScoreboardReader     ROI + OCR + 时钟规则
PlayerTracker        ByteTrack/OC-SORT/BoT-SORT/McByte
TeamClassifier       球衣颜色/号码/官方 roster 对齐
ViewTransformer      图像系 → 球场系
WorldStateBuilder    只写合同允许的事实和 derived 字段
```

每个模块都可单独做 golden-frame 评测；任一模块失败时，下游应保留 `unknown` 或 `null`，而不是用 LLM 补齐视觉事实。

### 6.3 应借鉴：球场几何与 radar 视图

`ViewTransformer`、球场关键点和 radar/tactical view 的思想非常适合 NBA，但要重新定义：

- NBA 篮球场全场/半场的真实尺寸和关键点 schema；
- 摄像机镜头类型与镜头切换的有效性；
- 脚点优先于 bbox 中心点；
- 单应矩阵置信度、重投影误差和有效覆盖率；
- 转场、回放、近景和遮挡期间的 `projection_valid=false`。

输出的 2D 轨迹、空间控制和 Gravity 只能标注为 `derived`/`proxy`；它不是多摄像头真实三维追踪。

### 6.4 应借鉴：tracker 可替换性

`roboflow/trackers` 的接口适合做离线 A/B：

```python
tracks = tracker.update(detections, frame=frame)
```

推荐顺序：

1. 现有显式 ByteTrack 作为基线；
2. 使用统一 `Detections` 重跑 Roboflow ByteTrack，确认实现差异；
3. 在遮挡和镜头抖动片段比较 OC-SORT、BoT-SORT；
4. 若需要再评估 McByte/CBIoU；
5. 只把通过 track continuity、ID switch、footpoint coverage 的实现送入完整 48 秒回放。

tracker 不能解决检测器漏检、姿态错误、球队识别或空间模型错误；不能因为换了 tracker 就宣称 RF-DETR 已经适合 NBA。

### 6.5 不应直接复制

- 足球 `pitch configuration`、球场点位、尺度和越位/三秒区逻辑；
- 足球队伍颜色分类阈值；
- 足球小球轨迹模型和摄像机假设；
- notebook 中依赖 Roboflow 云端 API 的调用方式；
- 远程 checkpoint、示例视频和自动下载脚本作为比赛日唯一依赖。

## 7. 推荐目标架构

```mermaid
flowchart LR
  A[视频帧/48秒片段] --> B[模型适配器]
  B --> B1[YOLO11-pose 基线]
  B --> B2[YOLO26 challenger]
  B --> B3[RF-DETR detection]
  B --> B4[RF-DETR keypoint preview]
  B1 --> C[NormalizedDetection]
  B2 --> C
  B3 --> C
  B4 --> C
  C --> D[Tracker A/B]
  D --> E[脚点/骨骼/球轨迹]
  E --> F[球场关键点与 homography]
  F --> G[WorldStateBuilder]
  G --> H[space control / WindowRace / Gravity proxy]
  G --> I[可视化与解说 ClaimGate]
```

### 7.1 生产模式

比赛前默认启动：

```text
Person + pose：YOLO11-pose
Tracker：显式 ByteTrack
Ball/hoop/court：经 golden-frame 选择的独立模型
WorldState：现有 schema 和 QA
```

RF-DETR 只通过 feature flag 开启：

```text
CV_MODEL_FAMILY=rf_detr_detection
CV_MODEL_FAMILY=rf_detr_keypoint_preview
TRACKER_IMPL=bytetrack|ocsort|botsort
```

模型开关必须产生新的 `run_id` 和 `meta.json`，不能覆盖 YOLO11 产物。

### 7.2 混合模式比“大一统模型”更适合赛事

一个 RF-DETR 模型同时承担球员、裁判、球、篮筐、球场和姿态，虽然工程上看起来简洁，但在比赛评分上会放大单点失败：球员检测阈值和篮球小目标阈值不同，裁判与球员的类别不平衡不同，球场关键点又需要几何约束。推荐使用小型模型组合，并由同一 `NormalizedDetection` 合同整合：

```text
RF-DETR detection：player/referee/audience/ball/hoop challenger
YOLO11-pose：姿态和脚点生产基线
独立 court-keypoint：投影与 radar
OCR/规则：记分牌和节次/进攻时间
```

当数据量和时间足够，再评估 RF-DETR detection + RF-DETR keypoint 的联合生产候选。

## 8. 数据与训练方案

### 8.1 数据合同

训练清单必须以视频为单位划分，不能把同一回合的相邻帧随机分到 train/val/test。每个数据集 manifest 至少记录：

```yaml
dataset_id: nba_broadcast_v1
source: roboflow_or_internal
license: <exact license>
video_groups:
  train: [game_a, game_b]
  val: [game_c]
  test: [game_d]
classes: [player, referee, ball, hoop, audience]
keypoint_schema: coco17_or_team_schema
label_version: sha256:...
conversion_script: tools/...
```

队友负责标注的骨骼数据进入 pose 训练；Roboflow 的 bbox 数据补充球员、裁判和广播域 hard case。只有关键点顺序、visibility 和类别合同完全一致的样本才可合并到 pose 数据集。任何只有 bbox 的数据都不能伪装成姿态标注。

### 8.2 RF-DETR Detection 训练

第一轮只训练检测任务：

1. `player/referee` 两类版本，验证人员类别分离；
2. `player/referee/ball/hoop` 四类版本，验证多目标损失和小目标；
3. court keypoint/ROI 独立版本，不与人员 detector 混为一套评分；
4. 统一图像尺寸、增强、视频级 split 和早停策略；
5. 保存训练配置、容器 digest、代码 commit、权重 hash 和数据 manifest hash。

### 8.3 RF-DETR Keypoint 第二阶段

只有 detection challenger 通过后才开始：

- 使用与 YOLO11-pose 相同的 COCO-17/队友骨骼 schema；
- 训练/验证集加入远景裁判、遮挡、多人重叠、变焦、低照度和运动模糊；
- 把“关键点 AP”拆成肩/髋/膝/踝和 footpoint 误差，不只报整体 AP；
- 统计姿态点缺失率、footpoint 有效率、投影有效率和下游 WindowRace abstain 率；
- 任何关键点不确定性升高都应传递到 `WorldState`，不能由 Agent 解释成确定动作。

## 9. SageMaker 训练、导出和端点路径

受赛事配额约束，云端只使用 SageMaker Training Job 和有限 GPU endpoint：

| 资源 | 用法 | 约束 |
|---|---|---|
| `ml.g5.xlarge` | YOLO11 基线或 RF-DETR detection 主实验 | 训练并行 1 路，按队列串行 |
| `ml.g6.xlarge` | YOLO26 或 RF-DETR 第二路 challenger | L4 24G，需验证镜像兼容 |
| G5/G6 endpoint | 比赛日或固定回归推理 | 额度有限，避免为 notebook 常驻 |
| Studio JupyterLab `g5.16xl` | 交互式 profiling、导出兼容性和小样本调试 | 不作为比赛日服务依赖 |
| warm pool | 减少 endpoint 冷启动 | 记录实例和镜像版本 |
| EC2 GPU | 不使用 | 赛事配额已封闭 |

建议的训练流程：

```text
S3/raw + S3/manifests
  → SageMaker Training Job
  → S3/checkpoints/{model_family}/{run_id}
  → SageMaker Processing 不可用时改用 Training Job 做离线评测
  → ONNX/TensorRT 导出
  → 同一 golden frame parity test
  → endpoint canary
```

由于 GPU processing/spot/transform 配额为 0，批量回放应使用 Training Job 形态或本地 CPU；不要设计依赖 EC2 GPU 的旁路。每个作业必须记录：

```text
job_name
instance_type
image_digest
git_sha
dataset_manifest_sha
model_weight_sha
input_size
precision
tracker
thresholds
latency_p50/p95
```

RF-DETR 的官方 T4 延迟只作为排序参考。最终端点候选必须报告 G5/G6 的预热后 p50/p95、端到端帧处理时间、显存峰值、丢帧数和 JSON 输出大小。

## 10. 公平 A/B 实验矩阵

### 10.1 第一轮：检测器和输出合同

| 实验 | 模型 | 任务 | tracker | 目的 |
|---|---|---|---|---|
| A0 | YOLO11-pose | player/referee/pose | 当前 ByteTrack | 生产基线 |
| A1 | YOLO26（若有可用 pose） | 同 A0 | 当前 ByteTrack | YOLO26 pose challenger |
| A2 | RF-DETR detection | player/referee/ball/hoop | 当前 ByteTrack | 只评估 detector 增益 |
| A3 | RF-DETR detection | player/referee/ball/hoop | Roboflow ByteTrack | 区分 detector 与 tracker 影响 |
| A4 | RF-DETR detection | player/referee | OC-SORT/BoT-SORT | 遮挡和镜头变化 |
| A5 | RF-DETR keypoint preview | player/referee/pose | 同一 tracker | 姿态第二阶段，不能提前晋级 |

所有实验必须使用相同的视频级 split、同一 golden frames、同一后处理和同一 `WorldState` 评估器。只改变一个主变量；模型与 tracker 同时变更的结果必须标注为组合实验。

### 10.2 指标

检测层：

- `player_recall`、`referee_recall`、`ball_recall`、`hoop_recall`；
- 类别混淆矩阵，特别是 `player ↔ referee`、`player ↔ audience`；
- 小目标按 bbox 面积分层；
- 误报/漏报的镜头类型分层。

跟踪层：

- HOTA、IDF1、MOTA（若标注允许）；
- ID switch、fragmentation、track age；
- 轨迹连续率和转场 reset 正确率。

姿态与几何层：

- COCO-17 AP 或 PCK；
- 髋、膝、踝和双脚像素误差；
- footpoint 有效率和球场投影有效率；
- 单应重投影误差、homography confidence、projection coverage。

赛事产品层：

- WindowRace 正确率、abstain 率和错误高置信率；
- 空间控制热图与人工复核一致率；
- 关键事件候选召回和错误解说率；
- 端到端 p50/p95、丢帧率、48 秒片段完成时间；
- 可视化读图时间、关键球员/无球贡献是否能被人看懂。

### 10.3 生产晋级 Gate

RF-DETR 只有同时满足以下条件，才可进入候选生产模型：

1. `referee_recall` 不低于 YOLO11，且 `player/referee` 混淆不恶化；
2. ball/hoop 的下游事件候选不低于基线；
3. track continuity 不低于基线，ID switch 不显著增加；
4. footpoint error、projection coverage 和 WindowRace abstain 不恶化；
5. G5/G6 的实测端到端延迟和显存满足比赛日预算；
6. ONNX/TensorRT 与 PyTorch 输出在容差内一致；
7. 具体 checkpoint、依赖和许可证获赛事使用确认；
8. 失败时可以通过 feature flag 在一个发布窗口内回滚到 YOLO11。

如果 RF-DETR 只提高 bbox mAP，却降低姿态、轨迹或产品层指标，就保留为离线 detector challenger，不进入比赛主链。

## 11. 适配器实现草案

建议新建 `cv/rtchain/perception/adapters/`，让模型差异停留在边界内：

```python
class DetectorAdapter(Protocol):
    model_family: str

    def predict(self, frame: np.ndarray) -> list[NormalizedDetection]:
        ...


class RFDETRAdapter:
    model_family = "rf_detr"

    def __init__(self, model, class_map: dict[int, str], keypoint_schema=None):
        self.model = model
        self.class_map = class_map
        self.keypoint_schema = keypoint_schema

    def predict(self, frame):
        raw = self.model.predict(frame)
        # 1. 将 xyxy 恢复到原始 frame 坐标
        # 2. 映射 class_id/class_name
        # 3. 只有 schema 已验证时才填 keypoints
        # 4. 输出 NormalizedDetection，不直接写 tracks.jsonl
        return normalize_rfdetr_output(
            raw,
            class_map=self.class_map,
            keypoint_schema=self.keypoint_schema,
        )
```

下游只依赖：

```python
detections = detector.predict(frame)
tracks = tracker.update(to_supervision_detections(detections), frame=frame)
records = build_tracks_jsonl(tracks, detections)
world_state = state_builder.from_tracks(records, projection=projection)
```

适配器必须拒绝以下情况，而不是默默转换：

- keypoint 数量或顺序未知；
- `class_id` 不在 manifest；
- 坐标超出原始帧且没有 letterbox 元数据；
- `track_id` 与 bbox 数量不一致；
- 无法计算脚点却仍给出高置信 `court_xy`；
- detector 版本、权重 hash 或输入尺寸缺失。

## 12. 许可证、供应链和比赛日可复现

RF-DETR 仓库同时存在 Apache-designated 基础组件和可能受 PML 1.0 约束的 Plus 模型。比赛前必须为每个实际使用的 Python package、checkpoint 和导出 artifact 建立清单：

```text
package_name
version
source_commit
model_name
weight_url_or_s3_uri
license_file
commercial_or_competition_use_confirmed
container_digest
```

不得因为仓库整体出现 Apache-2.0 就默认所有模型权重都可按同一条件使用。比赛日环境应把 checkpoint 和 wheel 缓存到受控 S3/镜像，不依赖临时网络下载。notebook 只能用于研究复现，生产脚本必须把模型、阈值、数据和版本显式写入配置。

## 13. 分阶段执行路径

### 阶段 0：合同和 golden frames（半天到一天）

- 固定 100–300 帧，覆盖全景、半场、近景、回放、变焦、遮挡、远处裁判和篮球小目标；
- 确认 `player/referee/ball/hoop` 类别和队友骨骼 schema；
- 建立 YOLO11 输出基线和人工检查表；
- 创建 `rf_detr` 运行目录，禁止覆盖 `yolo11`。

### 阶段 1：RF-DETR detection（一天）

- 在 `ml.g5.xlarge` 或 `ml.g6.xlarge` 训练最小可行 detection；
- 先跑 golden frames，再跑固定 48 秒片段；
- 输出 recall、混淆、延迟、显存和 JSON 合同 parity；
- 只比较 detector，tracker 先固定。

### 阶段 2：tracker 和球场几何（一天）

- 比较现有 ByteTrack 与 Roboflow ByteTrack；
- 视情况加入 OC-SORT/BoT-SORT；
- 对比 track continuity、ID switch、footpoint 和 projection coverage；
- 把 sports 的 radar/homography 思想转成 NBA court schema。

### 阶段 3：RF-DETR keypoint preview（时间允许再做）

- 转换队友骨骼数据到 RF-DETR 支持格式；
- 通过 schema parity 和遮挡分层测试；
- 与 YOLO11-pose 走完全相同的脚点、投影和 WorldState 评估；
- 未通过 Gate 就保持离线 challenger。

### 阶段 4：比赛候选冻结

- 选择一条主线和一条回滚线；
- 生成权重 hash、镜像 digest、manifest hash 和验证报告；
- 固定 endpoint 配置和冷启动策略；
- 在比赛日只启用已通过 Gate 的 feature flag。

## 14. 最终建议

1. **不要现在整体替换 YOLO11-pose。** 现有姿态、脚点、跟踪、WorldState 合同是比赛稳定性的基础。
2. **立即引入 RF-DETR detection challenger。** 先验证球员、裁判、球、篮筐和 court keypoint 的目标域收益。
3. **RF-DETR keypoint 只作为第二阶段。** preview 状态、schema 差异和遮挡风险决定了它必须经过独立 Gate。
4. **采用 Roboflow 的模块化和统一中间表示。** 借鉴 `supervision.Detections`、trackers、ViewTransformer 和 radar 结构，但保留本项目自己的 `tracks.jsonl`、`FrameState` 和 ClaimGate。
5. **把 YOLO26、RF-DETR detection、RF-DETR keypoint 放入同一实验矩阵。** 同数据、同 split、同 tracker、同下游、同硬件，才能回答“哪个模型更适合赛事”。
6. **最终优化目标是端到端评分。** 裁判召回、轨迹连续、脚点和投影有效率、空间控制可读性、WindowRace abstain 和解说事实准确性，比单一检测 mAP 更重要。

在没有目标域实验和许可证确认前，推荐的比赛主线仍然是：

```text
YOLO11-pose + ByteTrack + NBA court projection + WorldState
```

推荐的研究主线是：

```text
RF-DETR detection + supervision-native adapters + tracker A/B
→ 通过真实广播验证后，再决定是否替换某个局部组件
```

## 15. 参考资料

- [RF-DETR GitHub](https://github.com/roboflow/rf-detr)
- [RF-DETR keypoint 文档](https://github.com/roboflow/rf-detr/blob/main/docs/learn/run/keypoints.md)
- [RF-DETR 论文](https://arxiv.org/abs/2511.09554)
- [Roboflow trackers GitHub](https://github.com/roboflow/trackers)
- [Roboflow sports GitHub](https://github.com/roboflow/sports)
- [Roboflow notebooks GitHub](https://github.com/roboflow/notebooks)
- [当前球员/裁判识别与 YOLO11/YOLO26 对照方案](2026-10-07-球员裁判识别与YOLO11-YOLO26对照实验方案.md)
- [篮球世界模型与 Gravity 战术 Agent 架构](../architecture/2026-10-07-篮球世界模型与Gravity战术Agent技术架构.md)
- [A 组 AgentCore、Harness 与 RAG 架构评审](../architecture/2026-10-07-A组AgentCore简洁Harness与RAG架构评审.md)
