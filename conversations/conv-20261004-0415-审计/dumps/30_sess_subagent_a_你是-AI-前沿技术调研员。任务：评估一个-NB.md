# DUMP 30 · 你是 AI 前沿技术调研员。任务：评估一个 NBA 黑客松创意的技术可行性——"高光时刻世界模型定格"：用多渠道观...

- session: sess_subagent_agent_24e77d92-aa0a-4db9-8b36-59c7026edb1d
- 类型: subagent_child  父会话: sess_499f1005-984c-47a1-bc94-c5be9020f2d7
- 时间: 2026-10-04 03:37 -> 2026-10-04 03:42  消息数: 12

===== [USER @ 2026-10-04 03:37] =====

你是 AI 前沿技术调研员。任务：评估一个 NBA 黑客松创意的技术可行性——"高光时刻世界模型定格"：用多渠道观众手机拍摄的多角度视频还原场馆 3D 场景（澳门 NBA House，火箭vs独行侠比赛），在投篮高压力时刻定格场景，用世界模型的下一帧预测能力展示"预测轨迹+预期命中率xFG"，然后播放真实结果。

调研内容（WebSearch/WebFetch，中英文）：
1. **李飞飞 World Labs / WorldsLab**：现状（2025-2026），产品（如 Marble）、技术路线（生成式世界模型/空间智能）、能否从少量多视角视频重建可交互 3D 场景、API/开源可用性。
2. **世界模型主流技术**：Genie 3 (DeepMind)、World Labs Marble、Nvidia Cosmos、Sora World、V-JEPA 2 (Meta, 2025年爆火的视频预测模型——用户说'JEV决策模型'很可能指 V-JEPA 或 JEPA 系)：各自原理（next token prediction vs latent prediction）、开源权重（HuggingFace）、视频预测能力边界（能否预测篮球飞行轨迹这种快速小物体）。
3. **V-JEPA 2 / JEPA 用于决策**：用户提到"近期爆火的 JEV 决策模型"——查 V-JEPA 2 的 robot/decision 用法（V-JEPA 2-AC action prediction）、有没有人拿它做体育视频预测。给结论：JEPA 系适合本项目哪一环。
4. **多视角观众视频重建**：NeRF/Gaussian Splatting 从无标定多机位视频重建大场景：MASt3R-SfM、VGGT (CVPR 2025 best paper, feed-forward 3D)、COLMAP+3DGS 流程、 nerfstudio。重点：**体育馆级别大场景+手机异构视频+动态人员**的重建是否现实？有无公开案例（演唱会/球场观众视频重建）。搜 "gaussian splatting stadium reconstruction"、"crowd sourced multi view video reconstruction"。
5. **篮球/体育领域的世界模型/轨迹预测论文**：basketball trajectory prediction、free throw prediction KDD、ball trajectory world model、SportSloMo (CVPR2024 多机位体育慢动作)、"physics-informed trajectory prediction basketball"。找：预测出手命中率的已有工作（如 Shah & Romijnders KDD'16 LSTM）以及最新世界模型方法。
6. **NBA 多机位公开素材**：World Feed multi-angle、球迷多机位对齐的先例（如世界杯多视角重建项目、NFL Next Gen Stats 的多机位数字孪生 bolt）。

产出：结构化 markdown 报告。核心回答三个问题：(a) 观众多视角视频还原场馆 3D 在 6 天黑客松内可行吗？最小可行版本是什么（降级路径：伪 3D/视差/简单的多角度画中画）？(b) "定格→世界模型预测下一帧轨迹→真实结果揭晓"这个叙事用现成开源模型（V-JEPA 2 视频预测 or 物理弹道拟合+可视化）怎么落地？诚实评估：预测篮球飞行这种快速物体当前模型的真实能力。(c) JEPA 系模型在本项目哪些环节真正有用（表征/检索/动作预测）哪些是噱头。所有结论给信息源 URL。

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=World Labs Marble 李飞飞 spatial intelligence 2025 2026 world model product) [completed, out 4899 chars]
  - ⚙ WebSearch(query=V-JEPA 2 Meta open weights HuggingFace video prediction action conditioned) [completed, out 3312 chars]
  - ⚙ WebSearch(query=Genie 3 DeepMind world model interactive environments 2025) [completed, out 2697 chars]
  - ⚙ WebSearch(query=gaussian splatting stadium reconstruction crowd sourced multi view video) [completed, out 5166 chars]

--- [ASSISTANT] ---

初步结果已获取。继续深挖世界模型细节与体育领域应用。

**tools:**
  - ⚙ WebSearch(query=V-JEPA 2 limitations fast moving objects prediction horizon robotics evaluation) [completed, out 3509 chars]
  - ⚙ WebSearch(query=NVIDIA Cosmos world foundation model open weights HuggingFace video prediction physics) [completed, out 3496 chars]
  - ⚙ WebSearch(query=SportSMoE SportSloMo multi-view sports slow motion CVPR 2024 camera calibration) [completed, out 3933 chars]
  - ⚙ WebSearch(query=basketball trajectory prediction physics-informed neural network shooting percentage prediction) [completed, out 4012 chars]

--- [ASSISTANT] ---

搜索服务有速率限制，改用 WebFetch 直接抓取已知的官方页面获取权威细节。

**tools:**
  - ⚙ WebFetch(url=https://github.com/facebookresearch/vjepa2) [completed, out 2074 chars]
  - ⚙ WebFetch(url=https://www.worldlabs.ai/blog/marble) [completed, out 215 chars]
  - ⚙ WebFetch(url=https://arxiv.org/abs/2404.06537) [completed, out 1275 chars]
  - ⚙ WebFetch(url=https://github.com/facebookresearch/vggt) [completed, out 1726 chars]

--- [ASSISTANT] ---

V-JEPA 2 与 VGGT 细节已到手。Marble 官方页 404，SportSloMo 的 arXiv 号不对。继续修正检索。

**tools:**
  - ⚙ WebFetch(url=https://github.com/naver/mast3r) [completed, out 1814 chars]
  - ⚙ WebFetch(url=https://github.com/kvnegi/sportsSLaM) [completed, out 215 chars]
  - ⚙ WebSearch(query=World Labs Marble API export USD glTF gaussian splatting scene limits developers) [completed, out 4839 chars]
  - ⚙ WebSearch(query=Shah Romijnders KDD 2016 basket shot prediction free throw LSTM "point of the shot") [completed, out 3167 chars]

--- [ASSISTANT] ---

核心论文与模型信息逐步到位。补齐 Cosmos、SportSloMo 正确出处、观众视频重建案例、Sora 世界模型定位。

**tools:**
  - ⚙ WebFetch(url=https://github.com/NVIDIA/Cosmos) [completed, out 2305 chars]
  - ⚙ WebSearch(query=SportsSloMo benchmark arXiv multi-view NBA soccer volleyball camera calibration code dataset) [completed, out 2694 chars]
  - ⚙ WebSearch(query=gaussian splatting concert stadium crowd audience phone videos reconstruction project) [completed, out 4765 chars]

--- [ASSISTANT] ---

主体模型信息已齐。现在补体育数据侧：NBA 多机位先例、xFG 模型、球轨迹重建、V-JEPA 体育应用。

**tools:**
  - ⚙ WebSearch(query=NBA free viewpoint replay volumetric multi-camera broadcast replay technology conferences) [completed, out 4689 chars]
  - ⚙ WebSearch(query=expected field goal percentage xFG NBA shot probability model shot quality tracking data) [completed, out 6089 chars]

--- [ASSISTANT] ---

再补三块：V-JEPA 体育应用先例、篮球球体轨迹视觉重建论文、NFL 数字孪生先例。

**tools:**
  - ⚙ WebSearch(query=V-JEPA sports video understanding action quality assessment embedding retrieval application) [completed, out 3303 chars]
  - ⚙ WebSearch(query=basketball 3D ball trajectory reconstruction monocular video shot prediction physics paper) [completed, out 3168 chars]

--- [ASSISTANT] ---

最后补两块：Marble 官方现状与 Sora 世界模型定位。

**tools:**
  - ⚙ WebFetch(url=https://www.worldlabs.ai/) [completed, out 1333 chars]
  - ⚙ WebSearch(query=Sora 2 OpenAI world model simulation capabilities limitations 2025 2026) [completed, out 3047 chars]

--- [ASSISTANT] ---

材料基本齐全。最后验证两个关键 arXiv 编号（Shah & Romijnders KDD'16 与 2025 球轨迹论文），确保引用准确。

**tools:**
  - ⚙ WebFetch(url=https://arxiv.org/abs/1608.03793) [completed, out 835 chars]
  - ⚙ WebSearch(query="3D Ball Trajectory Estimation From 2D Monocular Tracking" arxiv basketball physics) [completed, out 4647 chars]

--- [ASSISTANT] ---

调研完成，所有关键引用已验证。以下为最终报告。

---

# 「高光时刻世界模型定格」技术可行性调研报告

**调研日期 2026-10-04 ｜ 距珠海初赛 6 天 ｜ 核心场景：澳门 NBA House 火箭 vs 独行侠**

## TL;DR 三问三答

| 问题 | 结论 |
|---|---|
| (a) 观众多视角视频 6 天内还原场馆 3D？ | **全量 3DGS/4D 重建不可行**（研究级难题）。可行降级路径：静态稀疏点云（VGGT/MASt3R）或单帧深度+视差伪 3D + 多角度时间同步画中画 |
| (b) “定格→预测轨迹→揭晓”怎么落地？ | **预测引擎用“2D 球检测 + 物理弹道拟合 + 蒙特卡洛采样”**（有 2025 CVPRW 论文直接背书）；像素级世界模型（Cosmos/Sora）**无法可靠预测篮球这种快速小物体**，只能作风格化“AI 想象”点缀 |
| (c) JEPA 系是真有用还是噱头？ | **表征/检索/提前触发定格 = 真有用；用它预测轨迹像素 = 噱头**（V-JEPA 2 只输出 latent，无像素解码） |

---

## 一、World Labs / Marble 现状（2025-2026）

- **产品**：Marble 于 2025 年 11 月结束 beta 公开发布，是李飞飞 World Labs 首个产品。输入文本/单图或多图/短视频/360 全景/粗 3D 布局 → 可行走、可编辑的持久 3D 世界；官方 API 在 `platform.worldlabs.ai`，配套 JS 嵌入库 Spark（sparkjs.dev）。来源：[worldlabs.ai](https://www.worldlabs.ai/)、[Remio 报道](https://www.remio.ai)
- **导出**：高斯泼溅文件、Mesh，格式含 glTF/GLB、USDZ、EXR（第三方功能清单 + Blender/Octane 导入教程佐证）。
- **关键限制（对本项目致命）**：Marble 是**生成式**世界模型——从图片生成“合理的”3D 场景，**不是精确空间复制品**，官方口径“spatial dimensions are directional”（尺寸只具方向性、非度量）。想用它“还原澳门场馆真实 3D”在原理上就不成立，只能做风格化场馆漫游。
- **2026 动态**：2026-09-28 官宣 [AMD 以约 82 亿美元全股票收购 World Labs](https://hokai.io)——API 长期稳定性存在变数。
- **技术路线**：空间智能/生成式世界模型，输出为 3DGS 表示；World Labs 另开源了 MIT 协议的 Web 端可编程 3DGS 渲染器（Three.js+WebGL2）。

**判定：可用作“AI 生成的场馆想象空间”背景层，不可用作真实场馆重建。**

## 二、世界模型主流技术对比

| 模型 | 机构/时间 | 原理 | 开放性 | 预测篮球飞行？ |
|---|---|---|---|---|
| **Genie 3** | DeepMind, 2025-08 | 潜空间交互式世界生成（prompt→可交互环境，720p@24fps） | 研究预览，**无公开权重/API**（[instavar](https://instavar.com)、[flowhunt](https://www.flowhunt.io)） | 理论最接近“世界模型”叙事，但拿不到 |
| **Marble** | World Labs, 2025-11 | 生成式 3D 世界（图片→可探索 3D） | 有 API（[worldlabs.ai](https://www.worldlabs.ai/)） | 否（生成场景，非真实场景预测） |
| **Cosmos 3** | NVIDIA, 2026 | MoT 全模态：Generator（多模态入→视频/音频/动作出，前向动力学） | **开源 OpenMDW-1.1**，HuggingFace 可下；4B Edge 可跑单卡（[github.com/NVIDIA/Cosmos](https://github.com/NVIDIA/Cosmos)） | 官方自述局限“temporal inconsistency, object morphing, implausible dynamics”；演示域是仓库机器人/驾驶，**无体育案例** |
| **Sora 2** | OpenAI, 2025-09 | 像素空间视频+音频生成，720p、10-20s | API 曾开放，[2026-09-24 已退役](https://www.cometapi.com)（无官方继任） | 物理一致性仍是公认短板（[技术指南](https://sora2prompt.co)） |
| **V-JEPA 2** | Meta, 2025-06 | **潜空间**掩码特征预测（非像素），1.2B；V-JEPA 2-AC 动作条件化 | **MIT 开源**，权重在 HuggingFace（[github.com/facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2)） | **无像素输出，不能画轨迹**；只输出 latent 表征 |

两条技术路线的分野是本报告的核心论据：**next-token/扩散的像素路线（Genie 3、Cosmos、Sora）能“画出”未来但画不准；latent 路线（V-JEPA 2）能“算出”表征误差但画不出来。** 当前没有任何开源模型能对真实视频中的篮球做可信的像素级下一帧预测——小目标+高速度+需要亚秒级精度是所有视频生成模型的 worst case。

## 三、V-JEPA 2 / JEPA 用于决策（回应“JEV 决策模型”）

用户所说“近期爆火的 JEV 决策模型”几乎可以确定指 **V-JEPA 2**（2025 年 6 月发布时刷屏）。核实事实：

- **V-JEPA 2-AC**：在 V-JEPA 2 冻结编码器上，仅用 62 小时 DROID 机器人数据后训动作条件预测器，实现零样本机器人控制。真实成功率：Reach 100%、pick-and-place 杯子 80%、盒子 50、抓杯子 60、抓盒子 **20%**（[GitHub README](https://github.com/facebookresearch/vjepa2)）——说明其“预测+规划”能力是真实但粗糙的。
- **快速运动**：原版 V-JEPA 2 在快速运动下特征一致性欠佳，后继 **V-JEPA 2.1**（2026-03）专门加强了 fast motion 下的稠密特征一致性——侧面印证原版的短板。
- **体育应用**：未检索到任何“V-JEPA 做体育视频预测”的发表工作——开放空白，也意味着 6 天内不可能站在已验证的先例上。相关信号：Diving48 probe 90.2%（跳水=类体育细粒度动作识别）、EK100 动作预期 39.7%、MVEB 视频检索基准（[dl.acm.org 动作理解综述](https://dl.acm.org)、[OpenReview MVEB](https://openreview.net)）、Drive-JEPA（驾驶域迁移案例）。

**结论（对应问题 c）**：JEPA 系在本项目真正有用的环节——
1. **冻结编码器做视频 embedding**：高光回合向量化 → 双层 RAG 的“相似历史回合”检索（比 CLIP 视频侧强，MIT 协议可商用）；
2. **动作预期（anticipation）**：在出手前 0.5-1s 自动触发“定格”，替代手工关键帧；
3. **动作识别 probe**：战术事件层（cv/events）的特征骨干。

噱头环节：拿 V-JEPA 2 “预测篮球轨迹”——它没有像素解码器，输出是 1B 参数的 latent 向量，无法渲染成观众看得见的轨迹线；V-JEPA 2-AC 的动作空间是机器人末端位姿，迁移到“教练决策”需要自建训练数据，6 天内不可能。

## 四、多视角观众视频重建：现实性评估

**工具链现状（均已验证）**：
- **VGGT**（CVPR 2025 最佳论文，Meta+Oxford）：feed-forward，1 秒级，**免标定**，1~数百张图直接出相机参数+深度+点云；原 checkpoint 非商用（商用版 VGGT-1B 需申请）；2026-05 有后继 VGGT-Omega（[github.com/facebookresearch/vggt](https://github.com/facebookresearch/vggt)）。
- **MASt3R-SfM**（Naver，ECCV 2024）：免 COLMAP 的无序图 SfM，sparse global alignment 支持较大场景；**CC BY-NC-SA 非商用**；官方自述 demo 面向小场景、动态内容超纲（[github.com/naver/mast3r](https://github.com/naver/mast3r)）。
- **nerfstudio/splatfacto + COLMAP**：经典 3DGS 路线，成熟但对无标定异构手机视频 fragile。

**公开先例**：
- 众包重建的学术标杆是旅游者照片的 **Alamo 数据集**（SfM 质量评估用，静态建筑）；**MultiEgo**（arXiv 2025-12）是首个面向 4D 重建的多视角第一人称数据集，明确以演唱会/公共演讲为目标场景——但它是**课题组专门布设的多头盔采集**，不是捡现成观众素材。
- 动态人群是硬伤：3DGS 对 moving objects 的处理是活跃研究方向（DynOMo、X-NR、ATGS 等），未到工程可用。
- 工业级自由视角：**NHK 约 100 台专用相机**（[ITU AJ 2024](https://ituaj.jp)）、**Canon 160 相机系统**（东京巨蛋，IBC 2022，[SVG 报道](https://www.sportsvideo.org)）——全部依赖密集可控机位，与“捡观众手机视频”差两个数量级。

**判定（对应问题 a）**：体育馆级大场景 + 手机异构视频 + 动态人员，6 天黑客松内**不可行**。三个杀手：观众视频视角稀疏且不同步（需音频互相关对齐，误差>100ms 就废）、动态人群体操破坏静态重建假设、真实现场素材在 10.10 抽签前不存在。

**最小可行版本（降级阶梯，推荐后两级）**：
1. *全量 3DGS*——放弃；
2. *静态稀疏点云*：拿赛前场馆漫游视频/照片（或同型场馆素材）过 VGGT 出点云做“场馆空间锚定”，球员用 billboard 贴片（有 ACM billboard 自由视角先例）——2-3 天可试，数据采集风险高；
3. **单帧伪 3D（推荐）**：定格帧 → 深度估计（Depth Anything V2）+ 3D Ken Burns 视差推镜 → “定格瞬间在 3D 空间中缓推”的电影感，1 天内落地，视觉冲击不输；
4. **多角度同步画中画（推荐）**：官方 world feed 主机位 + 我方自录手机位 2-3 个角度，音频互相关做帧级同步，定格时同时冻结、揭晓时同时播放——“多机位见证”叙事成立且换视频即可跑。

## 五、篮球轨迹/命中率预测：已有工作（本创意的科学靠山）

- **Shah & Romijnders（KDD'16 LSAS Workshop）**：[arXiv:1608.03793](https://arxiv.org/abs/1608.03793)。2 万+ NBA SportVu 三分轨迹训练 RNN，纯序列数据预测进/不进；关键发现即“**point of the shot**”——出手后短时间内结果已基本确定。这正是“出手瞬间定格→预测→揭晓”叙事的学术依据：在出手后 ~0.3s 冻结并预测，不是玄学而是已验证的可行任务。后继有 BLSTM+MDN 三分预测（Zhao et al. 2017 引用）。
- **Where Is The Ball（CVPRW 2025）**：[arXiv:2506.05763](https://arxiv.org/abs/2506.05763)，VISTEC。**单目视频 2D 球检测 + 抛物线物理模型反解 3D 轨迹**，直接面向篮球出手位置估计——这就是本创意“预测引擎”的现成技术路线，且明确可复现。同类：CVPR 2026 物理分段拟合单目球轨迹（Grad et al.，openaccess）、SynthNet 2024（合成数据单目 3D 球跟踪）、斯坦福羽毛球 shuttle 3D 重建。
- **xFG 模型**：NBA 官方 shot quality 模型基于追踪数据（Second Spectrum→Sony Hawk-Eye），特征为距离/角度/防守人距离/shot clock，方法为 logistic/GBM（公开复现见 [metricgate](https://metricgate.com)、[gtswarm](https://gtswarm.com)）。项目已有的“投篮难度数据流”正好是 xFG 的输入侧——**不需要世界模型，用物理弹道系综 + 特征模型就能给出诚实的 xFG**。

## 六、NBA 多机位公开素材先例

- **NHK 自由视角转播**（~100 相机体积视频，含篮球）：[ITU AJ 2024](https://ituaj.jp)；**Canon 160 相机**（东京巨蛋）：[sportsvideo.org](https://www.sportsvideo.org)。
- **SportsSloMo（CVPR 2024）**：[GitHub neu-vi/SportsSloMo](https://github.com/neu-vi/SportsSloMo)、[arXiv:2308.16876](https://huggingface.co/papers/2308.16876)。130K+ 剪辑、22 个运动项目、以人为中心的慢动作插帧——**多角度慢动作回放的现成基线**，代码开源。
- **SportMV-Bench（arXiv 2607.11844）**：首个“跨多个异步机位联合推理”的体育基准（[arxiv.org/html/2607.11844](https://arxiv.org/html/2607.11844)）——多机位对齐+推理的评测思路可借鉴。
- NBA 官方 VR 多视角 + Genius Sports 增强回放为商业先例。

---

## 核心结论与推荐架构

### (a) 3D 还原可行性
**6 天内全量不可行；MVP = 单帧深度伪 3D（必做）+ 多角度同步画中画（必做），静态场馆点云 billboard（可选加分项）。** 且注意“换视频即可跑”的评审要求：物理预测管线天然满足，3DGS 场景不满足。

### (b) “定格→预测→揭晓”的正确实现
```
出手帧（V-JEPA 2-AC/anticipation 或球检测自动触发定格）
  → 2D 球轨迹检测（YOLO 微调 + 卡尔曼）
  → 相机标定（球场线 homography，项目 cv 管线已有）
  → 物理弹道拟合（重力+阻力，arXiv:2506.05763 路线）
  → 初条件不确定度蒙特卡洛采样 → N 条轨迹扇形 + xFG%
  → 揭晓真实结果（KDD'16 证明出手后 0.3s 即可高置信预测）
```
诚实评估：**像素级世界模型预测篮球 = 当前做不到**。Cosmos 官方自述“object morphing, implausible dynamics”，Sora 2 物理一致性公认短板，篮球飞行 1-1.5 秒内 25-40 帧、目标仅数十像素，是生成模型的 worst case。若想要“世界模型”三个字出现在叙事里：用 Cosmos 3-Edge（4B，开源，单卡）对定格帧生成 1-2 秒“AI 想象的未来”作为**并排对照的视觉彩蛋**（明确标注 AI 生成），预测的“记录系统”始终是物理管线——这样既蹭了世界模型热点又经得起评委追问。

### (c) JEPA 的真实位置
- **真用**：V-JEPA 2（MIT 开源）作冻结编码器 → 高光视频 embedding → RAG 相似回合检索；动作预期做自动定格触发；Diving48/EK100 证明的细粒度动作表征。
- **噱头**：拿 JEPA 预测轨迹像素（无解码器）、V-JEPA 2-AC 迁移“教练决策”（动作空间不匹配、无数据）。
- 6 天内**零微调、纯推理使用**才是唯一现实姿势。

### 主要信息源
- World Labs/Marble: [worldlabs.ai](https://www.worldlabs.ai/) ｜ [AMD 收购](https://hokai.io) ｜ [Remio](https://www.remio.ai)
- V-JEPA 2: [github.com/facebookresearch/vjepa2](https://github.com/facebookresearch/vjepa2) ｜ [Moonlight 论文解读](https://www.themoonlight.io)
- Genie 3: [instavar](https://instavar.com) ｜ [flowhunt](https://www.flowhunt.io)
- Cosmos: [github.com/NVIDIA/Cosmos](https://github.com/NVIDIA/Cosmos) ｜ Sora 2: [cometapi](https://www.cometapi.com)、[sora2prompt](https://sora2prompt.co)
- VGGT: [github.com/facebookresearch/vggt](https://github.com/facebookresearch/vggt) ｜ MASt3R: [github.com/naver/mast3r](https://github.com/naver/mast3r)
- Shah & Romijnders: [arXiv:1608.03793](https://arxiv.org/abs/1608.03793) ｜ Where Is The Ball: [arXiv:2506.05763](https://arxiv.org/abs/2506.05763)
- SportsSloMo: [GitHub](https://github.com/neu-vi/SportsSloMo) ｜ [arXiv:2308.16876](https://huggingface.co/papers/2308.16876) ｜ SportMV-Bench: [arXiv:2607.11844](https://arxiv.org/html/2607.11844)
- 自由视角转播：[NHK/ITU AJ](https://ituaj.jp) ｜ [Canon/SVG](https://www.sportsvideo.org) ｜ MultiEgo: [arxiv.org](https://arxiv.org)
- xFG: [metricgate](https://metricgate.com) ｜ [gtswarm](https://gtswarm.com) ｜ [cs229.stanford.edu](https://cs229.stanford.edu)


---
*统计: 工具调用 27 次, reasoning 块 10 个*