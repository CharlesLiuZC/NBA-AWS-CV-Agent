# NBA × AWS BroadcastCode「深度赛场」
## CourtWorld：从普通转播视频重建可推演的篮球世界模型

**版本：v1.0｜日期：2026-10-01**

> 目标不是只做“视频上画框 + LLM 解说”，而是把一段普通 NBA 转播画面转换成一个可查询、可推演、可回放、可反事实模拟的 **数字球场（Digital Court World）**：10 名球员 + 篮球 + 球场 + 姿态 + 速度/加速度 + 战术关系 + 不确定度。Agent 再基于这个世界状态决定“此刻该解释什么、该画什么、该模拟什么”。

---

# 0. 结论先行

这个方向**可行，而且比单纯复刻 NBA/AWS 官方指标更有竞争力**，但必须做一个关键修正：

1. **不要给每位球员分别训练一个完整世界模型。**
   - 更合理的是：**一个共享的多智能体篮球世界模型 + 球员身份 Embedding / Adapter**。
   - 共享模型学习篮球共性的动力学、空间约束、战术互动；球员个体模块学习某位球员特有的起速、急停、转向、投篮区域、持球节奏、传球偏好等。

2. **不要宣称从普通单机位直播画面“还原 Hawk-Eye 级别真实 29 点 3D”。**
   - NBA 官方系统依赖场馆光学追踪系统，29 个身体点以 3D 坐标、60 Hz 采集。
   - 本次比赛给的是普通直播画面，存在遮挡、透视、镜头运动、切镜、球员过小等问题。
   - 我们能做到的是：**Broadcast-to-World Approximate Reconstruction（带置信度的近似世界重建）**。

3. **世界模型应该服务于“反事实”和“预测”，而不只是做漂亮的 3D。**
   - 暂停关键回合；
   - 预测未来 0.5–3 秒的多种合理走位；
   - 对“投/传/突”“协防/不协防”“换防/不换防”进行短时 rollout；
   - 比较这些未来状态的 xFG-like、失误风险、篮板位置、EPV/Leverage proxy；
   - 再由 Agent 生成一句真正有因果证据链的解说。

4. **比赛工程上采用“双速流水线”。**
   - 全视频跑轻量稳定的 tracking / court mapping / event timeline；
   - 只有关键时刻跑昂贵的 3D pose、球路、世界模型、历史相似回合检索。
   - 这样最适合 48 秒视频、有限比赛时间和未知 AWS 资源配额。

---

# 1. 官方 NBA × AWS 技术到底做了什么

## 1.1 29 点 × 3D × 60 Hz

NBA 官方的 Inside the Game 系统建立在场馆级光学追踪之上：每名球员身体 29 个点，输出 3D 坐标，每秒 60 次。Expected FG% 会使用出手前约 1 秒的姿态/运动特征，例如：

- 投篮距离；
- 身体垂直倾角；
- 头部朝向；
- 球员速度、朝篮筐速度；
- 髋部旋转速度；
- 起跳/滞空；
- 最近防守者手到球的距离；
- 防守手相对高度；
- 干扰视线程度；
- 防守者速度与方向；
- Defensive Pressure。

官方还明确把跳投和篮下终结分成两套模型，并刻意保持 player-agnostic，以衡量“这次出手本身有多难”。

## 1.2 Gravity 不是“离得近就是有引力”

Gravity 的核心是：

> **实际防守压力 DPS − 在当前球与球员位置条件下应有的期望防守压力 Expected DPS**

因此它度量的是某位进攻球员让防守阵型**偏离正常分配**的程度，而不是单纯距离。

值得注意：官方 Defensive Pressure Score 虽然底层能拿到 29 点姿态，但现阶段 DPS 公开说明里主要使用球员 **center of mass** 坐标，计算 5×5 共 25 对攻防压力关系，并进行时间平滑与最优对位匹配。因此我们不应把“29 点”错误理解成“每个高级指标都直接吃 29 个关节”。

## 1.3 Leverage 已经在做“反事实”

AWS 2026 年公开的 Leverage 架构已经明确使用 counterfactual modeling：对每个回合构造若干替代结果，例如“这个球如果没进”“如果没有抢到前场篮板”“如果这次失误没有发生”，再比较 win probability 差异，并把信用分配给场上 10 名球员。

这意味着：**“世界模型 + 反事实”不是偏离题目，反而是沿着 NBA/AWS 官方路线往前走一步。**

## 1.4 Play Finder 已经证明“相似回合检索”是正确产品方向

NBA/AWS 官方 Play Finder 使用 Bedrock + SageMaker 分析跨数千场比赛的球员移动，进行相似 play 的即时搜索和历史上下文提示。因此我们在比赛中做：

- 当前回合 embedding；
- 历史相似回合 Top-K；
- “这球和某球员此前某类回合的相似度”；

既合理，又能与官方产品叙事对齐。

---

# 2. 本赛事真正的技术边界

赛题输入是**普通转播画面，不是 Hawk-Eye 多相机原始流**。因此最重要的工程原则是：

> **能估计的估计，不能观测的输出分布和置信度，不伪造厘米级真值。**

### 可稳定恢复

- 球员/裁判检测；
- 球队归属；
- 多目标 Track ID；
- 球场 2D 世界坐标（x,y）；
- 球员速度、距离、热区；
- 急停、变向、切入、协防等运动事件；
- 关键帧 2D 姿态；
- 球的 2D 飞行轨迹；
- 比赛事件时间线。

### 可近似恢复

- 单人局部 3D 骨骼；
- 根节点世界坐标 + 相对骨骼 3D；
- 起跳高度、身体倾角、髋肩朝向；
- 球的 3D 抛物线；
- 防守手相对出手点高度；
- COM 加速度与落地冲击 proxy。

### 不应无条件声称真实可恢复

- 真实地面反作用力 Ground Reaction Force；
- 精确关节扭矩；
- Hawk-Eye 官方原生 29 点的逐点厘米级位置；
- 被遮挡球员完整真实动作；
- 严格物理意义上的肌肉受力。

产品 UI 中应把后者命名为：

- **Kinematic Load Proxy（运动学负荷代理）**；
- **Deceleration Load（减速负荷）**；
- **Change-of-Direction Load（变向负荷）**；
- **Landing Load Proxy（落地冲击代理）**；

而不是直接显示“膝盖承受 1870N”这种不可靠数字。

---

# 3. CourtWorld 总体架构

```text
                        ┌──────────────────────────┐
                        │  NBA broadcast video     │
                        └────────────┬─────────────┘
                                     │
                 ┌───────────────────▼───────────────────┐
                 │ 1. Perception / CV                     │
                 │ cut · player · ball · pose · jersey    │
                 └───────────────────┬───────────────────┘
                                     │
                 ┌───────────────────▼───────────────────┐
                 │ 2. Court Spatial Reconstruction         │
                 │ homography · camera · world XY · 3D    │
                 └───────────────────┬───────────────────┘
                                     │
                 ┌───────────────────▼───────────────────┐
                 │ 3. Structured World State               │
                 │ players + ball + pose + events + conf  │
                 └──────────────┬──────────────┬──────────┘
                                │              │
              ┌─────────────────▼───┐    ┌────▼─────────────────┐
              │ 4A. World Model      │    │ 4B. Similar Play DB   │
              │ forecast/counterfact │    │ vector retrieval      │
              └─────────┬────────────┘    └──────────┬───────────┘
                        │                            │
                        └────────────┬───────────────┘
                                     │
                 ┌───────────────────▼───────────────────┐
                 │ 5. Broadcast Analyst Agent             │
                 │ evidence → metric → tactic → narration │
                 └───────────────────┬───────────────────┘
                                     │
          ┌──────────────────────────▼──────────────────────────┐
          │ 6. Render + Interactive Digital Twin                │
          │ video overlay · 2D minimap · 3D court · TTS        │
          └─────────────────────────────────────────────────────┘
```

---

# 4. 世界状态：从视频变成可推演的“篮球状态空间”

每个时间步定义：

```python
S_t = {
  "court": {"camera", "homography", "rim", "court_lines"},
  "game":  {"clock", "shot_clock", "score", "period", "possession"},
  "players": [
    {
      "id", "team", "track_id",
      "root_xyz", "velocity_xy", "accel_xy", "heading",
      "pose_3d_or_latent", "pose_confidence",
      "ball_relation", "defender_relation",
      "role_latent", "player_embedding"
    } x 10
  ],
  "ball": {
      "xyz", "velocity_xyz", "holder", "flight_phase", "confidence"
  },
  "events": [...],
  "uncertainty": {...}
}
```

世界模型学习的是：

```text
p(S[t+1:t+H] | S[t-K:t], intention/action latent, player embeddings)
```

输出**多模态概率分布**，而不是只输出一条“未来轨迹”。篮球的未来天然有分支：持球人可能投、传、突；防守可能换防、夹击、沉退。

---

# 5. CV 感知与世界坐标还原

## 5.1 镜头切换检测

- PySceneDetect：先把视频按镜头拆开。
- 每次切镜必须重新启动球场标定，避免 homography 跨镜头污染。

## 5.2 球场标定：整个系统最重要的一步

推荐路线：

1. 篮球场线 / 关键点检测；
2. 用已知 NBA 球场几何建立 2D 模板；
3. RANSAC 求 Homography；
4. 通过线段、罚球区、三分线、底线做重投影误差优化；
5. 帧间用 Kalman/ECC 平滑；
6. camera pan/zoom 明显变化时重新锚定。

候选：

- KaliCalib：篮球原生 camera calibration 基线；
- 自有/公开篮球场关键点 YOLO/RF-DETR；
- DeepLSD + 线几何约束精化。

得到：

```text
pixel (u,v) → court floor (x,y)
```

这是后续速度、热力图、跑位、Gravity proxy、世界模型全部成立的前提。

## 5.3 球员检测与 MOT

**Baseline：** RF-DETR / YOLO11 + ByteTrack/BoT-SORT。

**升级：** Deep-EIoU（体育快速运动）、TeamTrack/SportsMOT 域适配。

状态融合：

```text
appearance embedding
+ team color
+ jersey OCR
+ court xy continuity
+ pose feature
+ tracklet voting
```

避免单纯依赖外观 ReID，因为转播中球员经常尺寸很小、遮挡严重。

## 5.4 身份识别

- 队伍：球衣颜色 embedding + 聚类；
- 号码：姿态引导背部/胸部 crop + OCR，跨 tracklet 投票；
- roster：比赛元数据限定候选集合；
- 模糊时允许 `TEAM_A_PLAYER_3`，不要硬猜球员姓名。

## 5.5 2D Pose

优先：**RTMO / RTMPose**，因为多人小目标与实时性更合适。

策略：

- 不是整帧盲跑高分辨率 pose；
- 先检测人，再对 track crop 跑 pose；
- 关键事件才用高分辨率 crop；
- 普通帧可以 2–3 帧一次 pose，时序插值。

## 5.6 2D → 3D

### 快速版

`RTMO 2D keypoints → MotionBERT → relative 3D skeleton`

再用脚点/人体根节点和 court homography 把骨架锚定到球场世界坐标。

### 精细版（关键时刻）

候选：

- WHAM；
- TRAM；
- GVHMR。

这些方法更适合输出 world-grounded 3D human motion，但广播多人物时计算量大，因此只建议对 shooter / primary defender 等 1–2 人跑。

### 29 点兼容层

可以定义一个**内部 29-joint canonical skeleton**，将 COCO/Halpe/SMPL 关节重定向为 29 个节点用于视觉统一。

必须在技术文档注明：

> 这是本项目的 29-point compatible visualization schema，不声称与 Hawk-Eye 私有 29 点定义逐项一致。

---

# 6. 球追踪 + 球路预测

## 6.1 球追踪

首选：

- WASB-SBDT：体育球类时序检测/跟踪，已有篮球方向模型；
- 自训练 RF-DETR/YOLO small-object detector 作为 detector；
- temporal heatmap / Kalman / InpaintNet 补遮挡。

## 6.2 从 2D 弧线到 3D 球路

出手后把球视为具有强物理先验的非对称 agent：

```text
x(t), y(t), z(t)
≈ projectile + drag (+ optional spin/Magnus)
```

可结合：

- 球场/篮筐世界几何；
- camera model；
- 球检测观测；
- 篮筐高度 3.05m；
- 重力先验；
- GraviCap/ball3d 的思想。

做带噪最小二乘或 EKF/UKF 拟合，再用 Monte Carlo 扰动初速度/检测误差，得到：

- 未来轨迹均值；
- 90% trajectory tube；
- rim-crossing distribution；
- **Ball-flight make probability**。

## 6.3 必须分开两个概率

**A. Shot Difficulty / xFG-like：**

出手瞬间以前，依据姿态、位置和防守压力判断“这次出手本身有多难”。

**B. Ball-flight Make Probability：**

球离手以后，根据已经观测到的球飞行轨迹判断“它目前看起来会不会进”。

两者不要混成一个百分比。

一个优秀 UI 可以这样显示：

```text
RELEASE
Shot Difficulty: 31%
         ↓ ball leaves hand
FLIGHT t=220ms
Trajectory Make Prob.: 68% → 82% → 91%
```

这会形成非常有电影感的“概率逐帧收敛”。

---

# 7. “受力图”应该怎样做才科学

普通单目转播难以直接反推真实 Ground Reaction Force，因此建议做 **Biomechanics Proxy Layer**：

### 可计算特征

- Center of Mass velocity / acceleration；
- horizontal deceleration；
- jerk；
- body lean；
- hip/knee flexion；
- hip/shoulder angular velocity；
- foot contact heuristic；
- takeoff/landing timing；
- change-of-direction angle；
- stop distance；
- defender collision/occlusion proximity。

### 可以呈现的指标

- Explosive Acceleration；
- Braking Intensity；
- COD Intensity；
- Landing Load Proxy；
- Balance Score；
- Torso Rotation；
- Release Stability。

### 最适合可视化

在 3D skeleton 上用局部发光/热度表示：

```text
脚踝/膝/髋：运动学负荷 proxy
躯干：旋转速度
重心：加速度向量
地面：刹车距离与切向方向
```

这比伪造真实“关节力矩”更可信，也更适合评委追问。

---

# 8. 世界模型：真正的差异化核心

## 8.1 不训练“10 个独立球员模型”

独立模型会丢掉最关键的东西——**互动**。

篮球运动不是：

```text
Player A trajectory + Player B trajectory + ...
```

而是：

```text
joint trajectory distribution of 10 players + ball
```

所以模型应采用共享多 Agent backbone：

```text
Shared Basketball Dynamics Transformer / Diffusion Model
     ├── player identity embedding
     ├── team/role embedding
     ├── ball-role embedding
     ├── court geometry embedding
     └── optional player adapter / LoRA
```

## 8.2 第一阶段：轨迹世界模型

最容易落地的数据是旧版 SportVU：10 名球员 + 球的 2D XY 时序。

可以直接参考/迁移：

- baller2vec；
- UniTraj；
- MART；
- CausalTraj（2026，有 NBA SportVU 训练模型/权重）；
- JointDiff（ICLR 2026，连续+离散联合的多 Agent 生成）；
- DynGroupNet 等动态分组模型。

训练目标：

```text
L = L_masked_reconstruction
  + λ1 L_future_trajectory_NLL
  + λ2 L_event_classification
  + λ3 L_ball_possession
  + λ4 L_tactic_contrastive
  + λ5 L_physics_constraint
```

不要只优化 ADE/FDE；更重要的是**联合一致性**：不能出现 5 个进攻人同时朝一个不存在的传球点跑。

## 8.3 第二阶段：Pose-conditioned World Model

在基础轨迹 token 上加入 compact pose latent：

```text
player_token = [x,y,v,a,heading,role,identity,pose_latent]
```

pose_latent 只需 64–128 维，不必直接把 29×3 全塞进 Transformer。

价值：

- 区分“同样站在三分线，但身体已经转向篮筐”与“背筐接球”；
- 识别起步、急停、投篮准备、掩护身体朝向；
- 改善 0.5–1.5 秒短时意图预测。

## 8.4 第三阶段：事件与结果 Heads

共享 latent 接多个任务头：

- `trajectory_head`：未来轨迹分布；
- `intent_head`：shoot / pass / drive / screen / cut / closeout / switch；
- `shot_head`：xFG-like；
- `turnover_head`；
- `rebound_head`；
- `control_field_head`；
- `EPV_head`；
- `highlight_head`。

多任务学习会比训练许多孤立小模型更适合“世界模型”叙事。

---

# 9. Counterfactual Engine：最值得做的演示

在关键帧 `t0` 克隆当前世界状态：

```text
Actual state S_t0
   ├── branch A: shoot
   ├── branch B: pass corner
   ├── branch C: drive left
   └── branch D: reset / pull out
```

防守也可以分支：

```text
Defender
   ├── stay home
   ├── help
   ├── switch
   └── blitz
```

对每个分支 rollout 32–128 个未来样本，计算：

- 最终空间结构；
- open-shot probability；
- turnover risk；
- rim pressure；
- rebound geometry；
- EPV proxy；
- win-probability / leverage proxy。

UI 不需要给用户看 128 条轨迹，只显示：

```text
Actual: contested pull-up        EPV proxy +0.31
Pass to corner (simulated)      EPV proxy +0.47
Drive left (simulated)          EPV proxy +0.39
```

以及 2–3 条代表性 translucent “ghost future”。

这就是比赛里可以讲的：

> **We don't only explain what happened. We simulate what could have happened.**

---

# 10. “Ghost Defense”与控制场

## 10.1 Ghost Defense

训练一个“正常防守响应模型”：

```text
expected defender positions = f(offense positions, ball, phase)
```

播放时同时画：

- 实际 defender；
- ghost defender（模型认为正常防守应在的位置）；
- 二者 displacement。

如果某球员导致协防者明显偏离 ghost 位置，就产生一种很直观的 Gravity 可视化。

## 10.2 Court Control Field

在球场网格上计算每队到达该位置的时间或控制概率：

```text
P(team controls cell | positions, velocity, heading)
```

可形成：

- drive lane opening；
- weak-side collapse；
- corner space；
- rebound control zone；
- passing window。

相比“每人头上堆 10 个数字”，控制场更直观。

---

# 11. 球员个人模型：用 Adapter 而不是整套 World Model

为每个球员维护轻量 `PlayerProfile`：

```text
PlayerProfile = {
  acceleration_distribution,
  top_speed,
  braking_signature,
  cut_angle_distribution,
  shot_zone_embedding,
  release_pose_embedding,
  drive_direction_prior,
  pass_target_prior,
  off_ball_route_clusters,
  historical_play_embedding
}
```

实现方式：

- ID embedding；
- FiLM conditioning；
- player-specific adapter；
- LoRA（若数据足够）；
- Bayesian prior / prototype memory。

这样才能回答：

> “同样的 closeout 和同样的位置，这个动作对球员 A 来说是常见选择，对球员 B 来说却是异常选择。”

这比为每位球员训练完全独立模型更稳、更省数据。

---

# 12. 历史相似回合与“经典镜头比较”

每个 play 生成三类 embedding：

1. **Spatial trajectory embedding**：10 人 + 球的相对轨迹；
2. **Tactical embedding**：screen/cut/help/switch 等结构；
3. **Pose/event embedding**：出手动作/终结方式。

检索 query：

```text
Q = weighted_concat(spatial, tactic, pose, context)
```

向量库返回 Top-K，再由 Agent 做二阶段 rerank：

```text
“这次侧撤步三分在空间结构上最像该球员过去的 3 个回合；
但这次最近防守手更接近，导致 Shot Difficulty 低 11pp。”
```

如果数据版权不允许直接播放历史视频，可只显示：

- 轨迹缩略图；
- skeleton replay；
- 统计差异；
- 合规来源链接。

---

# 13. Agent 应该做什么：不是“看视频瞎聊”

建议 Agent 做 orchestrator，而不是核心 CV 模型。

### 工具定义

```text
analyze_clip(video_id)
get_world_state(t)
get_event_timeline()
explain_moment(t)
forecast_play(t, horizon)
simulate_counterfactual(t, intervention)
fit_ball_trajectory(t_release)
retrieve_similar_plays(t)
query_official_nba_metrics(game_id)
render_replay(moment_id, overlays)
```

### Agent 决策逻辑

```text
1. 关键事件触发器发现 moment
2. 拉取结构化证据
3. 先检查 confidence
4. 决定“值得讲的唯一核心洞察”
5. 必要时跑世界模型/历史检索
6. 选择最多 2-3 个 overlay
7. 生成短解说
8. render
```

LLM 不应该直接从像素“猜战术”，而应该主要消费可验证结构化证据。

---

# 14. 最有表现力的“高光暂停”交互

假设一个高难度后撤步三分：

### T-1.0s
正常直播。

### T-0.35s
Agent 预测检测到 shot preparation：球员速度急降、髋肩旋转、持球位置上升。

### Release
视频短暂停 1–2 秒：

- shooter 3D skeleton；
- closest defender skeleton；
- 防守手→球距离；
- shooter body tilt；
- release position；
- Shot Difficulty 31%；
- 右侧 mini-court 画双方控制场。

### Flight
继续慢速播放：

- 球路 3D arc；
- 透明 uncertainty tube；
- Make probability 随观测收敛。

### Make
出现：

- actual trajectory；
- 过去相似回合；
- world model 的 alternative pass/drive ghost；
- 1 句 Agent 解说。

例如：

> “他没有得到真正的出手机会——最近防守手已经进入球路上方，但急停后仍保持较小的躯干侧倾；模型给这次出手约 31% 的赛况难度。球离手 280ms 后，飞行模型将命中概率更新到 86%。同类空间结构中，传向弱侧底角通常能制造更高的进攻价值。”

最后一句必须标注：`simulated counterfactual`，不能装成真实事实。

---

# 15. AWS 比赛落地架构

建议用 AWS 原生服务把“技术故事”和自动评分统一：

```text
CloudFront
   │
React / Next static site ───── S3 (video/render/json)
   │
API Gateway
   │
Lambda ───────────── DynamoDB
   │
Step Functions
   ├── preprocess / cut
   ├── CV inference job
   ├── court calibration
   ├── pose / ball / event
   ├── world-model inference
   ├── embedding + retrieval
   ├── AgentCore analysis
   └── render

Compute options:
  SageMaker endpoint / async inference
  ECS/EKS/EC2 GPU fallback (视比赛账号权限)

Bedrock AgentCore Runtime
  └── Broadcast Analyst Agent
       ├── analysis tools
       ├── retrieval tools
       └── render tools

Bedrock / available LLM
  └── evidence-grounded narration
```

### 推荐 AWS 服务清单

- **Amazon S3**：视频/模型输出/渲染资源；
- **CloudFront**：最终 URL；
- **AWS CDK**：全部 IaC；
- **Bedrock AgentCore Runtime**：比赛硬要求 Agent；
- **Step Functions**：复杂多阶段 CV/AI DAG；
- **Lambda**：轻量 glue；
- **DynamoDB**：事件、状态、任务元数据；
- **SageMaker / ECS / EKS / EC2**：CV / world-model 推理（按账号资源）；
- **Bedrock**：LLM/VLM；
- **S3 Vectors / OpenSearch**：相似 play 检索，选可用者；
- **CloudWatch / AgentCore observability**：运行观测。

### 重要工程原则

视频本体放 S3，Agent 传 `video_id / S3 URI / structured JSON`，不要把几十 MB 视频直接当 Agent prompt。

---

# 16. 开源与论文：优先级清单

| 模块 | 推荐 | 用法 | 风险/备注 |
|---|---|---|---|
| Detection | RF-DETR / YOLO11 | 球员、裁判、球 | Ultralytics 许可需注意 |
| MOT | Deep-EIoU / ByteTrack | 体育快速目标跟踪 | 比赛镜头切换需重关联 |
| Team/ID | TrackID3x3 + jersey OCR + ReID | 球员身份 | jersey 模糊时必须允许 unknown |
| Court | KaliCalib + court keypoints | pixel→court XY | KaliCalib repo 已归档，可当基线 |
| 2D pose | RTMO / RTMPose | 多人姿态 | 小目标分辨率是主要瓶颈 |
| 3D pose | MotionBERT | 快速 lifting | 原生 demo 多为单人，需 trackwise 改造 |
| World 3D | WHAM/TRAM/GVHMR | 关键球员精细 3D | 计算昂贵 |
| Ball | WASB-SBDT | 时序球追踪 | 要做 NBA 域微调 |
| Ball physics | GraviCap / ball3d | 3D 弧线 | 参数/许可逐项确认 |
| World model | baller2vec | NBA 多实体时序预训练 | 较老，但非常适合基线 |
| World model | MART | NBA 多 Agent 轨迹预测 | 官方代码/数据/ckpt 较友好 |
| World model | CausalTraj | NBA coherent forecasting | 2026，HF 有预训练权重 |
| World model | JointDiff | 连续+离散多 Agent 生成 | 2026，适合未来升级 |
| Similar play | tracking embedding + vector DB | Play Finder 类体验 | 需版权合规 |
| Embodied policy | SkillMimic / Learning to Ball | 技术启发、物理动作先验 | 不建议比赛日从零训练 |

---

# 17. 训练数据设计

## A. 轨迹世界模型

首选公开 2015–16 SportVU tracking：

```text
10 players + ball XY @ 25Hz
```

处理：

- 坐标统一成半场/全场米制坐标；
- offense direction normalization；
- possessions 切片；
- 角色排序不固定，使用 permutation-aware 模型；
- 球作为单独 asymmetric token；
- 随机 mask 10–30% 轨迹做重建；
- 随机时间缩放，增强适配不同 FPS。

## B. Tracking / ReID

- SportsMOT；
- TeamTrack；
- DeepSportradar NBA ReID；
- 自己采集的 NBA 合规训练视频。

## C. 3D pose

- SportsPose；
- WorldPose；
- 通用 Human3.6M / AMASS 预训练；
- 比赛视频只做弱监督/伪标签适配。

## D. 球

- WASB 模型 zoo；
- 自己标注少量 NBA 球 crop；
- shot flight 做物理先验增强。

---

# 18. 关键指标体系

## CV

- Detection: mAP；
- Tracking: HOTA / IDF1；
- Identity: player-ID accuracy；
- Court calibration: reprojection error；
- 2D Pose: OKS/PCK；
- 3D Pose: reprojection consistency + key-event plausibility；
- Ball: detection recall + trajectory gap recovery。

## Event

- shot/pass/screen/cut/drive F1；
- event timestamp MAE。

## World Model

- minADE / minFDE；
- NLL；
- calibration / coverage；
- collision / court-boundary violation；
- team-structure consistency；
- ball-possession consistency；
- counterfactual human plausibility。

## Product

- 48 秒视频处理时间；
- time-to-first-insight；
- overlay clutter rate；
- factuality；
- useful insight / moment；
- agent explanation evidence coverage。

---

# 19. 比赛优先级：真正应该先做什么

## P0：必须稳定（决定是否进决赛）

1. Court calibration；
2. Player tracking + team；
3. Ball track；
4. 2D minimap/world XY；
5. event timeline；
6. 官方 xFG/Gravity/Leverage 数据接入或解释；
7. AgentCore + CDK + CloudFront；
8. 非常干净、专业的 UI；
9. 自动失败降级机制。

## P1：形成差异化

1. 关键时刻 3D skeleton；
2. 3D ball arc + flight make probability；
3. World Model 1–2 秒未来 ghost trajectory；
4. Counterfactual branch；
5. Similar Play Retrieval。

## P2：路演彩蛋

1. Pose-conditioned world model；
2. biomechanics proxy；
3. full 3D court digital twin；
4. embodied policy / synthetic alternative replay；
5. generative virtual camera replay。

**不要让 P2 拖垮 P0。**

---

# 20. 两小时考试视频调优策略

比赛日下午拿到新视频后，不训练大模型，只做：

```text
T+00–10 min  ingest + codec + scene detection
T+10–25 min  court auto-calibration + manual/HITL repair
T+20–40 min  team colors + jersey/identity confirmation
T+30–55 min  tracking + ball + event pass
T+55–75 min  inspect low-confidence windows
T+75–95 min  deep key-moment pose + ball physics
T+95–110 min world-model + retrieval + commentary
T+110–120 min render + UI check + CloudFront final verification
```

大模型、世界模型、权重、前端模板、CDK Stack 必须赛前全部准备好。

---

# 21. 故障降级：这是黑客松最容易被忽视的冠军能力

每一层都有 fallback：

```text
3D pose fails
→ 2D skeleton + court XY

ball 3D fit fails
→ 2D arc only

jersey OCR fails
→ team + track ID

world model uncertainty too high
→ do not show counterfactual

historical retrieval missing
→ show archetype cluster, not named match

VLM disagrees with CV evidence
→ structured CV evidence wins
```

最终视频绝不能因为一个高阶功能失败而出现“空画面/错误结论”。

---

# 22. 评委一眼能记住的产品定位

建议把整个系统命名为：

# **CourtWorld — An Agent That Can See, Reconstruct and Imagine Basketball**

一句话：

> **普通转播告诉你发生了什么；CourtWorld 把比赛重建成一个可以被 AI 推演的世界，告诉你为什么发生、下一秒可能发生什么，以及如果当时做另一种选择会怎样。**

### 三层价值

**SEE** — 从视频识别球员、球、姿态和战术关系。

**RECONSTRUCT** — 将像素映射到球场世界坐标与 3D 数字孪生。

**IMAGINE** — 用世界模型做未来预测、反事实和历史相似回合检索。

这比“做一个更炫的字幕插件”更容易形成技术叙事闭环。

---

# 23. 最终推荐的产品 Demo 顺序（60–90 秒路演）

1. 原始普通直播画面：**“This is all our agent sees.”**
2. 点击 Analyze。
3. 画面瞬间出现球员 tracking → minimap。
4. 切到 3D CourtWorld：10 个小骨架 + 球在同一数字球场运动。
5. 高光出手自动暂停。
6. 显示 shooter / defender pose + Shot Difficulty。
7. 球离手，3D arc 和命中概率收敛。
8. 切出 2–3 条 ghost futures：投 / 传 / 突。
9. 弹出 “Similar historical plays”。
10. Agent 用一句话解释“为什么这个球难、还有什么更好的可能”。
11. 回到正常比赛，继续播放。

最后一句：

> **“We turn a basketball video into a world the agent can reason about.”**

---

# 24. 公开资料与开源资源索引

## NBA / AWS

- AWS re:Invent 2025 — NBA Inside The Game, Powered by AWS — Building the NBA’s New Stats Program: https://www.youtube.com/watch?v=K0dqsUVlkks
- NBA Expected FG%: https://www.nba.com/news/intro-to-expected-field-goal-percentage
- NBA Gravity: https://www.nba.com/news/intro-to-gravity-stat-nba-2025
- NBA Defensive Pressure Score: https://www.nba.com/news/understanding-defensive-pressure-score
- NBA × AWS partnership / Play Finder: https://www.nba.com/news/nba-aws-partnership
- AWS Leverage architecture: https://aws.amazon.com/blogs/media/how-the-nba-and-aws-built-an-ai-system-to-measure-what-actually-wins-basketball-games/
- AWS scalable multimodal video reference architecture: https://aws.amazon.com/blogs/machine-learning/unlocking-video-insights-at-scale-with-amazon-bedrock-multimodal-models/

## Multi-agent / World Model

- baller2vec: https://github.com/airalcorn2/baller2vec
- MART: https://github.com/gist-ailab/MART
- UniTraj: https://github.com/colorfulfuture/UniTraj-pytorch
- CausalTraj: https://github.com/wezteoh/causaltraj
- JointDiff: https://github.com/guillem-cf/JointDiff
- Data-Driven Ghosting: https://la.disneyresearch.com/publication/data-driven-ghosting/

## Pose / Tracking

- RTMO/MMPose: https://github.com/open-mmlab/mmpose
- rtmlib: https://github.com/Tau-J/rtmlib
- MotionBERT: https://github.com/Walter0807/MotionBERT
- WHAM: https://github.com/yohanshin/WHAM
- TRAM: https://github.com/yufu-wang/tram
- GVHMR: https://github.com/zju3dv/GVHMR
- Deep-EIoU: https://github.com/hsiangwei0903/Deep-EIoU
- TeamTrack: https://github.com/AtomScott/TeamTrack
- TrackID3x3: https://github.com/open-starlab/TrackID3x3

## Ball

- WASB-SBDT: https://github.com/nttcom/WASB-SBDT
- GraviCap: https://github.com/rishabhdabral/gravicap
- ball3d: https://github.com/lukaszgrad/ball3d

## Embodied / Physics-based Basketball

- SkillMimic: https://github.com/wyhuai/SkillMimic
- Learning to Ball: search by title “Learning to Ball: Composing Policies for Long-Horizon Basketball Moves” (SIGGRAPH Asia 2025)

## Dataset

- 2015–16 NBA SportVU merged tracking (HF): https://huggingface.co/datasets/dcayton/nba_tracking_data_15_16
- SportsMOT: https://github.com/MCG-NJU/SportsMOT
- WorldPose: https://github.com/eth-ait/WorldPoseDataset

---

# 25. 最后一句技术判断

如果目标是**最大概率做出完整、稳定、能让 NBA/AWS 技术评委记住的作品**，最佳路线不是“把 29 个骨骼点做得像官方截图”本身，而是：

> **可靠的 2D/世界坐标重建作为地基，关键时刻 3D pose + 球路作为视觉高潮，共享多智能体世界模型作为技术核心，Counterfactual + Similar Play 作为智能叙事，AgentCore 作为编排大脑。**

这套架构既尊重普通转播视频的可观测性边界，又真正体现了世界模型、具身运动先验、时空建模和 Agentic AI 的结合。
