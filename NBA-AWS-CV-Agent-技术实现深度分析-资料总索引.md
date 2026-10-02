# NBA-AWS-CV-Agent 技术实现深度分析 — 资料总索引

> 配套主报告：《NBA-AWS-CV-Agent-技术实现深度分析-主报告.md》
> 快照时间：2026-10-02（GitHub star 数均为当日 API 同一时刻抓取，复查请重抓）

---

## 1. 检测 / 追踪 / 姿态（代码与权重）

| 资源 | 链接 | 备注 |
|---|---|---|
| ultralytics（YOLO11/26/27 + 内置 ByteTrack/BoT-SORT） | https://github.com/ultralytics/ultralytics | 62,139★ AGPL-3.0，2026-10-01 活跃 |
| Ultralytics track 官方文档 | https://docs.ultralytics.com/modes/track/ | `tracker="bytetrack.yaml"` 一行切换 |
| Ultralytics 官方博客：YOLO 目标跟踪指南 | https://www.ultralytics.com/zh/blog/a-guide-on-tracking-moving-objects-in-videos-with-ultralytics-yolo-models | ByteTrack 拥挤场景优、BoT-SORT 适合不规则运动 |
| Ultralytics 论坛：追踪 ID 断裂问题串 | https://forum.ultralytics.com/t/yolo-face-detection-and-tracking-in-video/984 | 出画重回=新 ID 的官方回应（persist=True 只保帧间连续） |
| ByteTrack 原仓库 | https://github.com/FoundationVision/ByteTrack | 6,715★ MIT，2024-06-19 停更 |
| MMPose | https://github.com/open-mmlab/mmpose | 7,939★ Apache-2.0，2025-08 后放缓 |
| RTMPose 项目页（model zoo 全表） | https://github.com/open-mmlab/mmpose/tree/main/projects/rtmpose | RTMPose-m 75.8 AP / RTMW Cocktail14 全表 |
| rtmlib（免 mmcv 部署 RTMPose/DWPose/RTMO/RTMW） | https://github.com/Tau-J/rtmlib | ONNX 直接跑，冲刺期推荐 |
| RTMPose 论文 | https://arxiv.org/abs/2303.07399 | SimCC 坐标分类 codec |
| DeepWiki：MMPose/RTMPose 源码导览 | https://deepwiki.com/open-mmlab/mmpose/7.1-rtmpose | 各档位参数/FLOPs/FPS 表 |
| CVAT | https://github.com/cvat-ai/cvat | 16,844★ MIT，活跃；AI 预标注+人工修正 |
| 7 款姿态模型横评（中文） | https://blog.csdn.net/weixin_43025151/article/details/162805165 | YOLO-pose / RTMO / RTMPose / DWPose 对比口径表 |

## 2. 球场标定（核心风险区）

| 资源 | 链接 | 备注 |
|---|---|---|
| DeepSportRadar Camera Calibration Challenge | https://github.com/DeepSportradar/camera-calibration-challenge | 基线：DeepLabv3 分割 20 线→交点>5→cv2.calibrateCamera→否则回退均值；MSE 592cm(test)/490cm(challenge) |
| DeepSportradar-v1 论文（MMSports'22） | https://ar5iv.arxiv.org/html/2208.08190 | 728 视角 FIBA 数据集；4 任务含球 3D 定位/ReID |
| TVCalib（WACV'23）项目页 | https://mm4spa.github.io/tvcalib | 可微目标函数学相机姿态+焦距，免关键点对应 |
| TVCalib 论文 | https://arxiv.org/abs/2207.11709 | SoccerNet-Calibration 第 2 名 |
| Springer 综述章节：CV for Sports Analytics（场地注册一节） | https://link.springer.com/chapter/10.1007/978-981-96-1445-5_2 | 关键点法/无关键点法/时序细化方法谱系 |
| 篮球场地映射+追踪教学仓库 | https://github.com/sketscripter/Computer-vision-basketball-court-mapping-and-player-tracking | 关键点法参考 |
| roboflow/sports 工具集 | https://github.com/roboflow/sports | 标定/追踪/球衣识别的参考实现 |

## 3. 篮球分析整机管线（可抄架构）

| 资源 | 链接 | 备注 |
|---|---|---|
| Roboflow：检测-追踪-识别 NBA 球员完整管线 | https://blog.roboflow.com/identify-basketball-players/ | RF-DETR + SAM2 + SigLIP 聚类 + SmolVLM2 号码 OCR；Colab 开源；T4 实测 1–2 FPS |
| basketball_analysis（YOLO+OpenCV 整机） | https://github.com/poseidonyash/basketball_analysis | 队伍颜色分类/球场关键点/传球检测，含训练 notebook |
| BasketTracking | https://github.com/Basket-Analytics/BasketTracking | 75★，经典 CV+深度混合 |
| AI-ML-CV-NBA-Basketball-Analytics | https://github.com/RidwanHaque/AI-ML-CV-NBA-Basketball-Analytics-System | 俯视战术图+速度/距离/传球指标 |
| 生态规模快照 | GitHub 检索 `basketball computer vision tracking` | **total_count=83（2026-10-02），头部仅 75★** |

## 4. 姿态/指标的体育实证

| 资源 | 链接 | 备注 |
|---|---|---|
| MDPI Sensors 2025：RTMPose 无标记动捕 3×3 篮球 | https://www.mdpi.com/1424-8220/25/13/4003 | 8 机位 60fps；CV<5%、ICC 0.97–1.00；作者承认未测正式比赛遮挡 |
| SPONET 摘要（同上） | https://www.sponet.de/sponet/Record/4094165 | 备用入口 |

## 5. NBA×AWS / Second Spectrum 指标口径

| 资源 | 链接 | 备注 |
|---|---|---|
| NBA×AWS AI 增强球迷体验（含 Gravity/Defensive Box Score/EP 公式拆解） | https://www.thenextgentechinsider.com/posts/nba-and-aws-boost-fan-experience-with-ai | 第三方拆解：Gravity=Σexp(−λd) 核、EP=zone_FG%×(1−α·C_def)(1+β·B_rel)，α≈0.45/β≈0.12 系作者推断值 |
| note.com：NBA 数据与 AI 追踪技术详解（日文/英文） | https://note.com/usk_sportsbiz/n/n50d6c1f8c8f7 | Gravity 定义：60fps 光学追踪下持球/无球防守注意；Play Finder=Bedrock+SageMaker |
| Betting News：Gravity 指标入门 | https://affiliates.bettingnews.com/articles/nba/intro-to-gravity-the-nbas-newest-metric-how-to-use-it/ | 四象限拆分（on/off × interior/perimeter）+ gravity minutes/average gravity |
| The Athletic（Partnow）：shot quality 体系 | https://theathletic.com/2351786/2021/01/29/nba-introduction-to-shot-quality-and-expected-results-seth-partnow/ | qSQ/qSI/qSP 输入因子最权威公开描述；~90% 球队订阅 Second Spectrum 高级服务 |
| CourtShare：xPTS（篮球 xG）开源方法论 | https://court-share.com/luma/papers/introducing-xpts | EPV/qSQ/EPAA 三条先行谱系对比，bin 设计思想可直接借用 |
| Corner 3s 博弈论文（arXiv 2105.12785） | https://ar5iv.arxiv.org/html/2105.12785 | 用 qSQ 做"得分期望=f(最近防守距离)"的范例 |
| Basketball Glossary：Shot Quality | https://basketball-glossary-en.site/terms/shot-quality.html | 防守距离分桶（6+/4-6/2-4/<2ft）与 C&S vs pull-up 差 5–10pp |
| stats.nba.com tracking dashboards | https://www.nba.com/stats | 防守距离分桶命中率=代理模型校准锚点 |

## 6. Awesome 索引与数据集

| 资源 | 链接 | 备注 |
|---|---|---|
| awesome-soccer-analytics（632★，足球为主） | https://github.com/matiasmascioto/awesome-soccer-analytics | 篮球缺同级索引——信息过载度低，生态早期 |
| AtomScott/awesome-sports-analytics | https://github.com/AtomScott/awesome-sports-analytics | 39★ |
| wywyWang/Awesome-Sports-Analytics（论文清单） | https://github.com/wywyWang/Awesome-Sports-Analytics | 22★，体育分析论文谱系 |
| Roboflow Universe 篮球数据集 | https://universe.roboflow.com | ball/rim/number/court keypoints 公开数据集与权重 |

## 7. 本报告使用的检索式（可复现）

```
# Web 搜索
"YOLO11 ultralytics sports player detection tracking ByteTrack built-in 2025"
"RTMPose RTMW MMPose wholebody pose estimation real-time 2025 basketball sports"
"single camera basketball court calibration homography broadcast video DeepSportRadar challenge"
"NBA AWS \"Inside the Game\" Gravity shot difficulty metric Second Spectrum how calculated"
"TVCalib sports field registration broadcast camera pan tilt zoom per-frame homography basketball"
"Second Spectrum quantified shot quality qSQ shot difficulty model closest defender distance"
"basketball broadcast player tracking open source team classification jersey color ReID github roboflow sports"
"RTMW wholebody DWPose vs RTMPose-m accuracy occlusion crowded scene comparison"

# GitHub API（star 快照）
https://api.github.com/search/repositories?q=basketball+computer+vision+tracking&sort=stars&order=desc&per_page=12   → total_count=83
https://api.github.com/search/repositories?q=awesome+sports+analytics&sort=stars&order=desc&per_page=10            → total_count=10
https://api.github.com/repos/ultralytics/ultralytics      → 62,139★ AGPL-3.0 push 2026-10-01
https://api.github.com/repos/FoundationVision/ByteTrack   → 6,715★ MIT push 2024-06-19
https://api.github.com/repos/open-mmlab/mmpose            → 7,939★ Apache-2.0 push 2025-08-04
https://api.github.com/repos/cvat-ai/cvat                 → 16,844★ MIT push 2026-10-01
```

## 8. 工作区内部资料（本项目已有，优先复用）

| 文件 | 内容 |
|---|---|
| `人体骨骼与球路预判-全渠道技术检索.md` | TrackNet 家族 / WASB-SBDT 球跟踪 / 落点预判——§球检测直接采用 |
| `技术路线全景与决策文档.md` | Annotation JSON 总线、D1–D8 假设门禁、十大技术难题 |
| `深度赛场黑客松-赛事分析与技术实现路径报告.md` | 赛事口径与评分背景 |
| `annotation_spec.md` | 标注规范 |
| `_annot/work/tracks.jsonl` | 已跑通的 检测+追踪+kpts17 输出（frame/t/players 格式） |
| `_annot/out/yolo_export/labels/` | YOLO 格式标注（class 0 = player，归一化 xywh） |

---

*索引完。若官方页面更新（尤其 ultralytics 主线已到 YOLO26/27），复查时重抓 GitHub API 快照对比。*
