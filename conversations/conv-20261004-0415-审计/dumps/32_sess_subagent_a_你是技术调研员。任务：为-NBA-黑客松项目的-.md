# DUMP 32 · 你是技术调研员。任务：为 NBA 黑客松项目的"画面叠加可视化"环节做全面技术调研（比赛视频上叠加箭头/色块/球员...

- session: sess_subagent_agent_8dfe4018-0201-4447-8756-f9481a36ec11
- 类型: subagent_child  父会话: sess_499f1005-984c-47a1-bc94-c5be9020f2d7
- 时间: 2026-10-04 03:37 -> 2026-10-04 03:49  消息数: 34

===== [USER @ 2026-10-04 03:37] =====

你是技术调研员。任务：为 NBA 黑客松项目的"画面叠加可视化"环节做全面技术调研（比赛视频上叠加箭头/色块/球员标注/战术解说图层）。

调研范围（用 WebSearch/WebFetch，中文+英文关键词都搜）：
1. **开源 telestrator/战术板项目**：GitHub 上篮球/足球战术可视化工具——搜 "basketball telestrator github"、"soccer tactics visualization open source"、"mplsoccer"、"kloppy"、"TacticAI (DeepMind)"、"SoccerNet action spotting visualization"、"sportslab basketball"、"basketball shot chart python"、"player tracking visualization NBA python"。每个项目给：链接/star 数/技术栈/能否画在视频帧上(还是只在俯视图)/许可证。
2. **视频叠加渲染框架**：OpenCV 帧叠加 vs Remotion(React视频) vs MoviePy vs ffmpeg drawtext/geq vs PixiJS/Canvas 实时叠加——各自适合的场景（我们需求：箭头=球员跑位轨迹线、色块=空档区域多边形高亮、球员标签圈、定格时刻的图形化强调、字幕条）。搜 "remotion sports graphics"、"video annotation overlay python"。
3. **学术论文**：arXiv/CVPR/ECCV 近年(2023-2026)的 "sports video visualization"、"tactic explanation visual"、"basketball tactic recognition visualization"、"SoccerNet challenges visualization papers"。重点找有开源代码的。
4. **成熟数据集**（供渲染或训练参考）：NBA SportVU/SportVu tracking data、Basketball tracking datasets (Zenith?)、SoccerNet (calibration/games)、BroadTrack、NBA-16、FineGym、MultiSports——各自规模/获取方式/是否含多机位。
5. **商用参考**：Second Spectrum/TrackingPlayer/Telestrator 产品的公开技术博客；ESPN/ TNT 的 Timeout with Taylor Rooks 风格战术回放是怎么做的（公开资料）。
6. **minimap/俯视图同步渲染**：如何从单广播机位生成俯视图（我们的 L2 单应标定已有）——搜 "broadcast to minimap homography basketball"。

产出：结构化 markdown 报告，含每个方向的"推荐方案+备选+理由"，标明信息源 URL。重点回答：**两周内能落地、Python 生态、能直接吃 JSON 事件数据**的视频叠加最佳技术栈是什么。不要泛泛而谈，要具体到库名和 API。

--- [ASSISTANT] ---

我将为 NBA 黑客松的“画面叠加可视化”环节做全面技术调研。先建个任务清单，然后分方向并行搜索。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）", "s) [completed, out 792 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=basketball telestrator github open source video overlay annotation) [completed, out 2040 chars]
  - ⚙ WebSearch(query=mplsoccer python library shot chart pitch visualization) [completed, out 2531 chars]

--- [ASSISTANT] ---

mplsoccer 已确认。继续搜索其他开源项目。

**tools:**
  - ⚙ WebSearch(query=TacticAI DeepMind google-research github football tactics) [completed, out 4819 chars]
  - ⚙ WebSearch(query=kloppy pyks opensource sports tracking data python kloppy) [completed, out 4641 chars]

--- [ASSISTANT] ---

继续调研。现在直接抓取 GitHub 仓库获取 star 数和许可证信息，同时搜索篮球相关项目。

**tools:**
  - ⚙ WebFetch(url=https://github.com/google-deepmind/tacticai) [completed, out 215 chars]
  - ⚙ WebSearch(query=SoccerNet action spotting calibration github code challenge) [completed, out 2625 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/google-research/tacticai) [completed, out 215 chars]
  - ⚙ WebSearch(query=sportslab basketball github tracking datasets simulation open source) [completed, out 4692 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/Sportslab/sportslab) [completed, out 215 chars]
  - ⚙ WebSearch(query=TacticAI code github repository "tacticai" open source code release) [completed, out 2898 chars]

--- [ASSISTANT] ---

TacticAI 无官方开源代码——这是重要结论。继续搜索篮球追踪可视化与视频叠加框架。

**tools:**
  - ⚙ WebSearch(query=player tracking visualization NBA python SportVU github shot chart) [completed, out 2251 chars]
  - ⚙ WebSearch(query=remotion sports graphics lower third broadcast react video) [completed, out 4478 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=SoccerTrack github soccer player tracking visualization dataset atomscott) [completed, out 3293 chars]
  - ⚙ WebSearch(query=arxiv sports video visualization tactical explanation overlay broadcast augmented 2024) [completed, out 4146 chars]

--- [ASSISTANT] ---

Sporthesia 和 SoccerNet-v3D 高度相关。深挖这两个项目的开源情况。

**tools:**
  - ⚙ WebSearch(query=Sporthesia augmenting sports videos natural language github code) [completed, out 2440 chars]
  - ⚙ WebSearch(query=SoccerNet-v3D github code 3D reconstruction broadcast replay) [completed, out 4764 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://arxiv.org/abs/2504.10106) [completed, out 601 chars]
  - ⚙ WebSearch(query=basketball tactic recognition convolutional network visualization arxiv open source) [completed, out 3545 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=coarse-to-fine basketball tactic recognition deep learning github dataset) [completed, out 4314 chars]
  - ⚙ WebSearch(query=BroadTrack broadcast sports tracking dataset basketball multi-camera) [completed, out 2354 chars]

===== [USER @ 2026-10-04 03:41] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [in_progress] 调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）
2. [pending] 调研视频叠加渲染框架（OpenCV/Remotion/MoviePy/ffmpeg/Canvas）
3. [pending] 调研学术论文（2023-2026 sports video visualization，有开源代码的）
4. [pending] 调研数据集（SportVU/SoccerNet/BroadTrack/NBA-16/FineGym/MultiSports）
5. [pending] 调研商用参考（Second Spectrum/ESPN 战术回放）
6. [pending] 调研 broadcast→minimap 单应性俯视图渲染
7. [pending] 汇总输出结构化 markdown 报告（推荐方案+备选+理由+URL）]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）", "p) [completed, out 1532 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="From Broadcast to Minimap" paper soccer homography top-view code github) [completed, out 4348 chars]
  - ⚙ WebSearch(query=video annotation overlay python library draw arrows on video opencv moviepy comparison) [completed, out 2700 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=NBA SportVU tracking data download github open dataset 2015-16 season json) [completed, out 5324 chars]
  - ⚙ WebSearch(query=FineGym MultiSports sports action detection dataset download github) [completed, out 4236 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=NBA-16 dataset basketball players tracking github Sloan "NBA players" dataset) [completed, out 3855 chars]
  - ⚙ WebSearch(query=Second Spectrum ESPN tactical replay technology player tracking broadcast graphics) [completed, out 2743 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="Timeout with Taylor Rooks" NBA on TNT tactical breakdown how made broadcast) [completed, out 3533 chars]
  - ⚙ WebSearch(query=roboflow supervision python video annotation tracker annotator video) [completed, out 2752 chars]

--- [ASSISTANT] ---

supervision 是重要发现。确认其 GitHub 详情，并继续查 pysport 生态。

**tools:**
  - ⚙ WebFetch(url=https://github.com/roboflow/supervision) [completed, out 856 chars]
  - ⚙ WebSearch(query=matplotsoccer socceraction github pysport python visualization heatmap) [completed, out 2335 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=basketball court keypoint detection homography python github broadcast camera) [completed, out 2772 chars]
  - ⚙ WebSearch(query=python basketball court drawing library matplotlib github shot chart nba api) [completed, out 3777 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://opensource.pysport.org/) [completed, out 2164 chars]
  - ⚙ WebSearch(query=BasketballNet Disney research dataset WACV 2022 github fine-grained understanding) [completed, out 3365 chars]

--- [ASSISTANT] ---

mplbasketball 是篮球专属的关键发现。确认其详情和 BASKET 数据集。

**tools:**
  - ⚙ WebFetch(url=https://github.com/ mplbasketball/mplbasketball) [completed, out 215 chars]
  - ⚙ WebSearch(query=BASKET dataset fine-grained skill estimation basketball video 4477 clips github download) [completed, out 2626 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/mplbasketball/mplbasketball) [completed, out 215 chars]
  - ⚙ WebSearch(query=ffmpeg drawtext overlay arrow highlight video sports filter geq drawbox) [completed, out 3084 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=mplbasketball github python basketball visualization court plotting library) [completed, out 3392 chars]
  - ⚙ WebSearch(query=Remotion license company free teams video rendering react pricing) [completed, out 2221 chars]

===== [USER @ 2026-10-04 03:45] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] 调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）
2. [in_progress] 调研视频叠加渲染框架（OpenCV/Remotion/MoviePy/ffmpeg/Canvas）
3. [in_progress] 调研学术论文（2023-2026 sports video visualization，有开源代码的）
4. [in_progress] 调研数据集（SportVU/SoccerNet/BroadTrack/NBA-16/FineGym/MultiSports）
5. [pending] 调研商用参考（Second Spectrum/ESPN 战术回放）
6. [pending] 调研 broadcast→minimap 单应性俯视图渲染（From Broadcast to Minimap）
7. [pending] 汇总输出结构化 markdown 报告（推荐方案+备选+理由+URL）]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）", "p) [completed, out 1642 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=PixiJS canvas html5 live sports overlay annotation drawing arrows freehand video player) [completed, out 5440 chars]
  - ⚙ WebSearch(query=TVCalib soccer camera calibration github theiner tvcalib license) [completed, out 5585 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=SoccerNet Game State Reconstruction github challenge code sn-gamestate) [completed, out 2337 chars]
  - ⚙ WebSearch(query=basketball commentary generation deep learning NCAA dataset AutoCommenter github) [completed, out 3466 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=telestrator broadcast product ChyronHego Vizrt painting sports replay circles arrows how broadcasts do it) [completed, out 3102 chars]
  - ⚙ WebSearch(query=moviepy 2.0 composite video clips ImageClip frame_transform draw overlay python) [completed, out 3933 chars]

--- [ASSISTANT] ---

最后验证几个核心仓库的 star 数和许可证信息。

**tools:**
  - ⚙ WebFetch(url=https://github.com/andrewRowlinson/mplsoccer) [completed, out 515 chars]
  - ⚙ WebFetch(url=https://github.com/SoccerNet/sn-gamestate) [completed, out 728 chars]

--- [ASSISTANT] ---

sn-gamestate 是重大发现。最后补一个商用参考——Kenny Smith 的 telestrator 环节才是 NBA 转播的标志性战术回放。

**tools:**
  - ⚙ WebSearch(query=Kenny Smith Inside the NBA telestrator replay breakdown TNT how analysts draw on screen) [completed, out 4968 chars]

--- [ASSISTANT] ---

调研完成，所有 6 个方向均已覆盖。以下是结构化报告。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "调研开源 telestrator/战术板项目（mplsoccer/kloppy/TacticAI/SoccerNet/sportslab 等）", "p) [completed, out 1669 chars]

--- [ASSISTANT] ---

# NBA 黑客松「画面叠加可视化」技术调研报告

## 核心结论（先答关键问题）

**两周内能落地、纯 Python 生态、直接吃 JSON 事件数据的最佳技术栈：**

> **OpenCV 逐帧渲染（主） + Roboflow supervision（标注器层，MIT, 51.1k★） + PIL 中文字体渲染 + ffmpeg 合并音轨（收尾）+ mplbasketball/sportypy（俯视图 minimap）**

理由：全部 MIT 许可、零许可证费用、逐帧渲染天然支持“按 frame_idx 查 JSON 事件→画图”的数据驱动模式、团队已有 OpenCV/L2 单应基础。Remotion 视觉上限更高但引入 Node 栈且 4 人以上团队要付费（$25/seat/mo 或 $0.01/render），只建议决赛阶段做片头/字幕条加分项。**特别提醒：`cv2.putText` 不支持中文，中文解说字幕必须走 PIL `ImageDraw` + `ImageFont.truetype("msyh.ttc")` → `np.array` 贴回帧，这是最常见的坑。**

---

## 方向 1：开源 telestrator / 战术板项目

| 项目 | Star | 技术栈 | 画在视频帧上？ | 许可证 | 结论 |
|---|---|---|---|---|---|
| **roboflow/supervision** | 51.1k | Python（≥3.10） | **是**（逐帧 annotate） | MIT | **首选标注层**。BoxAnnotator/LabelAnnotator/TraceAnnotator（轨迹尾迹，正好是“跑位轨迹线”需求）/VertexAnnotator/PolygonAnnotator，内置 ByteTrack，`sv.Detections` 统一吃检测结果 |
| **mplsoccer** (andrewRowlinson) | 548 | Python/matplotlib | 否（俯视图） | MIT | 足球场 9 种 pitch、arrows/heatmap/hexbin/comet lines（渐变轨迹线）、动画受 lastrow 启发但无原生动画 |
| **mplbasketball** (Sport-Performance-Lab) | 小众 | Python/matplotlib | 否（俯视图） | MIT | **篮球专属**：FIBA/NBA/NCAA/WNBA 标准场绘制 + 投篮图/tracking/热图叠加，v1.0.1（2026-01 更新），`pip install mplbasketball` |
| sportypy | 中 | Python | 否 | 开源 | 多联赛球场（含 NBA），`NBACourt()` 直接配 nba_api 投篮数据 |
| kloppy (PySport) | 高 | Python | 否（数据层） | BSD | tracking/event 数据标准化加载器（Sportec/Tracab/Metrica/StatsBomb/Opta/SkillCorner），我们自产 JSON 可参考其数据模型 |
| **SoccerNet/sn-gamestate** | 459 | Python (TrackLab) | **是**（输出 minimap mp4） | **GPL-3.0** | **最强参考管线**：YOLOv11 检测 + PRTReid 重识别/球队分类 + TVCalib 标定 + StrongSORT 跟踪 + MMOCR 号码识别 → 输出俯视 minimap 视频，一条命令 `uv run tracklab -cn soccernet` 跑通。GPL 传染——借鉴架构可以，直接抄代码进我们仓库需谨慎 |
| TacticAI (DeepMind) | — | — | — | **无官方开源** | Nature Communications 2024 / arXiv:2310.10553，几何深度学习预测+生成战术调整，利物浦专家盲测 90% 偏好。**代码未公开**，只能当叙事参考 |
| SoccerTrack (atomscott) | 数百 | Python | 部分 | 开源 | 无人机+鱼眼足球 MOT 数据集+库，含单应估计与俯视映射工具，方法论可迁移篮球 |
| matplotsoccer | — | Python | 否 | 开源 | 足球事件流可视化/热图 |

supervision 仓库：https://github.com/roboflow/supervision ｜ sn-gamestate：https://github.com/SoccerNet/sn-gamestate ｜ mplbasketball：https://github.com/Sport-Performance-Lab/mplbasketball ｜ mplsoccer：https://github.com/andrewRowlinson/mplsoccer ｜ kloppy：https://github.com/PySport/kloppy ｜ PySport 全目录（约 120 项目）：https://opensource.pysport.org ｜ TacticAI 论文：https://arxiv.org/abs/2310.10553

---

## 方向 2：视频叠加渲染框架对比

| 框架 | 箭头 | 色块多边形 | 球员标签圈 | 定格强调 | 字幕条 | 适配度 |
|---|---|---|---|---|---|---|
| **OpenCV**（推荐主力） | `cv2.arrowedLine` 原生 | `cv2.fillPoly` + ROI 内 `cv2.addWeighted` 做半透明 | `cv2.circle`+`putText`（**中文必须 PIL**） | 逐帧全控（冻结/放大/高亮环） | numpy 切片矩形 | ★★★★★ 唯一全控方案 |
| **supervision** | TraceAnnotator 尾迹 | PolygonAnnotator | LabelAnnotator | — | — | ★★★★☆ 与 OpenCV 组合用，省 60% 标注代码 |
| **ffmpeg** drawtext/drawbox/overlay/geq | 需 PNG 贴图+表达式 | drawbox 支持 alpha@0.5 | drawtext+box=1 | 难 | drawtext 最省 | ★★★☆☆ 适合**最后一步**烧字幕/合并音轨 |
| **MoviePy 2.x** | 无原生（需 PIL） | CompositeVideoClip | fl→`image_transform` 改名 | 可 | TextClip | ★★★☆☆ 2.x API 大改（`set_position`→`with_position`），逐帧性能差，适合拼接不适合主渲染 |
| **Remotion** | React 组件完美 | 完美 | 完美 | spring 动画 | 完美 | ★★★★☆ 视觉上限最高；个人/≤3人免费，公司 4+ 付费 |
| PixiJS/Canvas | Graphics 手工箭头（issue #1214） | 可 | 可 | 可 | 可 | ★★★☆☆ 透明 canvas 叠 `<video>`，适合网页交互预览，非出片 |

Remotion 定价：https://www.remotion.dev （个人/≤3人/非营利免费；Creator $25/seat/mo；自动化 $0.01/render、$100/mo 起）。ffmpeg 过滤器文档与实例：https://ffmpeg.org + https://hhsprings.bitbucket.io 。MoviePy 2.x 文档：https://zulko.github.io/moviepy 。PixiJS Graphics：https://pixijs.com （配 npm `perfect-arrows` 画箭头头）。

**推荐架构（数据驱动 DSL）**：定义统一 overlay 指令 JSON（`{frame_range, type: arrow|polygon|tag|freeze|lower3rd, coords, color, easing}`），渲染器逐帧查表绘制——换比赛视频只需换事件 JSON，正好满足“10.10 抽签换视频即可跑”的红线要求。

---

## 方向 3：学术论文（2022-2026，标注开源状态）

| 论文 | 年份/venue | 核心内容 | 开源 |
|---|---|---|---|
| **SoccerNet GSR: End-to-End Athlete Detection and Tracking on a Minimap** | CVPR 2024 CVSports | 广播视频→minimap 游戏状态重建基准（200 标注片段、GS-HOTA 指标） | **是**（sn-gamestate, GPL-3.0） |
| **From Broadcast to Minimap**（Golovkin et al., Spark 公司） | 2025.04, CVPR 2025 挑战冠军 | GSR SOTA：检测+跟踪+标定→俯视 | **否**（工业界未开源），但 baseline 就是 sn-gamestate |
| **SoccerNet-v3D** | CVPR 2025, arXiv:2504.10106 | 广播回放 3D 场景理解（标定/深度/重建） | 声称代码+权重+数据可用（SoccerNet org 内） |
| **Sporthesia** | IEEE VIS 2022, arXiv（被引 65） | 视频+自然语言解说→**增强视频叠加**，与我们的 analyze+visualize+narrate 合流最像 | 否（项目页 ssxiexiao.github.io 无代码链接） |
| **TVCalib** | WACV 2023 | 广播相机自标定（可微重投影误差），SoccerNet-Calibration SOTA | **是**（github.com/mm4spa/tvcalib；衍生 PnLCalib/stuFieldReg 为 MIT） |
| Basketball Tactics Analysis Based on Improved OpenPose | 2026 | 广播比赛片段标注的战术分类数据集 | 论文级 |
| AI-Generated Game Commentary: A Survey | arXiv 2506.17294 (2025) | 体育 AI 解说全景综述（含篮球） | 综述 |
| BH-Commentary | 2024 | 描述性篮球集锦解说数据集 | 论文 |
| Leveraging Contextual Cues for Basketball Commentary | Google Research | 25 场 NCAA + play-by-play + 兴奋度标注 | 数据流传于学界 |

arXiv SoccerNet-v3D：https://arxiv.org/abs/2504.10106 ｜ Sporthesia：https://arxiv.org/abs/2208.02957 ｜ 解说综述：https://www.arxiv.org/pdf/2506.17294v1

---

## 方向 4：数据集（渲染/训练参考）

| 数据集 | 规模 | 内容 | 获取 | 多机位 | 对我们的用处 |
|---|---|---|---|---|---|
| **NBA SportVU 2015-16** | 628-636 场常规赛 | 每场 10-25MB JSON，25Hz moments 数组（球员+球 x,y,z） | github.com/linnea7/BasketballData、github.com/seanjtaylor/SportVU | 否（6 相机光学融合，无原始视频） | **验证渲染器**：真实 NBA tracking JSON 驱动轨迹动画；2016 后 NBA 关闭公开原始数据，这是最后公开赛季 |
| NBA-16 | 49,628 条 12 秒序列 | 200 场 15/16 赛季球员+球轨迹 | 随 MemoNet 等轨迹预测论文 repo | 否 | 跑位轨迹预测/回放测试 |
| MultiSports (CVPR 2021) | 4 项运动 | **含篮球**多人时空动作检测（bbox+动作） | github.com/MCG-NJU/MultiSports、OpenDataLab | 否 | 最贴近“广播机位篮球动作检测”的公开标注 |
| BASKET (arXiv:2503.20781) | **4,477 小时**、32,232 名球员 | 5 粗类 20 细类篮球技能 | 项目页 sites.google.com/cs.unc.edu/basket | 否 | 技能/动作识别训练或预训练参考 |
| BASKET-Multiview | — | 多视角篮球场景 + SMPL 网格 | humansensinglab.github.io/basket-multiview | **是** | 3D 姿态参考 |
| SoccerNet 全家桶 | 500 场足球 | games/calibration/tracking/GSR/challenges 全公开 | github.com/SoccerNet | 部分（GSR 多视角同步） | 标定与 minimap 管线的训练范式 |
| FineGym (CVPR 2020) | 体操细粒度 | 层级动作标注 + 20 模型预提取特征 | github.com/sdolivia/FineGym | 否 | 细粒度动作分层的标注 schema 参考 |
| BroadTrack | 足球 | 广播相机跟踪框架（**非篮球**，勿混淆） | 论文 | — | 方法论参考 |
| SkillCorner opendata / Metrica sample | 10 场/样例 | 足球广播 tracking | github（MIT） | 否 | kloppy 教程素材 |

SportVU 主源：https://github.com/linnea7/BasketballData ｜ MultiSports：https://github.com/MCG-NJU/MultiSports ｜ BASKET：https://sites.google.com/cs.unc.edu/basket ｜ FineGym：https://github.com/sdolivia/FineGym

---

## 方向 5：商用参考

- **Chyron PAINT**——行业标准的 illustrated replay/telestration 工具（20 年历史）：4K 三通道回放服务器 + 触摸屏手绘，新版本带 AI 自动回放与自动跟踪标注。这就是“箭头/圆圈画在回放上”的商业实现范式。https://www.broadcastprome.com（PAINT 9.8, 2024-09）＋ 竞品 Vizrt；telestrator 专利 US7928976B2（https://patents.google.com/patent/US7928976B2/en）
- **Second Spectrum**——NBA 官方球员追踪（2016 起全部球馆装机），2025 被 Genius Sports 收购；ML+CV 追踪每名球员供教练与转播图形。https://www.switt.ch 案例研究
- **风格澄清（重要）**：用户提到的 "Timeout with Taylor Rooks" 经查证是 Bleacher Report/SNY 的**球员访谈节目，不是战术回放**（https://press.amazonmgmstudios.com）。真正要模仿的 NBA 战术拆解标杆是 **TNT Inside the NBA 里 Kenny Smith 的 "Big Screen" telestrator 环节**——分析师在回放上画箭头/圆圈/跑位路线拆解挡拆与防守轮转（https://www.tntdrama.com/theinsidestory、https://atticusreview.org/this-viewer-inside-the-nbas-big-screen）。做 demo 时叙事应对标后者
- 轻量 telestration 产品 UX 参考：Hudl（https://support.hudl.com）、Once Sport Analyser（https://once.sport/help/analyser）、Clip2Coach——箭头/聚光/区域/文本四件套即业界通用功能集

---

## 方向 6：Broadcast → Minimap 俯视图同步渲染

我们已有 L2 单应标定，此方向是“如何接上渲染”：

- **映射核心**（OpenCV 原生即可）：球场关键点 → `cv2.findHomography` → 每帧 `cv2.perspectiveTransform` 球员脚点像素坐标 → 俯视图坐标；反向 `warpPerspective` 可把俯视图贴回视频角落做 picture-in-picture minimap
- **sn-gamestate（GPL-3.0）**：完整的 标定(TVCalib)→跟踪→minimap 渲染→输出 mp4 参考实现，直接照抄流程图
- **TVCalib**（github.com/mm4spa/tvcalib，WACV 2023）：广播相机自标定，适配 SoccerNet-Calibration；篮球场线 fewer but 同理——**注意篮球场关键点远少于足球场，我们已有的 L2 人工标定反而更稳，不建议临时换 TVCalib**
- **From Broadcast to Minimap**（2025，Spark，未开源）：GSR SOTA 思路参考
- **训练数据**：Roboflow Universe 有 basketball court keypoint 检测数据集（约 1,450 张，免费 API + `pip install inference-sdk`），可用于自动标定微调（https://universe.roboflow.com）
- 开源足球全管线参考 Field_Fusion（player tracking + homography 俯视映射）

---

## 最终推荐与两周落地路线

**推荐方案**（每方向：推荐 + 备选 + 理由）：

1. **叠加渲染**：推荐 OpenCV 逐帧 + supervision annotator；备选 ffmpeg 贴图流（快糙猛）、Remotion（决赛视觉加分）。理由：全控、MIT、与现有 Python CV 管线同进程
2. **俯视图/minimap**：推荐 mplbasketball/sportypy 画 NBA 场 + `warpPerspective` PiP 贴回；备选 mplsoccer（需自换球场模板）。理由：篮球原生、MIT
3. **中文文本**：推荐 PIL ImageDraw + 系统字体；备选最终 ffmpeg `drawtext`（fontfile 指定中文字体）。理由：cv2.putText 中文乱码
4. **音轨**：cv2.VideoWriter 无音频，最后 `ffmpeg -i silent.mp4 -i original.mp4 -map 0:v -map 1:a -c copy` 找回
5. **数据驱动**：定义 overlay-DSL JSON（时间轴+图元+样式），渲染器只认 DSL——满足“换视频即可跑”

**两周排期**：D1-2 DSL schema 与 JSON 事件对齐 → D3-5 OpenCV 渲染器四大图元（箭头/多边形色块/标签圈/字幕条）+ PIL 中文 → D6-8 定格强调效果 + L2 单应接 minimap PiP → D9-10 supervision TraceAnnotator 集成、火箭/独行侠队色统一 → D11-14 与 narrate 字幕时间码同步、批量渲染 CLI、可选 Remotion 片头

**许可证红线**：supervision/mplsoccer/mplbasketball/sportypy 全 MIT 可商用；sn-gamestate GPL-3.0 只借鉴不抄码；Remotion ≤3 人免费（我们够用但要注意）；MoviePy MIT。

Sources: [PySport 开源目录](https://opensource.pysport.org) / [roboflow/supervision](https://github.com/roboflow/supervision) / [SoccerNet/sn-gamestate](https://github.com/SoccerNet/sn-gamestate) / [mplbasketball](https://github.com/Sport-Performance-Lab/mplbasketball) / [kloppy](https://github.com/PySport/kloppy) / [TacticAI arXiv](https://arxiv.org/abs/2310.10553) / [SoccerNet-v3D](https://arxiv.org/abs/2504.10106) / [TVCalib](https://github.com/mm4spa/tvcalib) / [SportVU 数据](https://github.com/linnea7/BasketballData) / [seanjtaylor/SportVU](https://github.com/seanjtaylor/SportVU) / [MultiSports](https://github.com/MCG-NJU/MultiSports) / [BASKET](https://sites.google.com/cs.unc.edu/basket) / [FineGym](https://github.com/sdolivia/FineGym) / [Remotion 定价](https://www.remotion.dev) / [Chyron PAINT](https://www.broadcastprome.com) / [Inside the NBA](https://www.tntdrama.com/theinsidestory) / [mplsoccer](https://mplsoccer.readthedocs.io) / [sportypy](https://github.com/sportypy/sportypy) / [MoviePy](https://zulko.github.io/moviepy) / [ffmpeg 过滤器实例](https://hhsprings.bitbucket.io)


---
*统计: 工具调用 53 次, reasoning 块 27 个*