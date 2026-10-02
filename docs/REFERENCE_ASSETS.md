# REFERENCE_ASSETS.md — 附件与参考资料 → 阶段映射

> 版本：v1.0 ｜ 生成：2026-10-02 ｜ 上游：[README.md](./README.md)
> 用户于第一阶段开发时提供的 8 个附件（4 zip + 4 PDF）盘点与阶段映射结论。
> **第一阶段不部署/不解压这些资产**——它们分别服务后续阶段，按下表时机启用。

## 1. 附件盘点（2026-10-02 实测）

| 附件 | 位置 | 规模 | 内容确认 | 映射阶段 | 启用时机 |
|---|---|---|---|---|---|
| supervisely-master.zip | D:\下载 | 3.3MB / 1772 项 | Supervisely 标注平台源码 | L3 身份层 / 数据扩充 | D2 门禁准备期（两队各 10 段 48s 片段标注）——**与 CVAT 二选一** |
| cvat-develop.zip | D:\下载 | 119.4MB / 3672 项 | CVAT 标注平台源码 | 同上 | 同上；CVAT 功能更全但需 Docker 部署，Windows 本机成本高，倾向 Supervisely 或 Roboflow |
| COCO-WholeBody-master.zip | D:\下载 | 10.3MB / 17 项 | COCO-WholeBody 数据集仓库 | P2 姿态 | **v3.0 已明确不上 133 点**（COCO-17 够用），仅作参考；冻结后不启用 |
| mmpose-main.zip | D:\下载 | 18.4MB / 2400 项 | MMPose 框架源码 | P2 姿态（RTMPose） | 冻结后再说；启用时优先 rtmlib 免 mmcv 路线（TECH_STACK §1.3） |
| CVPR.pdf | D:\下载 | 8.18MB | **已识别**：《From Broadcast to Minimap: Achieving State-of-the-Art SoccerNet Game State Reconstruction》（Constructor Tech，SoccerNet GSR 冠军方案） | **L2 空间层 / 战术板管线对标** | T2 自动标定门禁期（10/4）精读：其 broadcast→minimap 管线正是夺冠手册"技术轮五个数字"的对标论文（GSR 式视频→2D 战术板同构） |
| Worldpose.pdf | C:\Users\Charles\Desktop | 9.25MB | WorldPose：世界杯转播→全局 3D 姿态基准（arXiv:2501.02771，见《人体骨骼检索》A3） | P2 世界系 3D | 决赛技术轮叙事素材；若做 3D 彩蛋再读 |
| Cui_SportsMOT_...ICCV_2023_paper.pdf | C:\Users\Charles\Desktop | 6.46MB | **SportsMOT**：篮球/足球/排球多目标跟踪数据集（15 万帧） | P1 跟踪 | D2 门禁（ByteTrack vs Deep-EIoU 对比调参）与 ID switch 评测方法论 |
| Yeung_AthletePose3D_...CVPRW_2025_paper.pdf | C:\Users\Charles\Desktop | 2.21MB | AthletePose3D：运动 3D 姿态 benchmark（130 万帧生物力学） | P2 3D 姿态 | 同 WorldPose，技术轮素材 |

## 2. 阶段启用顺序（与 GATES_ACCEPTANCE.md 对齐）

1. **第一阶段（当前，T0/T1）**：不依赖任何附件——实时链骨架 + benchmark 框架 + git 基线，全部自研 + 既有权重。
2. **D2 门禁（10/3–10/4）**：读 SportsMOT 论文的评测协议（HOTA/ID switch 口径）→ 指导 ByteTrack vs Deep-EIoU 对比实验设计。
3. **数据扩充期（10/4–10/5）**：在 Supervisely / CVAT / Roboflow 中择一（评估部署成本后定），用于两队各 10 段片段的 GT 标注（D2/D3 门禁的评测集）。
4. **冻结后（10/8+）**：若 D1–D4 全绿且有余力，读 WorldPose/AthletePose3D 做技术轮叙事或 3D 彩蛋；COCO-WholeBody/mmpose 仅在重启 RTMPose（P2）时启用。

## 3. 环境事实记录（2026-10-02 实测，影响后续排期）

- **torch 已切换 CUDA 版**（用户操作）：torch 2.11.0+cu128 / torchvision 0.26.0+cu128，`cuda.is_available()=True`（RTX 4070 Laptop 8GB）。
- **重要实测结论（GPU vs CPU，逐帧小模型场景）**：yolo11n-pose 微调权重 640 逐帧推理，`cuda:0` p50=65.1ms（结果确在 GPU 上，WDDM kernel-launch/传输开销主导）**反而慢于 CPU p50=18.5ms**（蛟龙 7940HX）。→ 实时链默认 device=cpu（显式 `--device cuda:0` 可覆盖）；GPU 留给 960+ 档、P2 大模型（RTMPose/VLM）与批量离线。meta.json 已记录 `device` 字段。
- **首次端到端基准已归档**（`artifacts/benchmarks/bench-20261002-145908.json`，1080P 独行侠vs火箭目标域视频，CPU 模式）：
  - 640@10Hz-live：state age p50=32ms / p95=79ms，perceive p50=36.1ms，**零丢帧**，hwm=1；
  - 960@10Hz-live：age p50=47ms / p95=94ms，零丢帧；
  - 640 逐帧背压（holdout NFR-7 形态）：**29.8fps 消费能力 > 25fps 源**——逐帧实时可跟，age p50=328ms < 500ms stale 阈值（背压排队固有）。
- **域偏移已实证**（Gate 0-9）：480p 腾讯域视频（快船G6）前 5 秒 players/frame≈0.1，1080P CCTV 域（独行侠vs火箭）同口径 2.9——微调权重对 CCTV 域敏感，评测/基准必须用目标域素材。
- `ultralytics 8.4.165`（满足 ≥8.4.63 版本锁定区间）；`scenedetect 0.7.1` 主选切镜路径生效（1080P 开场检出 2 次转场）。
- 基准视频选定：`videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`（1080p@25fps，目标对阵，CCTV 域）。

## 4. 变更记录

| 日期 | 版本 | 变更 | 作者 |
|---|---|---|---|
| 2026-10-02 | v1.0 | 初版：8 附件盘点 + 阶段映射 + 环境事实 | 规划 agent |
