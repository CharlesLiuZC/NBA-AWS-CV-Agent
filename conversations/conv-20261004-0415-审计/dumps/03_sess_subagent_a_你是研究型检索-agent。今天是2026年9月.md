# DUMP 03 · 你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_02044d49-34b2-4021-b679-b75d2ed66e2a
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-09-29 00:42 -> 2026-09-29 00:42  消息数: 3

===== [USER @ 2026-09-29 00:42] =====

你是研究型检索 agent。今天是2026年9月29日。请用 WebSearch 和 WebFetch 做"very thorough"级别的全网检索（以 GitHub 为主），并用 WebFetch 打开关键 GitHub 仓库页面核实其真实存在、活跃度和大致内容。

【背景】一个 12 小时黑客松：输入一段 NBA 比赛直播画面视频（单机位普通转播画面，休斯顿火箭/达拉斯独行侠进攻回合，约48秒，1080p/720p 30fps 左右），用 AI Agent 自动产出"叠加了数据可视化与战术标注的解说视频"：球员实时位置标注、跑动轨迹、战术区域、出手轨迹/球路、投篮难度(预期命中率)、防守压力、高光定格+放大等，也可配语音解说。部署在 AWS 上（可用 GPU 实例如 g4dn/g5）。需要筛选出在 12 小时内能真正集成落地的开源方案。

【检索与核实清单】
1. 球员/篮球检测+多目标跟踪：Roboflow 的 sports 仓库（basketball 示例）、ultralytics YOLO11/YOLO26?、RF-DETR、supervision 库（ByteTrack/BoT-SORT、标注工具）。核实仓库 URL、是否含 basketball notebook/示例。
2. 篮球场关键点检测 + 单应变换映射到 2D 战术图：搜 "basketball court keypoint detection github"、"court detection homography basketball github"、"roboflow basketball court detection" 等，找出可用模型/仓库。
3. 体育视频数据集与跟踪基准：SportsMOT（篮球/排球/足球）、DeepSportradar（篮球多机位）、SoccerNet Game State Reconstruction（GSR）挑战赛与其开源方案、TrackNetV2/V3（小球跟踪）、narya、soccertrack 等，评估哪些有篮球单机位可用代码。
4. 姿态估计：RTMPose/MMPose、MediaPipe BlazePose、ViTPose、Sapiens、RTMO——哪个适合对转播画面里的多人做实时骨骼点（用于投篮姿势/起跳高度/防守姿态分析）。GitHub 仓库核实。
5. 行为/战术理解：group activity recognition（volleyball/basketball group activity 数据集与代码）、动作识别 SlowFast/VideoMAE、搜 "basketball action recognition github"、"basketball play classification github"、"pick and roll detection github"、"possession detection basketball github"。
6. 投篮检测/投篮质量：搜 "basketball shot detection github"、"shot quality basketball github"（商业产品 ShotQuality 有无开源复刻）。
7. 球衣号码识别：搜 "jersey number recognition github"。
8. 视频叠加/可视化管线：OpenCV/FFmpeg 把标注画到视频上的成熟做法、supervision 的 annotate、搜 "sports video overlay python github"、"broadcast graphics overlay open source"；高光定格放大效果的实现思路。
9. 集集成的体育分析综合项目：搜 "basketball analytics open source github"、"nba video analysis github"、"tactical analysis video github"，找 2024-2026 年活跃的综合项目。
10. 解说生成相关开源：搜 "sports commentary generation github"、"play-by-play commentary LLM github"、"SoccerNet captioning github"。

【输出要求】返回结构化中文报告：按"管线环节 → 推荐仓库/方案"组织；每个仓库给出 URL、star 数量级、最近是否活跃、许可证、能否在 12 小时黑客松里快速用起来（可直接用/需改造/仅参考）；明确推荐一条"最小可行"组合和一条"进阶"组合。所有链接必须是核实过真实存在的。


---
*统计: 工具调用 0 次, reasoning 块 0 个*