# DUMP 19 · 你是研究型检索 agent。今天是2026年9月30日。请用 WebSearch 和 WebFetch 做"ver...

- session: sess_subagent_agent_9aecc641-2d21-460f-a7ec-b65bc9f1b867
- 类型: subagent_child  父会话: sess_5bfe5bff-0f6e-47f9-88d2-e87ba072d678
- 时间: 2026-10-01 00:36 -> 2026-10-01 00:49  消息数: 30

===== [USER @ 2026-10-01 00:36] =====

你是研究型检索 agent。今天是2026年9月30日。请用 WebSearch 和 WebFetch 做"very thorough"检索，覆盖渠道：Google Scholar（通过 web 搜索 site:scholar 或 论文标题）、arXiv、CVPR/ICCV/ECCV/WACV/ACM MMSports、GitHub、HuggingFace（含镜像 hf-mirror.com 可用）、ModelScope、Papers With Code、CSDN/知乎、Reddit r/computervision。Discord 无法被网页索引，遇到相关项目可记录其 Discord 邀请链接但不深挖。X/Twitter 无法直接搜，跳过（用 GitHub trend 替代）。

【主题】体育转播视频中的**人体骨骼/姿态估计**（多人、运动模糊、小目标、3D）：
1. 通用姿态框架：MMPose/RTMPose/RTMO、ViTPose、Sapiens(Meta)、YOLO-pose 系——GitHub 链接+HF 模型链接+许可证。
2. 3D 人体姿态（单目提升）：MotionBERT、VideoPose3D、MixSTE、WHAM（world-grounded）、4DHumans/HMR2.0、TRAM、PHALP——各自论文链接(arXiv/项目页)+代码链接+权重链接+输入要求。哪些能把 2D 关键点提升为带世界尺度的 3D 骨骼（对我们把球员 Z 轴/起跳高度做准很关键）。
3. 体育场景专用：SkeleTRACK（Hawk-Eye 官方论文？）、SportsPose/Sports-POE 等体育姿态数据集、ACM MMSports 历年相关工作、运动动作质量评估（AQA）与骨骼的关系。
4. 轻量化部署：ONNX/OpenVINO/TensorRT 导出姿态模型的官方文档/示例仓库。
5. 中文社区：CSDN/知乎上"体育 播放器姿态估计 实战"高质量帖（给出 URL）。

【输出】结构化中文报告：每项=名称/一句话用途/论文URL/代码URL/模型URL(HF或官网)/许可证/复现要点(1-3行)/对本项目(48秒NBA转播→3D球员骨骼)的适配评级(A直接用/B需微调/C仅参考)。所有URL必须给全；标注核实状态（打开过=✅，搜索级=◐）。

--- [ASSISTANT] ---

我将进行系统性检索。先从通用姿态框架开始，并行搜索多个主题。

**tools:**
  - ⚙ WebSearch(query=MMPose RTMPose RTMO GitHub repository license) [completed, out 2267 chars]
  - ⚙ WebSearch(query=Sapiens Meta human vision foundation model GitHub HuggingFace license) [completed, out 2993 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=ViTPose GitHub ViT-Pose "Simple Baselines" arXiv license HuggingFace model) [completed, out 3977 chars]
  - ⚙ WebSearch(query=Ultralytics YOLO11 pose estimation eight-pose YOLOv8-pose GitHub docs) [completed, out 3790 chars]

--- [ASSISTANT] ---

通用框架已有基础信息。现在并行检索 3D 姿态提升方法。

**tools:**
  - ⚙ WebSearch(query=MotionBERT unified 3D human pose pretraining GitHub weights license arXiv) [completed, out 2905 chars]
  - ⚙ WebSearch(query=WHAM world-grounded humans motion sequences video 3D pose GitHub arXiv weights) [completed, out 4017 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=VideoPose3D Facebook Research 3D human pose model-based video inference GitHub) [completed, out 2903 chars]
  - ⚙ WebSearch(query=MixSTE "Mix and Steer" CVPR 2023 3D human pose temporal modeling GitHub code) [completed, out 3771 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=4DHumans HMR2.0 Goel et al CVPR 2024 GitHub weights hmr2.tar) [completed, out 2592 chars]
  - ⚙ WebSearch(query=TRAM "Global Trajectory and Motion" 3D human motion camera马里 GitHub CVPR 2025) [completed, out 2407 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=PHALP "Perceiving Humans" tracking pose learning arXiv GitHub code weights) [completed, out 4598 chars]
  - ⚙ WebSearch(query=SkeleTRACK Hawk-Eye ACM MMSports pose estimation tracking skeleton broadcast) [completed, out 5576 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="SkeleTRACK" benchmark dataset multi-person multi-camera 3D pose estimation sports arXiv Shahid) [completed, out 4542 chars]
  - ⚙ WebSearch(query=SportsPose large-scale sports pose estimation dataset arXiv GitHub ICCV) [completed, out 3080 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query="Sports-POE" dataset pose estimation sports diving sports-poe 1051) [completed, out 5539 chars]
  - ⚙ WebSearch(query=WorldPose FIFA World Cup multi-person global 3D pose dataset ETH arXiv GitHub) [completed, out 2283 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=sports-poe github pose dataset) [completed, out 3118 chars]
  - ⚙ WebSearch(query=ACM MMSports workshop 2024 2025 papers 3D pose estimation sports broadcast) [completed, out 3049 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=action quality assessment skeleton pose AQA survey GitHub "figure skating" diving learnability) [completed, out 2742 chars]
  - ⚙ WebSearch(query=MMPose RTMPose ONNX TensorRT export deployment tutorial model deployment docs) [completed, out 2452 chars]

===== [USER @ 2026-10-01 00:41] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "通用2D姿态框架检索 (MMPose/RTMPose/RTMO/ViTPose/Sapiens/YOLO-pose)", "status": "comp) [completed, out 738 chars]
  - ⚙ WebSearch(query=RTMLib Tau-J RTMPose ONNX runtime lightweight inference no mmcv) [completed, out 2937 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=OpenVINO notebook human pose estimation YOLOv8 RTMPose optimization GitHub openvinotoolkit) [completed, out 2959 chars]
  - ⚙ WebSearch(query=知乎 体育比赛视频 姿态估计 实战 MMPose 球员 骨骼关键点) [completed, out 2883 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=CSDN 篮球 NBA 视频 球员 姿态估计 3D 骨骼 实战 OpenPose RTMPose) [completed, out 3064 chars]
  - ⚙ WebSearch(query=reddit computervision sports pose estimation broadcast video 3D players best model) [completed, out 6519 chars]

--- [ASSISTANT] ---

现在核实关键仓库的许可证与输入要求。

**tools:**
  - ⚙ WebFetch(url=https://github.com/yohanshin/WHAM) [completed, out 1212 chars]
  - ⚙ WebFetch(url=https://github.com/Walter0807/MotionBERT) [completed, out 1385 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/open-mmlab/mmpose) [completed, out 1241 chars]
  - ⚙ WebFetch(url=https://github.com/ultralytics/ultralytics) [completed, out 830 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=huggingface.co RTMO rtmlib "rtmo" model onnx hub) [completed, out 2955 chars]
  - ⚙ WebFetch(url=https://huggingface.co/models?search=vitpose) [error, out 0 chars]

--- [ASSISTANT] ---

Sports2D 是个重要发现。继续核实体育专用工具与 HF 模型。

**tools:**
  - ⚙ WebSearch(query=Sports2D davidpagnon GitHub webcam sports 2D pose analysis RTMO angles velocity) [completed, out 2440 chars]
  - ⚙ WebSearch(query=facebook sapiens pose checkpoints huggingface "sapiens-pose" 0.3b 1b 2b) [completed, out 3305 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebSearch(query=SportsSloMo A large-scale sports slow motion dataset basketball soccer keypoints bounding boxes CVPR 2024) [completed, out 2405 chars]
  - ⚙ WebSearch(query=GVHMR gravity-view human motion recovery CVPR 2025 GitHub weights world-grounded SMPL) [completed, out 3605 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/yufu-wang/tram) [completed, out 1459 chars]
  - ⚙ WebFetch(url=https://github.com/shubham-goel/4D-Humans) [completed, out 913 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/JinluZhang1126/MixSTE) [completed, out 684 chars]
  - ⚙ WebSearch(query=basketball player pose estimation dataset NCAA "basketball" broadcast keypoints GitHub open dataset) [completed, out 6024 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/facebookresearch/VideoPose3D) [completed, out 534 chars]
  - ⚙ WebSearch(query=AlphaPose GitHub whole-body 8-track fast pose sports license FastPose) [completed, out 3938 chars]

===== [USER @ 2026-10-01 00:45] =====

The TodoWrite tool hasn't been used recently. If you're working on tasks that would benefit from tracking progress, consider using the TodoWrite tool to track progress. Also consider cleaning up the todo list if has become stale and no longer matches what you are working on. Only use it if it's relevant to the current work. This is just a gentle reminder - ignore if not applicable.

Here are the existing contents of your todo list:

[1. [completed] 通用2D姿态框架检索 (MMPose/RTMPose/RTMO/ViTPose/Sapiens/YOLO-pose)
2. [completed] 3D姿态提升检索 (MotionBERT/VideoPose3D/MixSTE/WHAM/4DHumans/TRAM/PHALP)
3. [completed] 体育专用数据集与方法 (SkeleTRACK/SportsPose/WorldPose/MMSports/AQA)
4. [in_progress] 轻量化部署 (ONNX/OpenVINO/TensorRT/RTMLib)
5. [pending] 中文社区 CSDN/知乎 + Reddit
6. [pending] WebFetch 核实关键仓库许可证与权重链接
7. [pending] 汇总输出结构化中文报告]

--- [ASSISTANT] ---


**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "通用2D姿态框架检索 (MMPose/RTMPose/RTMO/ViTPose/Sapiens/YOLO-pose)", "priority": "hi) [completed, out 1396 chars]
  - ⚙ WebSearch(query=知乎 MotionBERT 3D人体姿态估计 提升 lift 2D转3D 实践 教程) [completed, out 1681 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://docs.ultralytics.com/quickstart/#export-formats) [completed, out 342 chars]
  - ⚙ WebFetch(url=https://aws.amazon.com/blogs/machine-learning/estimating-3d-pose-for-athlete-tracking-using-2d-videos-and-amaz) [completed, out 1878 chars]

--- [ASSISTANT] ---


**tools:**
  - ⚙ WebFetch(url=https://github.com/brjathu/PHALP) [completed, out 936 chars]
  - ⚙ WebSearch(query=paperswithcode "3D Human Pose Estimation" benchmark leaderboard state of the art) [completed, out 3435 chars]

--- [ASSISTANT] ---

检索已完成，信息充分。以下为结构化最终报告。

**tools:**
  - ⚙ TodoWrite({"todos": [{"content": "通用2D姿态框架检索 (MMPose/RTMPose/RTMO/ViTPose/Sapiens/YOLO-pose)", "priority": "hi) [completed, out 1405 chars]

--- [ASSISTANT] ---

# 体育转播视频人体姿态估计（2D→3D）全面调研报告

**核实状态标注**：✅ = 已用 WebFetch 打开页面核实；◐ = 搜索级信息（来自搜索结果摘要，未逐页打开）。
**适配评级针对本项目**：48 秒 NBA 转播单目视频 → 多球员 3D 骨骼（含 Z 轴/起跳高度）。

---

## 一、通用 2D 姿态估计框架

### 1.1 MMPose（含 RTMPose / RTMO / RTMW）
- **用途**：OpenMMLab 姿态估计全家桶；RTMPose=自顶向下（检测+姿态两阶段）、RTMO=单阶段（检测+姿态一个模型、小目标场景快）、RTMW/RTMW3D=133 点全身+3D 版本。
- **论文**：RTMPose — https://arxiv.org/abs/2303.07399 ◐
- **代码**：https://github.com/open-mmlab/mmpose ✅（RTMO 在 `projects/rtmo`，RTMPose 在 `projects/rtmpose`）
- **模型**：Model Zoo 在官方文档 https://mmpose.readthedocs.io（README 指引）✅；ONNX 镜像见 4.1 rtmlib 条目
- **许可证**：Apache 2.0（整库，含 RTMO/RTMPose 模型配置）✅；官方 issue #2393 确认可商用 ◐
- **复现要点**：`pip install -U openmim; mim install mmpose`；RTMO 一阶段最适合转播画面密集多人+小目标；仓库同时含 SimpleBaseline3D / VideoPose3D / VoxelPose 等 lifting 算法，可一站式做 2D→3D。
- **适配评级**：**A（直接用）**——2D 底座首选 RTMO。

### 1.2 ViTPose
- **用途**：ViT 骨干+轻量解码头的 2D 姿态 SOTA 基线，被 WHAM/4DHumans 等众多 3D 流水线用作 2D 关键点前端。
- **论文**：https://arxiv.org/abs/2204.12484 ◐（NeurIPS 2022）
- **代码**：https://github.com/VitAE-Transformer/ViTPose ◐
- **模型**：已进 HuggingFace Transformers，官方文档 https://huggingface.co/docs/transformers/model_doc/vitpose ◐（HF 上有多个社区权重副本）
- **许可证**：代码 Apache 2.0（HF transformers 实现）◐
- **复现要点**：与 RTMPose 精度相当但更"学术"；若下游用 WHAM，其官方流水线就是 ViTPose，兼容性最好。
- **适配评级**：**A/B**——若走 WHAM 路线直接用；单独做 2D 则 RTMO 更省事。

### 1.3 Sapiens（Meta）
- **用途**：0.3B–2B 参数、300M 人像预训练的"人体基础模型"，1024×1024 高分辨率，2D 姿态/分割/深度/法线四任务。
- **论文**：https://arxiv.org/abs/2408.12569 ◐
- **代码**：https://github.com/facebookresearch/sapiens ◐；社区推理 https://github.com/ibaiGorordo/Sapiens-Pytorch-Inference ◐
- **模型**：https://huggingface.co/facebook/sapiens ◐（`sapiens-pose-0.3b/0.6b/1b/2b`，另有 torchscript 版如 https://huggingface.co/facebook/sapiens-pose-1b-torchscript ◐）
- **许可证**：代码 Apache 2.0；**权重 CC BY-NC 4.0（禁商用）** ◐
- **复现要点**：高分辨率输入对"低分辨率小目标球员"提升有限且 0.3B 起步、显存开销大；深度/法线分支对 Z 轴估计有间接参考价值。
- **适配评级**：**C（仅参考）**——除非做近距离特写镜头分析。

### 1.4 Ultralytics YOLO-pose（YOLOv8/11/26-pose）
- **用途**：工业级单阶段多人姿态+检测，训练/导出/部署生态最完整。
- **论文**：无单篇论文（工程产品）
- **代码**：https://github.com/ultralytics/ultralytics ✅
- **模型**：官方文档 https://docs.ultralytics.com/tasks/pose ◐；YOLO26-pose n→x，pose mAP50-95(e2e) 57.2→71.6 ✅
- **许可证**：**AGPL-3.0（默认），商用需购买 Enterprise License** ✅
- **复现要点**：`pip install ultralytics` 后 `model.export(format="onnx")` 一行导出（README 明示 ONNX，TensorRT 用于基准）✅；17 点 COCO 格式。
- **适配评级**：**A（快速原型）/ 注意 AGPL 传染**——若产品闭源商用需谨慎。

### 1.5 AlphaPose（补充）
- **用途**：TPAMI 2023 全身 133 点多人姿态+跟踪一体（FastPose + tracking），体育论文常用前端。
- **论文**：https://dl.acm.org/doi/abs/10.1109/TPAMI.2022.3222784 ◐
- **代码**：https://github.com/MVIG-SJTU/AlphaPose ◐
- **模型**：README 内 Google Drive（FastPose wholebody 等）◐
- **许可证**：仓库自带 LICENSE（开源，具体条款需查 LICENSE 文件）◐
- **适配评级**：**B（备选）**。

---

## 二、3D 人体姿态（单目提升 / 世界系恢复）

> **关键问题：谁能给"带世界尺度的 3D 骨骼"（Z 轴/起跳高度）**
> - **能输出世界系/全局轨迹（米制）**：WHAM、TRAM、GVHMR（三者为 SMPL 网格+全局轨迹，可直接算弹跳高度）。
> - **仅相机系米制（无全局位置，但有绝对深度尺度）**：4DHumans/HMR2.0、MotionBERT、VideoPose3D、MixSTE——配合一次球场标定（PnP，NBA 场地尺寸已知）同样可恢复世界尺度。
> - AWS 官方 3DAT 方案即"相机系米制 3D + 标定"路线（见 5 节末尾，已核实）。

### 2.1 MotionBERT ⭐（2D→3D lifting 首选基线）
- **用途**：从噪声 2D 关键点序列恢复 3D 运动表示的统一预训练框架；3D 姿态模块可直接当 lifting 模型用。
- **论文**：https://arxiv.org/abs/2210.06551 ◐（ICCV 2023）
- **代码**：https://github.com/Walter0807/MotionBERT ✅
- **模型**：README Model Zoo OneDrive 链接 ✅：H36M-SH scratch 39.2mm（https://1drv.ms/f/s!AvAdh0LSjEOlgSvNejMQ0OHxMGZC?e=KcwBk1）、finetuned 37.2mm（https://1drv.ms/f/s!AvAdh0LSjEOlgSoTqtyR5Zsgi8_Z?e=rn4VJf）；HF 镜像 https://huggingface.co/walterzhu/MotionBERT ◐
- **许可证**：代码 Apache 2.0（权重未见单独声明）✅
- **输入要求**：`[B, T(≤243帧), 17关节, 3(x,y,conf)]`，**H36M 17 点顺序**（COCO 顺序需转换）；相机系、米制、根相对。✅
- **复现要点**：COCO→H36M 关节映射脚本需自写；逐人 track 切好后喂序列；输出无全局位移，Z 轴需配标定。
- **适配评级**：**A（直接用）**——最省事的 2D→3D 提升管道。

### 2.2 VideoPose3D
- **用途**：膨胀时序卷积做 2D→3D 提升，半监督训练经典基线。
- **论文**：https://arxiv.org/abs/1811.11742 ◐（CVPR 2019）
- **代码**：https://github.com/facebookresearch/VideoPose3D ✅
- **模型**：`pretrained_h36m_cpn.bin` 等托管于 dl.fbaipublicfiles.com（AWS）✅
- **许可证**：**CC BY-NC（禁商用）** ✅
- **输入要求**：CPN/Mask R-CNN 检出的 17 点 H36M 轨迹 ✅
- **复现要点**：单假设、单人序列；2019 年模型，动态体育动作精度弱于 MotionBERT/MixSTE。
- **适配评级**：**C（仅参考/教学）**。

### 2.3 MixSTE
- **用途**：Seq2Seq 时空混合 Transformer，逐关节时序建模，视频 3D 提升 SOTA 之一。
- **论文**：https://arxiv.org/abs/2203.00859 ◐（**CVPR 2022**，非 2023）
- **代码**：https://github.com/JinluZhang1126/MixSTE ✅
- **模型**：README 提供 Baidu 网盘 + Google Drive 权重（243 帧版）✅
- **许可证**：**仓库无 LICENSE 文件** ✅（法律上默认无授权，需联系作者）
- **输入要求**：2D 关键点（`-k cpn_ft_h36m_dbb`，VideoPose3D 同款格式）✅
- **复现要点**：整段序列输入（非滑窗），48 秒片段需分窗；相机系。
- **适配评级**：**B（精度备选，但许可证缺失）**。

### 2.4 WHAM ⭐⭐（世界系 3D 核心候选）
- **用途**：单目视频→世界坐标系 3D 人体运动（SMPL+全局轨迹），2D 提升(AMASS 先验)与视频特征融合，恢复相机运动实现全局落地。
- **论文**：https://arxiv.org/abs/2312.07531 ◐（CVPR 2024）；项目页 https://wham.is.tue.mpg.de/ ◐
- **代码**：https://github.com/yohanshin/WHAM ✅
- **模型**：`fetch_demo_data.sh` 拉取；stage-1 权重在 README Google Drive（`checkpoints/wham_stage1.tar.pth`）✅
- **许可证**：MIT（代码）✅；SMPL/SMPLify 身体模型文件需官网注册下载 ✅
- **输入要求**：视频 + ViTPose 2D 关键点 + SLAM（DPVO/DROID-SLAM）估计相机运动；可 `--estimate_local_only` 跳过 SLAM 只出局部运动；可 `--calib fx fy cx cy` 给内参（否则按 CLIFF 假设焦距）✅
- **复现要点**：转播相机为"平移+变焦"运动，SLAM 在球场纹理丰富时可行、镜头切换需按 shot 分段跑；官方多人用法是"逐人 track + PHALP/检测"。
- **适配评级**：**A（直接用）**——起跳高度可直接读全局轨迹 Z 值。

### 2.5 4DHumans / HMR 2.0
- **用途**：全 Transformer 人体网格恢复（HMR2.0）+ 视频跟踪（4DHumans），逐帧米制 SMPL。
- **论文**：https://arxiv.org/abs/2305.20091 ◐（CVPR 2024）；项目页 https://shubham-goel.github.io/4dhumans/ ◐
- **代码**：https://github.com/shubham-goel/4D-Humans ✅
- **模型**：首次运行自动下载至 `~/.cache/4DHumans`（原 `hmr2_data.tar.gz` 曾有 404 问题 #145）✅；HF Demo https://huggingface.co/spaces/brjathu/HMR2.0 ◐
- **许可证**：MIT ✅（SMPL neutral 模型需手动注册获取）
- **输入要求**：HMR2.0=图片文件夹（内置 ViTDet 检测）；4DHumans track.py=视频/帧目录/YouTube，需 `pip install PHALP` ✅
- **复现要点**：单帧法对运动模糊敏感；输出相机系米制（弱透视尺度），全局位置需 TRAM/WHAM 补。
- **适配评级**：**B（作为网格底座/对照）**。

### 2.6 TRAM ⭐（世界系，对"固定机位"友好）
- **用途**：移动相机野外视频→世界系全局轨迹+运动；SLAM(改进)+HMR2.0+度量深度融合。
- **论文**：https://arxiv.org/abs/2403.17346 ◐（CVPR 2025）；项目页 https://yufu-wang.github.io/tram4d/ ◐
- **代码**：https://github.com/yufu-wang/tram ✅
- **模型**：`bash scripts/download_models.sh` 自动下载 checkpoint ✅（SMPLify/SMPL 需注册）
- **许可证**：MIT ✅
- **输入要求**：视频→三步脚本（estimate_camera.py 的 masked **DROID-SLAM** 需编译；estimate_humans.py；visualize_tram.py）；依赖 ZoeDepth/Detectron2/SAM/DEVA；**有 `--static_camera` 标志（转播固定机位正合适）** ✅
- **复现要点**：DROID-SLAM 编译是最大工程成本；镜头切换需分段。
- **适配评级**：**A/B（固定机位片段 A，推拉镜头 B）**。

### 2.7 PHALP
- **用途**：以 3D 外观/位置/姿态表示做多身份视频跟踪（SMPL 级 tracklet），4DHumans/TRAM 的跟踪组件。
- **论文**：https://arxiv.org/abs/2112.04477 ◐（CVPR 2022）
- **代码**：https://github.com/brjathu/PHALP ✅
- **模型**：随 pip 包/4DHumans 流程获取 ✅（README 未见独立权重页）
- **许可证**：仓库含 LICENSE 文件（具体类型未在页面标注）✅
- **复现要点**：`pip install phalp[all]`；给多人 NBA 镜头做 Re-ID/轨迹关联可用。
- **适配评级**：**B（配套组件）**。

### 2.8 GVHMR（补充，WHAM 后继方向）
- **用途**：重力-视图坐标系直接回归世界系人体运动，**无需 SLAM**，对多镜头视频友好。
- **论文/项目页**：https://zju3dv.github.io/gvhmr/ ◐（SIGGRAPH Asia 2024 / TPAMI 2026 扩展版）
- **代码**：https://github.com/zju3dv/GVHMR ◐（权重随仓库流程分发，SMPL-X 需注册）
- **适配评级**：**A/B（世界系无 SLAM 备选路线，值得并行试验）**。

---

## 三、体育场景专用

### 3.1 SkeleTRACK（Hawk-Eye / Sony）— 商业闭源
- **用途**：Hawk-Eye 官方骨骼追踪产品，**实时每运动员 29 个骨骼点**，用于转播增强/判罚/表现分析。
- **官方页**：https://www.hawkeyeinnovations.com/news/4211958/the-future-of-data-tracking-in-sport ◐；Sony 技术故事 https://www.sony.com/en/SonyInfo/technology/stories/entries/20240411/hawkeye/ ◐；Cambridge 报告 https://talks.cam.ac.uk/talk/index/192554/ ◐
- **结论**：**无公开论文/代码/权重**（检索未发现名为 SkeleTRACK 的开放基准论文；学术上最接近的多视角工作是 Bridgeman et al., CVSports 2019：https://personalpages.surrey.ac.uk/jean-yves.guillemaut/publications/19/BridgemanCVsports19.pdf ◐）。
- **适配评级**：**C（指标对标参考：29 点、实时、抗模糊）**。

### 3.2 SportsPose ⭐（体育 3D 姿态数据集）
- **用途**：高动态体育动作 3D 姿态数据集，24 名受试者、**17.6 万+ 3D 姿态**、5 类运动（含篮球类跳跃动作）、室内外。
- **论文**：https://arxiv.org/abs/2304.01865 ◐（ICCV 2023 Workshop/CVSports）
- **代码**：https://github.com/ChristianIngwersen/SportsPose ◐；项目页 https://christianingwersen.github.io/SportsPose/ ◐
- **数据**：https://data.dtu.dk/articles/dataset/The_SportsPose_dataset/29382803 ◐
- **许可证**：以 DTU 数据页为准 ◐
- **适配评级**：**B（微调 lifting 模型用）**——对抗"训练集全是走路"的域偏移。

### 3.3 WorldPose ⭐（足球转播全局 3D 姿态数据集）
- **用途**：2022 世界杯转播画面提取的**多人全局（世界系）3D 姿态**数据集：88+ 序列、约 **250 万 3D 姿态+全局轨迹**、累计位移 120km——与"转播→世界系 3D"目标最同构。
- **论文**：https://arxiv.org/abs/2501.02771 ◐
- **代码/数据**：https://github.com/eth-ait/WorldPoseDataset ◐；项目页 https://eth-ait.github.io/WorldPoseDataset/ ◐
- **适配评级**：**B（评测/微调世界系方法的基准）**。

### 3.4 其他体育数据集
| 名称 | 一句话用途 | 链接 | 评级 |
|---|---|---|---|
| AthletePose3D | 165 运动员、12 动作、130 万帧单目 3D 运动生物力学基准（CVPRW 2025） | 论文 https://arxiv.org/abs/2503.07499 ◐ 代码 https://github.com/calvinyeungck/AthletePose3D ◐ | B |
| ASPset-510 | 澳式足球 3D 姿态视频数据集 | https://github.com/anibali/aspset-510 ◐ | C |
| SportsSloMo | 22 项目、13 万段慢动作+**逐帧 bbox 与关键点**，含篮球/滑冰（CVPR 2024），帧插值抗运动模糊 | https://arxiv.org/abs/2308.16876 ◐ 代码 https://github.com/neu-vi/SportsSloMo ◐ 项目页 https://neu-vi.github.io/SportsSlomo/ ◐ | B（去模糊/补帧） |
| SportsMOT (DeeperAction) | 篮球/排球/足球 240 序列、160 万球员框（跟踪） | https://deeperaction.github.io/datasets/sportsmot.html ◐ | B（检测跟踪微调） |
| NCAA Basketball (Stanford) | 257 场 NCAA 转播+事件标注（无关键点） | 下载器 https://github.com/sha310139/NCAAbasketball-downloader ◐ | C |
| Basket | 4400 小时、21 个篮球联赛大规模视频数据集 | https://arxiv.org/abs/2503.20781 ◐ | C |
| PL-NBA-Dataset | 7000+ NBA 进攻回合片段+3 万事件标注 | https://github.com/holhouse/PL-NBA-Dataset ◐ | C（事件对齐用） |

注：**未检索到名为 "Sports-POE" 的数据集/论文**（多组关键词均无命中，疑为 SportsPose/ASPset 记混），已在报告中以实际上存在的数据集替代。

### 3.5 ACM MMSports 系工作
- MMSports'24 论文集：https://dl.acm.org/doi/proceedings/10.1145/3689061 ◐（含花样滑冰 3D 姿态时序动作分割等）
- MMSports'25（都柏林，与 ACM MM 2025 同址）：http://mmsports.multimedia-computing.de/mmsports2025/index.html ◐，CFP 明确收录"3D 场景与运动重建、相机位姿跟踪"：http://mmsports.multimedia-computing.de/mmsports2025/cfp.html ◐；DBLP：https://dblp.org/rec/conf/mmsports/2025 ◐
- MMSports'26（里约，2026-11）：见 CFP ◐
- **KASportsFormer**（ACM MM 2025）：运动学解剖增强 Transformer，短时体育场景 3D 姿态，在 SportsPose+WorldPose 训练评测——代码 https://github.com/jw0r1n/KASportsFormer ◐。**评级 B（可直接试的体育专用 lifting 模型）**。
- DeepSportradar-v1（早期 MMSports 基准）◐。

### 3.6 动作质量评估（AQA）与骨骼
- Awesome-AQA 论文清单：https://github.com/ZhouKanglei/Awesome-AQA ◐
- AQA 十年系统综述（IJCV）：https://arxiv.org/abs/2502.02817 ◐；配套仓库 https://github.com/HaoYin116/Survey_of_AQA/ ◐ 与项目页 https://haoyin116.github.io/Survey_of_AQA/ ◐
- 骨骼式 AQA 代表（花样滑冰，FSO-DivLearn/learnability）：Semantic Scholar 条目 https://www.semanticscholar.org/paper/0eeed82c2e9f1c079ccbf7dc2ce5bfadafb5490b ◐
- 关系结论：AQA=以骨骼/姿态序列为输入打分，本项目"跳起质量/投篮姿态评分"可复用其特征与回归头。**评级 B/C（评分模块参考）**。

---

## 四、轻量化部署（ONNX / OpenVINO / TensorRT）

### 4.1 rtmlib ⭐（最省事）
- **用途**：无 mmcv/mmpose/mmdet 依赖的 RTMPose/RTMO/ViTPose ONNX Runtime 推理库，仅 numpy+opencv 即可跑。
- **代码**：https://github.com/Tau-J/rtmlib ◐；PyPI https://pypi.org/project/rtmlib/ ◐；作者知乎说明 https://zhuanlan.zhihu.com/p/656174047 ◐
- **模型**：HF 镜像 https://huggingface.co/pesi/rtmo ◐（如 `https://huggingface.co/pesi/rtmo/resolve/main/rtmo-l.onnx`）、https://huggingface.co/datasets/DavidPagnon/rtmlib_models ◐（Sports2D/Pose2Sim 维护的全套镜像）；TensorRT 变体讨论 https://github.com/Tau-J/rtmlib/issues/12 ◐
- **适配评级**：**A**。国内可设 `HF_ENDPOINT=https://hf-mirror.com` 走镜像。

### 4.2 MMPose/MMDeploy 官方导出
- MMPose 部署文档（RTMPose→ONNX/TensorRT 官方示例）：https://mmpose.readthedocs.io/en/latest/user_guides/how_to_deploy.html ◐
- MMDeploy 对 MMPose 的支持（`tools/deploy.py` 转 ONNX Runtime/TensorRT）：https://github.com/open-mmlab/mmdeploy/blob/main/docs/en/04-supported-codebases/mmpose.md ◐
- TensorRT 转换已知坑（issue #2926）：https://github.com/open-mmlab/mmpose/issues/2926 ◐
- OpenMMLab 部署系列博客：https://openmmlab.medium.com/model-deployment-i-brief-introduction-of-model-deployment-d4278af118c9 ◐

### 4.3 OpenVINO
- YOLOv8/11 关键点检测+NNCF 量化官方 Notebook（Colab）：https://colab.research.google.com/github/openvinotoolkit/openvino_notebooks/blob/main/notebooks/230-yolov8-optimization/230-yolov8-keypoint-detection.ipynb ◐；文档版 https://docs.openvino.ai/2024/notebooks/yolov8-keypoint-detection-with-output.html ◐
- 实时姿态经典 Notebook（OMZ human-pose-estimation-0001）：https://docs.openvino.ai/2024/notebooks/pose-estimation-with-output.html ◐；模型卡 https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/intel/human-pose-estimation-0001/README.md ◐
- Ultralytics→OpenVINO 官方指南：https://docs.ultralytics.com/integrations/openvino ◐

### 4.4 TensorRT（通用）
- NVIDIA ONNX→TensorRT Quickstart：https://docs.nvidia.com/deeplearning/tensorrt/latest/getting-started/quick-start-onnx-deployment.html ◐

---

## 五、中文社区 / Reddit / 云参考

### 5.1 知乎（高相关）
- rtmlib 作者自述（轻量部署思路）：https://zhuanlan.zhihu.com/p/656174047 ◐
- MMPose 1.0 官方架构解读：https://zhuanlan.zhihu.com/p/582270819 ◐
- OpenMMLab 实战营姿态课笔记：https://zhuanlan.zhihu.com/p/634214371 ◐、https://zhuanlan.zhihu.com/p/634029149 ◐、https://zhuanlan.zhihu.com/p/634897372 ◐
- 万字 HPE 入门：https://zhuanlan.zhihu.com/p/596043913 ◐
- MMPose 各任务实践汇总（含 3D 人体）：https://zhuanlan.zhihu.com/p/13917070925 ◐

### 5.2 CSDN / 博客 / B 站
- RTMPose 实时姿态指南（430 FPS）：https://blog.csdn.net/gitblog_01062/article/details/152251604 ◐
- RTMW 2D+3D 全身姿态：https://blog.csdn.net/wqthaha/article/details/144689678 ◐
- MMPose 姿态+关键点演示：https://blog.csdn.net/weixin_61674495/article/details/126612550 ◐
- 从视频提取 3D 动作（旧但完整）：https://huailiang.github.io/blog/2020/3dpose/ ◐
- B 站同济子豪兄 MMPose 实操：https://www.bilibili.com/video/BV16B4y1h7JS/ ◐
- 篮球 3D 姿态分析中国专利（思路参考）：https://patents.google.com/patent/CN111724414A/zh ◐

### 5.3 Reddit r/computervision
- "Best 3D Human Pose Estimation Model?"：https://www.reddit.com/r/computervision/comments/16tyhui/best_3d_human_pose_estimation_model/ ◐
- "Best 2D HPE"：https://www.reddit.com/r/computervision/comments/1fnnpus/what_is_the_best_model_for_2d_human_pose/ ◐
- 足球运动员 3D 姿态（YOLOv7）：https://www.reddit.com/r/computervision/comments/zlypgf/football_player_3d_pose_estimation_using_yolov7/ ◐
- 低延迟单目体育 3D 运动学（Sapiens2+SAM3D+IK）：https://www.reddit.com/r/computervision/comments/1u9kwfr/lowlatency_monocular_3d_kinematic_analysis_for/ ◐
- 转播画面标定/PnP 求 3D 轨迹讨论：https://www.reddit.com/r/computervision/comments/163s8ns/calculating_ball_trajectory_in_3d_from_2d_tracking/ ◐

### 5.4 AWS 3DAT 官方方案（与本项目最同构）✅
- **AWS ML Blog：Estimating 3D pose for athlete tracking using 2D videos（Intel 3DAT × Amazon ML Solutions Lab，田径/奥林匹克转播）**：https://aws.amazon.com/blogs/machine-learning/estimating-3d-pose-for-athlete-tracking-using-2d-videos-and-amazon-sagemaker-studio/ ✅
- 管线（已核实）：S3 存视频 → OpenCV 抽帧 → **YOLOv3 检人** → **Simple Pose(ResNet18) 2D 关键点** → **3DMPPE（RootNet 估相机系根位置 + PoseNet 估相对 3D 关节）** 得**相机系米制 3D**；评测用 MPJPE/PCKh。→ 证明"2D 检测 + 2D 姿态 + 根网络"这条轻量路线在转播场景可落地，配球场 PnP 标定即可得世界尺度 Z 轴。

### 5.5 即用型体育分析工具（补充发现）
- **Sports2D**（单相机 2D 关节角/速度，RTMO/RTMPose 前端，JOSS 2024）：PyPI https://pypi.org/project/sports2d/ ◐；姊妹项目多相机 3D：**Pose2Sim** https://github.com/perfanalytics/pose2sim ◐（后者可产出真实尺度 3D 运动学）。**评级 A-（2D 现成）/ Pose2Sim B（需多相机）**。

---

## 六、面向本项目的路线建议（结论）

1. **2D 底座**：RTMO（经 rtmlib + ONNX，Apache 2.0，Apache 友好）为默认；Ultralytics YOLO-pose 仅限内部原型（AGPL）。
2. **2D→3D 提升（相机系米制）**：MotionBERT（Apache 2.0、权重 OneDrive 现成、输入 17 点 H36M 序列）+ SportsPose/AthletePose3D 微调。
3. **世界尺度 Z 轴（起跳高度）三条可行路径**：
   - **WHAM / TRAM / GVHMR** 直接输出世界系全局轨迹（TRAM 有 `--static_camera`，转播固定机位友好；WHAM 可 `--calib` 给内参）；镜头切换需 shot 检测后分段。
   - **MotionBERT/4DHumans 相机系米制 + NBA 球场已知尺寸 PnP 标定**（Reddit PnP 帖 + AWS 3DAT 博客均验证此路线）——工程最稳、成本最低。
   - 用 **WorldPose（足球转播全局 3D）** 做训练/评测，对齐转播域。
4. **运动模糊/小目标**：SportsSloMo 补帧（CVPR 2024）+ 高分辨率输入（RTMO-720p 以上）+ 检测阈值调低再按 track 时序平滑。
5. **许可证红线**：Sapiens 权重（CC BY-NC）、VideoPose3D（CC BY-NC）、Ultralytics（AGPL）、MixSTE（无 LICENSE）商用需规避或联系作者；MMPose/rtmlib/MotionBERT/WHAM/TRAM/4DHumans 均 MIT/Apache 系可用。


---
*统计: 工具调用 49 次, reasoning 块 23 个*