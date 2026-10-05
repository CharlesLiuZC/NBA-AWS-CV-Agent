# BallState 填充方案 — 调研·需求分析·选型(2026-10-05 主Agent)

> 用户令:先系统信息搜集(GitHub/HF/arXiv/CVPR/社区博客),详析需求,再开发。
> 结论先行:**两阶段混合**——阶段1(立即,零训练)骨架持球近似填 `possessor`;阶段2(H800 空闲窗)YOLO 球检测微调填精确 `xy`+轨迹。

## 一、需求分析(BallState 三字段的优先级)

| 字段 | 消费方 | 优先级 | 理由 |
|---|---|---|---|
| **possessor** | PlayerAgent 决策(possession 分支)/事件检测 | 🔴 最高 | 无它 policy 全部退化 hold;渲染不依赖 |
| xy(像素/球场) | 渲染(球标记)/弹道扇形(D2) | 🟡 中 | overlay 已可无球运行 |
| vx/vy | 弹道预测/传球窗口 | 🟢 低 | 由 xy 差分可得 |

约束:离线 8.3Hz(延迟不敏感)/距赛 5 天/栈=ultralytics/源=1080P 广播(橙球+广告牌干扰)。

## 二、方案矩阵(调研实证)

| 方案 | 来源 | 优势 | 劣势 | 判定 |
|---|---|---|---|---|
| A. **WASB-SBDT** | [nttcom/WASB-SBDT](https://github.com/nttcom/WASB-SBDT)(BMVC'23,NTT,官方权重) | **pose-conditioned**(直接吃我们 kpts17)/遮挡鲁棒/多体育 SOTA 基线 | 官方类目=网球/乒/羽/足,**无篮球**;需 zero-shot 验证或微调;非 ultralytics 栈 | 阶段2 对比项 |
| B. **YOLO11n 球检测微调** | [Roboflow Universe 篮球数据集](https://universe.roboflow.com/browse/sports/basketball)(CC BY 4.0) | 栈零成本兼容/数据现成/H800 30min 级训练 | 小目标+运动模糊难点;数据质量参差需洗 | **阶段2 主选** |
| C. **骨架持球近似** | [Šajina'22 手球骨架交互](https://pmc.ncbi.nlm.nih.gov)/[SGA-INTERACT](https://arxiv.org)范式 | **零训练立即落地**/复用 kpts17/语义直接(手-球距离) | 仅 possessor 无全场轨迹/遮挡弱 | **阶段1 立即** |
| D. Where Is The Ball | [CVPRW'25](https://arxiv.org/abs/2506.05763)(VISTEC,项目调研已背书) | 检测+物理弹道一体 | 面向轨迹预测场景,当前过重 | 弹道期再启用 |
| E. HSV 橙色分割 | 传统 CV | 零依赖 | 广告牌/球衣橙干扰 | 作 C 的验证器融合 |
| 参考 | [TOTNet'25](https://arxiv.org/pdf/2508.09650)(遮挡跟踪)/[TrackID3x3](https://arxiv.org/pdf/2503.18282)(3x3 篮球单目)/[Roboflow sports](https://github.com/roboflow/sports)/[RF-DETR 社区方案](https://roboflow.com) | | | 情报存档 |

## 三、两阶段执行

### 阶段1(今日,零训练):骨架持球近似 `world_model/ball_possession.py`
- 每帧:各球员 wrist(kpt 9/10)/hip 邻域 R=80px 窗内做 HSV 橙色 blob 检测(篮球橙 H∈[5,25]°,S/V 高)
- 命中 blob 面积最大且最近 wrist 的球员 = possessor;blob 质心 = ball.xy(像素,confidence 诚实标注)
- 时间平滑:3 帧多数投票防闪变;possession 切换=事件候选(接 10/7 事件检测)
- 验收:抽 10 帧人工目检 possessor 正确率 ≥70%(遮挡/出画帧允许 abstain)

### 阶段2(H800 A/B 训练间隙,~30-60min)
- 下载 Roboflow 篮球球数据集(CC BY 4.0)→ YOLO11n 微调(球单类)
- 替换 blob 为检测框;WASB zero-shot 同帧对比(若惊喜则留作阶段3)
- 产出 `_annot/runs/ball_det/weights/best.pt` + world_model 集成开关

## 四、风险与纪律
- 篮球在手中常被遮挡——possessor 允许 null(上一持有者保持,I-2:不猜)
- 广告牌橙色误检→用"必须在某球员 R 内"约束(C 的结构性优势)
- 本方案不声称球轨迹精确(那是阶段2/弹道期的事)
