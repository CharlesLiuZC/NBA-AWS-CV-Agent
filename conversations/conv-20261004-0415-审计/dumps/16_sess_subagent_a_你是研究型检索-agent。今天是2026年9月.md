# DUMP 16 · 你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_b7584b47-3300-4cae-a688-6481fb0f954b
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-09-29 19:17 -> 2026-09-29 19:27  消息数: 21

===== [USER @ 2026-09-29 19:17] =====

你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"very thorough"检索（英文为主，兼顾中文社区），用 WebFetch 核实关键仓库/论文页真实存在。不要臆造，证伪要明说。

【背景】NBA 黑客松：48 秒单机位 NBA 转播视频（进攻回合），已有球员检测+跟踪+姿态。要解决事件层：
1. **出手检测**（谁在哪一秒投篮）与**进球/不进球判定**（球进筐常被遮挡）；
2. **持球人推断**（球跟踪弱，需球无关的持球判断）；
3. **音轨事件**：转播解说音轨的关键词检测（"三分/for three"）与群众欢呼能量峰（高光定位）；
4. **比分牌 OCR**：固定区域读比分/时间（喂胜负影响模型）；
5. **战术事件**（挡拆/掩护的几何规则或轻量模型）。

【检索与核实清单】
1. 出手/进球检测：
   - GitHub 搜 "basketball shot detection github"、"basketball make miss detection"、"shot detection NBA video"——可用仓库（如 Roboflow 的 AI Basketball Shot Evaluator 博客配套、其他人项目）
   - 学术：搜 "basketball shot detection arxiv"、"free throw detection video paper"
   - 篮筐/篮板检测模型（Roboflow Universe 数据集）
   - 球轨迹过筐判进的方法（TrackNet 系列在篮球的应用论文）
2. 持球人推断：搜 "possession detection basketball github"、"ball handler detection"、"who has the ball basketball cv"——社区做法（球-人距离/手部关键点/朝向融合）
3. 音轨事件：
   - 体育音轨高光检测：搜 "sports highlight detection audio github"、"crowd cheering detection model"、"sports audio event detection"
   - 现成音频事件模型：YAMNet/AudioSet/PANNs 在欢呼/掌声类上的用法
   - 关键词检测（中文/英文解说词检）：Whisper/Transcribe 输出的时间戳词检（工程做法）
4. 比分牌 OCR：搜 "scoreboard OCR github"、"sports scoreboard recognition paper"（板球/足球的 scoreboard OCR 论文与代码可迁移）
5. 动作识别模型（可给事件层提供特征）：
   - hkair/Basketball-Action-Recognition（R(2+1)D）现状
   - SpaceJam 数据集与动作分类
   - SoccerNet Action Spotting（NetVLAD++/Pangaea 等）方法可否迁移篮球事件 spotting
   - 轻量时序动作分类（X3D/MoViNet/VideoMAE-small）CPU 可行性
6. 挡拆/掩护识别：搜 "pick and roll detection code"、"ball screen detection github"、"basketball tactic detection arxiv"（Kuo Sloan 2016 有无实现；NETS 2209.00451 有无代码）

【输出要求】结构化中文报告：
A. 每个事件类型（出手/进球/持球/欢呼/比分/挡拆）→ 可用方案对比表（方法、仓库/论文 URL、精度证据、工程成本、48s 离线场景适配）；
B. 推荐"事件检测器"模块级设计：多源证据（视觉规则+姿态+音轨词检+音轨能量+VLM 抽查）怎么融合投票，置信度怎么定义；
C. 全部链接标注核实状态；给出"赛前可完成"与"比赛日即插即用"的分类。

--- [ASSISTANT] ---

我将进行系统性检索。先并行发起第一批搜索，覆盖出手检测、持球人推断、音频事件三大主题。

**tools:**
  - ⚙ WebSearch(query=basketball shot detection github) [completed, out 4243 chars]
  - ⚙ WebSearch(query=basketball make miss detection video model Roboflow) [completed, out 3013 chars]
  - ⚙ WebSearch(query=basketball shot detection arxiv) [completed, out 1898 chars]
  - ⚙ WebSearch(query=possession detection basketball github ball handler detection) [completed, out 2272 chars]

--- [ASSISTANT] ---

第一批有一个搜索成功（出手检测仓库列表），其余遇到限流。现在用 WebFetch 核实关键仓库，同时继续音频主题搜索。

**tools:**
  - ⚙ WebFetch(url=https://github.com/avishah3/AI-Basketball-Shot-Detection-Tracker) [completed, out 625 chars]
  - ⚙ WebSearch(query=sports highlight detection audio crowd cheering detection model github) [completed, out 5892 chars]

--- [ASSISTANT] ---

核实了 avishah3 仓库（YOLOv8+轨迹回归，95%/97%，单机位）。继续下一批：动作识别仓库核实 + SoccerNet/TrackNet 检索。

**tools:**
  - ⚙ WebFetch(url=https://github.com/hkair/Basketball-Action-Recognition) [completed, out 670 chars]
  - ⚙ WebSearch(query=TrackNet basketball trajectory arxiv volleyball tracking) [completed, out 3840 chars]

--- [ASSISTANT] ---

hkair 仓库已核实（R(2+1)D、SpaceJam 10类含 Shoot/Pick、85%）。继续：SoccerNet 动作定位 + 比分牌 OCR。

**tools:**
  - ⚙ WebSearch(query=SoccerNet action spotting NetVLAD++ github code) [completed, out 2190 chars]
  - ⚙ WebSearch(query=scoreboard OCR github sports scoreboard recognition) [completed, out 5219 chars]

--- [ASSISTANT] ---

比分牌 OCR 搜索受限流干扰，改用 WebFetch 直接查 GitHub 搜索页；同时检索挡拆识别。

**tools:**
  - ⚙ WebFetch(url=https://github.com/search?q=scoreboard+ocr&type=repositories) [completed, out 1008 chars]
  - ⚙ WebSearch(query=pick and roll detection basketball tactics arxiv code) [completed, out 4047 chars]

--- [ASSISTANT] ---

比分牌 OCR 与挡拆论文线索已获得。现在核实 NETS 论文（arXiv 2209.00451）与 Kuo 2016，并检索持球人推断的社区做法。

**tools:**
  - ⚙ WebFetch(url=https://arxiv.org/abs/2209.00451) [completed, out 584 chars]
  - ⚙ WebSearch(query=basketball "who has the ball" possession computer vision player ball distance) [completed, out 4970 chars]

--- [ASSISTANT] ---

NETS 论文已核实（无代码）。继续核实 chonyy 姿态仓库与 SpaceJam 数据集来源。

**tools:**
  - ⚙ WebFetch(url=https://github.com/chonyy/basketball-shot-detection) [completed, out 554 chars]
  - ⚙ WebSearch(query=SpaceJam basketball action dataset paper "Basketball 101" OR "action recognition" dataset NBA) [completed, out 3430 chars]

--- [ASSISTANT] ---

SpaceJam 数据集已定位。继续核实 Roboflow 出手评估方案与 lRomul ball-action-spotting（SoccerNet 2023 冠军方案）。

**tools:**
  - ⚙ WebFetch(url=https://blog.roboflow.com/ai-basketball-shot-evaluator/) [completed, out 215 chars]
  - ⚙ WebSearch(query=lRomul ball-action-spotting SoccerNet 2023 winner solution github) [completed, out 3621 chars]

--- [ASSISTANT] ---

Roboflow 博客 404，需要找正确 URL。继续检索 Roboflow 篮球方案与 Whisper 时间戳词检做法。

**tools:**
  - ⚙ WebSearch(query=Roboflow blog tracking basketball shots real time detection model universe) [completed, out 4392 chars]
  - ⚙ WebSearch(query=Whisper word timestamps keyword spotting commentary "for three" broadcast) [completed, out 2882 chars]

--- [ASSISTANT] ---

找到 Roboflow 博客正确地址与一篇 2026 年 NBA 解说 ASR 论文。并行核实两者。

**tools:**
  - ⚙ WebFetch(url=https://blog.roboflow.com/how-to-build-an-ai-basketball-shot-evaluator) [completed, out 1009 chars]
  - ⚙ WebFetch(url=https://arxiv.org/html/2602.18966v1) [completed, out 1045 chars]

===== [USER @ 2026-09-29 19:22] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "出手/进球检测（仓库+论文+Roboflow）", "status": "completed", "priority": "high"}, {"cont) [completed, out 715 chars]
  - ⚙ WebSearch(query=X3D MoViNet lightweight video action recognition CPU inference speed comparison) [completed, out 3294 chars]

--- [ASSISTANT] ---

MoViNet CPU 可行性确认。继续核实 Kuo 2016 战术识别与中文社区资源。

**tools:**
  - ⚙ WebSearch(query=Kuo Sloan "Structural Analysis of Tactics" basketball MIT 2016 pick and roll) [completed, out 4914 chars]
  - ⚙ WebSearch(query=篮球 投篮检测 开源 github 深度学习 视频分析) [completed, out 1529 chars]

--- [ASSISTANT] ---

Kuo 2016 无法核实（明确证伪处理中）。继续核实 Roboflow 配套代码 shot-tracker 与 PANNs 欢呼检测。

**tools:**
  - ⚙ WebFetch(url=https://github.com/aarnavshah12/shot-tracker) [completed, out 634 chars]
  - ⚙ WebSearch(query=PANNs AudioSet cheering applause basketball highlight detection audio energy) [completed, out 4436 chars]

--- [ASSISTANT] ---

核心音频方案已核实。最后一批核实：SpaceJam 官方仓库与 scoresight。

**tools:**
  - ⚙ WebFetch(url=https://github.com/simonefrancia/SpaceJam) [completed, out 600 chars]
  - ⚙ WebFetch(url=https://github.com/royshil/scoresight) [completed, out 500 chars]

--- [ASSISTANT] ---

最后核实 TOTNet（遮挡感知球跟踪，直接对应对"球进筐被遮挡"问题）与 SoccerNet sn-spotting 仓库。

**tools:**
  - ⚙ WebFetch(url=https://arxiv.org/abs/2508.09650) [completed, out 523 chars]
  - ⚙ WebFetch(url=https://github.com/SoccerNet/sn-spotting) [completed, out 1299 chars]

--- [ASSISTANT] ---

主要核实完成。最后补两个检索：Tian 2019 挡拆论文的实现情况与 NETS 代码是否存在。

**tools:**
  - ⚙ WebSearch(query="Use of Machine Learning to Automate the Identification of Pick and Roll" Tian MDPI 2019) [completed, out 4662 chars]
  - ⚙ WebSearch(query=Hauri Vucetic NETS basketball group activity recognition github code) [completed, out 3756 chars]

--- [ASSISTANT] ---

检索与核实已完成。以下为最终结构化报告。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "出手/进球检测（仓库+论文+Roboflow）", "priority": "high", "status": "completed"}, {"cont) [completed, out 1341 chars]

--- [ASSISTANT] ---

# NBA 黑客松事件层方案检索报告（48s 单机位、离线）

核实状态标注说明：
- **[F]** = 已用 WebFetch 打开页面核实过内容（仓库 README / 论文摘要真实存在且内容相符）
- **[S]** = 仅搜索结果出现，未逐页核实（内容可信度中等）
- **[X]** = 检索后无法证实存在（证伪/存疑）

---

## A. 各事件类型方案对比

### A1. 出手检测 + 进球/不进判定

| 方案 | 资源 | 精度证据 | 工程成本 | 48s 离线适配 |
|---|---|---|---|---|
| YOLOv8 检球+筐，轨迹线性回归过筐判进 **[F]** | [avishah3/AI-Basketball-Shot-Detection-Tracker](https://github.com/avishah3/AI-Basketball-Shot-Detection-Tracker)（277 star） | README 自称 shot 97% / score 95%（自测，无第三方复现） | 低：提供 best.pt，OpenCV 即可 | 好，但明确声明"画面中出现多个球/多个篮筐即失效"——NBA 转播远景下这是主要风险 |
| TF 检测 + 轨迹拟合 + OpenPose 姿态 **[F]** | [chonyy/basketball-shot-detection](https://github.com/chonyy/basketball-shot-detection)（144 star） | 无量化精度 | 中：OpenPose 依赖较重 | 适合练习场景单人投篮；NBA 对抗画面适用性弱 |
| RF-DETR-small 检球筐 + RF-DETR Keypoint 姿态 + 物理规则状态机 **[F]** | 博客 [How to Build an AI Basketball Shot Evaluator](https://blog.roboflow.com/how-to-build-an-ai-basketball-shot-evaluator) + 代码 [aarnavshah12/shot-tracker](https://github.com/aarnavshah12/shot-tracker)（7 star，**无许可证**） | 检测 mAP50=88.84 / P=75.7 / R=84.9（Universe 9.8k 图训练） | 低-中：uv 安装、本地 ONNX 推理 | **最值得抄的判定逻辑**：出手=球离腕 0.35m 且上行且抛物线朝筐；进球=入网摩擦减速至自由落体的 10%–90%；弹筐分 rattled make/miss；遮挡打置信度标志。直接解决"球进筐被挡"——不看球过筐瞬间，看网内减速 |
| 遮挡感知球跟踪 TOTNet **[F]** | 论文 [arXiv:2508.09650](https://arxiv.org/abs/2508.09650)，代码 AugustRushG/TOTNet **[S]** | 完全遮挡帧 0.63→0.80，RMSE 37.3→7.19；但数据集只有网/羽/乒，**无篮球** | 高：需自标篮球数据微调 | 赛前 48h 内不现实；仅作为思路参考 |
| TrackNet 系列（V4）**[S]** | [arXiv:2409.14543](https://arxiv.org/abs/2409.14543)；非官方实现 [yastrebksv/TrackNet](https://github.com/yastrebksv/TrackNet)（网球） | 系列在高速小球跟踪是事实标准 | 中-高：篮球转播遮挡更严重 | 若坚持做像素级球跟踪可用 V2/V3 权重起步，但性价比低于"物理规则+姿态"路线 |
| RNN 学习篮球轨迹判 shot 类型 **[S]** | [arXiv:1608.03793](https://arxiv.org/abs/1608.03793)（Shah & Chellappa 2016，被引 95） | 学术佐证，无现成工程 | 高 | 不建议 |

补充：Roboflow 另有两篇可复用工程 **[S]**：[identify-basketball-players](https://blog.roboflow.com/identify-basketball-players)（RF-DETR+SAM2+SigLIP 球员识别/球衣号）、[detect-3-second-violation-ai-basketball](https://blog.roboflow.com/detect-3-second-violation-ai-basketball)（区域几何规则）；[Universe 篮球专区](https://universe.roboflow.com/browse/sports/basketball) 有大量现成"rim/ball"检测数据集 **[S]**。

### A2. 持球人推断（球无关）

| 方案 | 资源 | 证据 | 成本 | 适配 |
|---|---|---|---|---|
| 球-人最近邻 + 时滞平滑（足球界主流做法，可平移） **[S]** | 社区通行做法；检索未发现"篮球专用持球检测"独立仓库 | 文献一致描述 | 极低：你的已有跟踪 + 3-5 帧滞回即可 | **首选兜底**。注意 NBA 转播里无球掩护/手递手时会误判，需配合姿态 |
| 物理约束建模球权/动作（Maksai CVPR 2016） **[S]** | "What Players Do With the Ball"（[CVF 开放获取](https://www.openaccess.thecvf.com)） | 被引 122+ | 高：无官方代码 | 参考其"轨迹+物理约束"思想即可 |
| SpaceJam 的 "Ball in Hand" 类别 **[F]** | [hkair/Basketball-Action-Recognition](https://github.com/hkair/Basketball-Action-Recognition)（93 star） | 测试准确率 85%（10 类总体） | 低：直接下载权重推理 | **球无关持球的现成神经证据源**：R(2+1)D 对每球员输出 ball-in-hand/dribble/shoot 等 |
| 手部关键点+朝向融合 | 无独立开源；属自研 | — | 中 | 用你已有姿态：腕-髋向量、双手交叠于躯干前方 + 该球员为最近邻 → 持球置信度 |

结论：没有现成"possession detection"名库（多轮检索确认），社区做法就是"最近邻+平滑+姿态佐证"，48s 场景自研规则最划算。

### A3. 音轨事件

| 方案 | 资源 | 证据 | 成本 | 适配 |
|---|---|---|---|---|
| YAMNet（AudioSet 521 类，含 Cheering/Aplause/Crowd）**[S]** | [TF 官方实现](https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv)、[TFHub 教程](https://www.tensorflow.org/hub/tutorials/yamnet)、[waggle-sensor/plugin-yamnet](https://github.com/waggle-sensor/plugin-yamnet) | AudioSet 官方模型，欢呼类是标准用法 | 极低：TF-Lite 级模型，CPU 秒级跑完 48s | **首选**。能量峰=cheer 概率时间序列，找局部极大值即高光锚点 |
| PANNs（CNN14 等，AudioSet mAP 0.439）**[S]** | [qiuqiangkong/audioset_tagging_cnn](https://github.com/qiuqiangkong/audioset_tagging_cnn)、[arXiv:1912.10211](https://arxiv.org/abs/1912.10211) | SOTA 级音频 tagging | 低 | YAMNet 不够准时的升级项 |
| 篮球音轨事件检测经典文 **[S]** | Columbia "Detecting Sound Events in Basketball Video Archive"（[PDF](https://www.ee.columbia.edu/~dpwe/classes/e6820-2001-01/projects/dqzhang.pdf)） | 早期论文，证明"欢呼→精彩片段"可行 | — | 思路佐证 |
| Whisper 词级时间戳 + 关键词表 **[F]**（间接） | [Whisper: Courtside Edition, arXiv:2602.18966](https://arxiv.org/html/2602.18966v1)：NBA 解说 Whisper medium.en WER 0.217→0.180（LLM initial_prompt 注入球员名/术语）；引用 CB-Whisper（开放词表关键词偏置） | 2026 年新报告，421 段 NBA 解说实测 | 低：faster-whisper small 模型 CPU 可跑；`word_timestamps=True` 后对词表（"for three"、"downtown"、"三分"、"命中"）做窗口匹配 | **工程即插即用**：词命中时间点 ±1.5s 是强事件先验。该论文未用词级时间戳也无代码，但其结论支持"解说词直接检索可行" |

注意：Whisper 在嘈杂解说+专有名词下 WER ~0.2，关键词匹配要留同义词/模糊匹配余量（"for three / from downtown / knocks it down / 命中 / 三分 / 进了"）。

### A4. 比分牌 OCR

| 方案 | 资源 | 证据 | 成本 | 适配 |
|---|---|---|---|---|
| ScoreSight（Qt6+OpenCV+Tesseract，透视校正+二值化）**[F]** | [royshil/scoresight](https://github.com/royshil/scoresight)（140 star，MIT，**已停更**） | 直播场景实战工具 | 低 | 直接借鉴其二值化/ROI 流水线；NBA 转播记分牌位置固定 → 首帧手动/模板定 ROI，数字七段模板匹配可能比 OCR 更稳 |
| 摄像头比分数字实时读取 **[S]** | [xyk2/Scoreboard-webcam-OCR](https://github.com/xyk2/Scoreboard-webcam-OCR)（30 star） | 社区项目 | 低 | 同上 |
| 网球转播含比分 OCR + 对账器 **[S]** | [philippdubach/tennis-vision](https://github.com/philippdubach/tennis-vision)（6 star） | 小项目 | 低 | "比分 OCR+逻辑对账（reconciler）"模式值得抄 |
| C++ 比分牌检测 **[S]** | [RenarsKokins/ScoreboardOCR](https://github.com/RenarsKokins/ScoreboardOCR) | 小项目 | 中 | 参考价值一般 |

未找到篮球/NBA 记分牌专用学术数据集（检索明确）；板球/足球 scoreboard 论文亦未检索到高质量开源代码。**结论：此模块应自建固定 ROI + 数字模板匹配或 Tesseract 限域识别，48s 内比分跳变本身就是进球证据。**

### A5. 动作识别（事件层特征/兜底）

| 方案 | 资源 | 精度 | 成本 | 适配 |
|---|---|---|---|---|
| R(2+1)D 微调 SpaceJam，10 类含 Shoot/Pick **[F]** | [hkair/Basketball-Action-Recognition](https://github.com/hkair/Basketball-Action-Recognition)（93 star，不活跃但权重可下载） | 85%（该作者复现，原数据集论文 73%） | 低-中：torchvision 预训练，裁 16 帧单人片段推理 | **最贴合需求**：NBA/LBA 转播数据训练；"Shoot"类直接给出出手时刻；"Pick"类直接给挡拆线索 |
| SpaceJam 数据集本体 **[F]** | [simonefrancia/SpaceJam](https://github.com/simonefrancia/SpaceJam)（193 star，MIT，32,560 样本，clips .mp4 + joints .npy，Google Drive 下载） | 数据集本身无代码 | — | 可用于补训/微调自己类别 |
| SoccerNet Action Spotting（NetVLAD++/CALF/E2E-spot）**[F]** | [SoccerNet/sn-spotting](https://github.com/SoccerNet/sn-spotting)，pip SoccerNet | 榜单成熟（2023 winner lRomul **[S]**，137 star） | 中-高：迁移需自构 JSON 标注 + 下载特征提取器；视频需 NDA | 48s 单片段 + 无标注 → **不建议赛前**；若做"整场回放级"事件 spotting 则是正规军路线。NetVLAD++ = [arXiv:2104.06779] |
| MoViNet A0-A2（流式，CPU 够用）**[S]** | [arXiv:2103.11511](https://ar5iv.labs.arxiv.org/html/2103.11511)、[TFHub 教程](https://www.tensorflow.org/hub/tutorials/movinet)、[TFLite A0](https://huggingface.co/litert-community/MoViNet-A0-Stream-LiteRT) | Kinetics-600 72%+（A0） | 低 | CPU 离线 48s 无压力，作通用动作特征 |
| X3D **[S]** | Feichtenhofer（mmaction2 model zoo 有 CPU FPS 实测） | Kinetics 强 | 低 | 与 MoViNet 二选一 |

### A6. 挡拆/掩护识别

| 方案 | 资源 | 状态 |
|---|---|---|
| Kuo, Sloan 2016 "Structural Analysis of Tactics" | 多轮变体检索 **[X] 未能证实该论文存在**。最接近的是 Gould & Gatrell 足球网络分析（同名"Structural Analysis"），以及 Gudmundsson & Horton 综述（[ACM CSUR](https://dl.acm.org/doi/10.1145/3054132)）。**结论：无实现、论文本身存疑，不要列入方案** |
| NETS（arXiv:2209.00451）**[F]** | [论文页](https://arxiv.org/abs/2209.00451)：NBA 632 场 tracking 数据、Transformer+LSTM 群体活动识别。**arXiv 页无代码，另搜 GitHub 亦无官方实现 [S]**。且它吃的是 optical tracking 数据不是视频 |
| Tian et al. 2019（P&R 防守策略分类，KDD Workshop/MDPI）**[S]** | 检索确认论文真实（Tian, De Silva, Caine, Swanson），用全队 tracking 数据 + ML 分类 P&R 防守类型；**无公开代码**。都是 tracking-data 方法，视频侧无现成实现 |
| SpaceJam "Pick" 类 **[F]** | hkair 仓库 10 类之一（作者自述防守/无球类易混） | **唯一真正可跑的视频侧挡拆信号源** |
| 几何规则自研 | 基于"持球人（A2）+ 做墙者静止站立于防守者路径 + 距离 <1.5m + 时长 >0.5s" | 黑客松务实做法，检索未见任何现成开源 |

---

## B. 推荐事件检测器模块级设计

```
输入层（已有）：球员检测+跟踪+姿态（每帧）
                 │
   ┌─────────────┼──────────────┬────────────────┐
   ▼             ▼              ▼                ▼
 视觉规则引擎   轻量神经分类     音轨通道A        音轨通道B
 (借鉴shot-    (R(2+1)D/      (Whisper词级     (YAMNet cheer/
  tracker状态机) MoViNet-A0     时间戳+关键词表)  applause概率
 - 手腕-球释放   对每人片段       "for three"      +RMS能量)
   0.35m+上行    分类shoot/      /三分/命中        │
 - 抛物线朝筐    dribble/pick                      │
 - 网内减速10-90%                                   ▼
 - 比分牌ROI跳变                               能量峰检测
   (OCR/模板匹配)                              (高光锚点)
   └─────────────┴──────────────┴────────────────┘
                 ▼
        事件融合投票器（加权证据合成）
                 ▼
        VLM 抽查仲裁（仅低置信事件，Qwen-VL/GPT-4o 
        抽取 ±2s 关键帧问"球是否离手/是否入筐"）
                 ▼
        事件日志（谁/何时/何事件/置信度/证据链）
```

**置信度定义（建议直接落地）**：每个事件 E 的置信度 = Σ w_i * s_i，各源给出 [0,1] 分数：

- 出手事件：w = {轨迹规则 0.30, R(2+1)D shoot 类概率 0.25, 姿态手腕释放 0.15, 解说词命中(±2s 窗) 0.20, 比分/球权状态 0.10}；≥0.6 判定，0.35–0.6 触发 VLM 抽查。
- 进球判定：w = {物理减速规则 0.35（遮挡时降为 0.15）, 比分牌跳变 0.30, 解说词 "good/进了" 0.25, 欢呼能量峰(出手后 1–4s) 0.10}。比分跳变与欢呼是**遮挡鲁棒**的主证据——这正是针对"球进筐被挡"的冗余设计。
- 持球人：最近邻 0.4（带 5 帧滞回）+ ball-in-hand 类概率 0.3 + 姿态双手在躯干前 0.2 + 运球节拍（球上下振荡周期）0.1；持球人切换要求新持球者分数持续 > 旧者 3 帧以上。
- 挡拆：R(2+1)D pick 概率 0.3 + 几何规则（防守者路径被静止球员阻断）0.7——几何为主、模型为辅。

**时间轴融合**：以 0.5s 桶对齐所有通道；解说词与欢呼天然有 1–3s 滞后，允许的证据窗口：词命中 [t-2, t+1]、欢呼峰 [t+0.5, t+4]、比分跳变 [t, t+3]。

---

## C. 链接核实状态汇总 + 时间分类

### 已 WebFetch 核实 [F]
- https://github.com/avishah3/AI-Basketball-Shot-Detection-Tracker
- https://github.com/chonyy/basketball-shot-detection
- https://blog.roboflow.com/how-to-build-an-ai-basketball-shot-evaluator （注意：/ai-basketball-shot-evaluator 是 404，正确 URL 为此）
- https://github.com/aarnavshah12/shot-tracker（无许可证，注意授权）
- https://github.com/hkair/Basketball-Action-Recognition
- https://github.com/simonefrancia/SpaceJam
- https://github.com/SoccerNet/sn-spotting
- https://github.com/royshil/scoresight
- https://arxiv.org/abs/2209.00451（NETS）
- https://arxiv.org/abs/2508.09650（TOTNet；代码链接 AugustRushG/TOTNet 来自论文页 [S]）
- https://arxiv.org/html/2602.18966v1（Whisper Courtside Edition）

### 仅搜索确认 [S]
- https://github.com/lRomul/ball-action-spotting 、https://arxiv.org/abs/2309.06006（SoccerNet 2023 结果）
- https://arxiv.org/abs/2409.14543（TrackNetV4）、https://arxiv.org/abs/1608.03793、https://arxiv.org/abs/1912.10211（PANNs）、https://github.com/qiuqiangkong/audioset_tagging_cnn
- YAMNet：tensorflow/models research/audioset、TFHub 教程、waggle-sensor/plugin-yamnet
- https://github.com/yastrebksv/TrackNet（非官方网球版）
- 比分牌小仓库：xyk2/Scoreboard-webcam-OCR、philippdubach/tennis-vision、RenarsKokins/ScoreboardOCR
- MoViNet：arXiv:2103.11511、TFHub、HuggingFace LiteRT
- blog.roboflow.com/identify-basketball-players、universe.roboflow.com/browse/sports/basketball

### 证伪/存疑 [X]
- **Kuo Sloan 2016 "Structural Analysis of Tactics"：查无此文，勿引用。**
- NETS 无代码；Tian 2019 无代码；二者均为 tracking-data 方法而非视频方法。
- 中文社区检索（"篮球 投篮检测 开源"）仅命中 CSDN 教程级内容（YOLOv8 投篮识别带源码教程，质量一般），无高星中文仓库。搜索还提到"BallAction（腾讯开源篮球动作框架，YOLOv8+PP-Human）"——**此名未经核实，疑为搜索摘要幻觉，用前需自查**。

### 赛前可完成（hackathon 内）
1. avishah3 仓库权重 + shot-tracker 物理规则逻辑改造（**核心**）
2. YAMNet 欢呼概率曲线（10 行 TF 代码）
3. faster-whisper 词级时间戳 + 中英关键词表
4. 比分牌固定 ROI + Tesseract/模板匹配
5. hkair R(2+1)D 权重直接推理（shoot/pick/ball-in-hand 三类信号）
6. 持球人最近邻+姿态规则（自研，无现成库）
7. VLM 抽查仲裁（调 API）

### 比赛日即插即用（不改动）
- YAMNet / Whisper / MoViNet-A0 / hkair 权重 / avishah3 best.pt / Tesseract

### 不建议赛前碰
- TOTNet/TrackNetV4 篮球微调、SoccerNet 自定义标注迁移、NETS 复现、SpaceJam 重训练。

**总优先级建议**：进球判定的主证据链用「物理减速规则 + 比分牌跳变 + 解说词 + 欢呼峰」四源冗余，天然对"球进筐遮挡"免疫；出手时刻用「腕-球释放几何 + R(2+1)D shoot + 解说词」三源；持球与挡拆用规则为主、模型为辅。

Sources: 主要来源已内嵌于各表格；另见 [SoccerNet Action Spotting 官方页](https://www.soccer-net.org/tasks/action-spotting)、[Maksai CVPR 2016](https://www.openaccess.thecvf.com)、[Columbia 篮球音频事件 PDF](https://www.ee.columbia.edu/~dpwe/classes/e6820-2001-01/projects/dqzhang.pdf)。


---
*统计: 工具调用 35 次, reasoning 块 17 个*