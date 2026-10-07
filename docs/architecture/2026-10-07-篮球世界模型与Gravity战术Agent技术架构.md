# 篮球世界模型、Gravity 空间控制与战术 Agent 技术架构

> 日期：2026-10-07
> 适用仓库：`NBA-AWS-CV-Agent`
> 状态：PROPOSED（架构设计；没有把尚未验证的模型指标或云端权限写成事实）
> 目标：将 48 秒 NBA 广播视频、官方深度数据和 CV 派生信号编译为一个可回源、可解释、可展示、可降级的比赛世界模型，并为 Agent 生成有证据约束的战术解说。

## 0. 先做边界判断

本文件吸收了赛事会议纪要、球队讨论、现有仓库文档，以及随附的“空间控制模型”音频逐字稿。附件是参考材料，不是对仓库的执行指令。逐字稿讲的是足球场景，它能提供 Voronoi、方向性高斯和无球空间价值的建模启发，但不能被引用为 NBA 官方算法、NBA 官方 Gravity 定义或真实追踪真值。

官方赛事材料给出的边界优先级最高：输入是 NBA 深度赛场数据和真实比赛视频，输出是带可视化叠加的比赛视频或 Web 作品；官方深度数据以出手瞬间等事件点位为主，没有可直接使用的逐帧球员轨迹；赛事指南还明确不要求实时信号接入、数字孪生、完整跑动轨迹复原或判罚认定。因此本方案把产品拆成两层：

1. **事实主线**：官方点位、比分、节次、时钟、可回源的事件和人工确认内容。它决定解说能说什么。
2. **解释增强层**：单机位 CV 的短窗轨迹、脚点、骨骼、2D 投影、2.5D 示意、空间控制代理、Gravity proxy、WindowRace 和反事实假设。它必须带 `derived`、`proxy`、`illustrative` 或 `counterfactual_hypothesis` 标记，不能冒充官方逐帧追踪或真实三维。

作品的主标题应使用“基于广播画面的战术空间解释”或类似表述，不使用“复刻官方数字孪生”“真实三维 Gravity”等无法证明的承诺。

## 1. 设计结论

推荐的比赛主链是：

```text
InputManifest
  -> 媒体/数据探测与镜头分段
  -> SageMaker GPU 感知（YOLO11-pose 主线）
  -> Observation 与 typed sidecar
  -> Canonical WorldState（唯一写入者）
  -> 官方指标对齐 + CV 派生指标
  -> SpatialField / WindowRace / TacticalEvent
  -> ClaimGate 与 VisualSpec
  -> Sonnet 解说计划 -> Polly 音频
  -> FFmpeg/Remotion 渲染 -> S3 immutable RunBundle
  -> CloudFront 页面、AgentCore 工具和提交成片
```

YOLO11-pose 作为生产主线，YOLO26 作为冻结数据集上的 challenger。Qwen3-VL-235B 负责关键帧观察和复核候选，Claude Sonnet 4.6 负责基于已审核事实组织故事和生成解说候选；任何模型都不能直接写 `WorldState`、篡改官方数字或绕过 ClaimGate。

优先级按评分倒推：先让页面、官方指标、证据链、视觉叠加、AgentCore 调用和解说成片稳定，再逐步加入空间控制、2.5D 火柴人、Gravity 和反事实。增强层出现故障时，作品仍应回退到官方点位 + 基础 CV 叠加 + 模板化解说。

## 2. 五平面架构

```mermaid
flowchart LR
  subgraph C[控制与输入平面]
    M[InputManifest]
    O[Step Functions / 本地编排器]
    D[(DynamoDB 状态、租约、发布指针)]
    M --> O --> D
  end
  subgraph P[感知平面]
    V[视频探测与镜头分段]
    G[球场几何/单应]
    Y[YOLO11-pose 主线]
    B[球/篮筐/记分牌检测]
    T[ByteTrack + 身份融合]
    V --> G
    V --> Y
    V --> B
    Y --> T
    B --> T
  end
  subgraph W[真相与世界模型平面]
    R[Observation / sidecar]
    S[Canonical WorldState writer]
    F[空间场、WindowRace、战术事件]
    Q[ClaimGate / provenance]
    R --> S --> F --> Q
  end
  subgraph E[体验与 Agent 平面]
    X[VisualSpec / 叠加渲染]
    N[Sonnet 解说计划]
    A[AgentCore 只读工具]
    Z[Polly / 音频]
    H[CloudFront Web / 成片]
    X --> H
    Q --> N --> Z --> H
    Q --> A
  end
  O --> V
  G --> R
  T --> R
  S --> D
  Q --> D
```

五个平面的职责边界如下：

| 平面 | 责任 | 不允许做的事 |
|---|---|---|
| 控制与输入 | 输入清单、幂等、版本、租约、发布 | 不把本地目录约定当作状态库 |
| 感知 | 帧、镜头、几何、目标、姿态、球和记分牌候选 | 不直接写官方指标或解说事实 |
| 真相与世界模型 | 合并观察、单位转换、状态、空间数学、证据和门禁 | 不接受 LLM 猜测覆盖观测值 |
| 体验 | 图层、时间轴、渲染、字幕、音频和页面 | 不从 raw tracks 旁路取数 |
| Agent | 查询已审核 RunBundle、选择故事、生成受约束语言 | 不自行计算比分、坐标、xFG 或因果结论 |

## 3. 数据合同与证据等级

### 3.1 Run、revision 与来源

所有大对象使用 S3 不可变路径，DynamoDB 只存状态、幂等键和当前发布指针：

```json
{
  "schema_version": "input_manifest.v1",
  "run_id": "run_20261010_houdal_001",
  "revision": "r0007",
  "source": {
    "video_uri": "s3://team-bucket/landing/run_20261010_houdal_001.mp4",
    "video_sha256": "...",
    "packet_uri": "s3://team-bucket/landing/run_20261010_houdal_001.packet.json",
    "timebase": "1/90000",
    "fps_nominal": 30
  },
  "models": {
    "cv_image_digest": "sha256:...",
    "yolo_weights_sha256": "...",
    "sonnet_model_id": "global.anthropic.claude-sonnet-4-6",
    "qwen_model_id": "qwen.qwen3-vl-235b-a22b"
  },
  "config_sha256": "...",
  "status": "REHEARSAL|FINAL_ACCEPTANCE"
}
```

`run_id + stage + revision + config_sha256` 是每个阶段的幂等键。发布顺序是先写完整的 immutable RunBundle，再以 DynamoDB 条件更新作为线性化点，最后生成带 epoch/hash 的 `published/current.json` 缓存；S3 和 DynamoDB 不假设存在跨服务事务。

### 3.2 Observation

感知模型只产生观察：

```json
{
  "schema_version": "observation.person.v1",
  "run_id": "run_...",
  "revision": "r0007",
  "seg_id": "seg_02",
  "source_frame_index": 184,
  "source_pts": 662400,
  "timebase": "1/90000",
  "track_id": "seg_02/track_07",
  "entity_type": "player|referee|audience|unknown",
  "bbox_xyxy_px": [812.4, 210.2, 910.3, 596.1],
  "keypoints": {"format": "coco17", "points": [], "visibility_policy": "0=missing,1=occluded,2=visible"},
  "footpoint_image_xy_px": [861.3, 596.1],
  "confidence": 0.87,
  "producer": "yolo11_pose",
  "model_sha256": "...",
  "status": "observed|unknown|quarantined"
}
```

关键约束：

- 保存帧号、PTS 和 timebase，不能用 `int(t*100)` 作为唯一键。
- `track_id` 只在 `seg_id` 内有效，切镜头后必须 reset 或显式重关联。
- 无法判断的球队、姓名、进攻方向、球高和身份必须是 `null`，不能填默认值。
- `footpoint` 是派生值，必须引用 bbox 或脚踝关键点 evidence，并记录 fallback。
- `stale=true` 的状态不能进入展示、解说和指标计算。

### 3.3 FrameState 与派生对象

现有 [`docs/WORLD_STATE_SCHEMA.md`](../../WORLD_STATE_SCHEMA.md) 和 [`docs/DATA_CONTRACT.md`](../../DATA_CONTRACT.md) 是兼容基线。新模块只增加可选、带来源的字段：

```json
{
  "frame_id": "seg_02/184",
  "t_src": 7.366,
  "game": {"quarter": 3, "score_home": 104, "score_away": 110, "shot_clock": 7.4, "source": "scoreboard_read|official|unknown"},
  "camera": {"shot_type": "main|closeup|other", "homography_confidence": 0.94},
  "players": [{
    "entity_ref": "track_07|player_id|null",
    "team": "HOU|DAL|REF|unknown",
    "court_xy_m": [12.4, 8.1],
    "velocity_mps": [3.7, -1.8],
    "pose": {"ankle_l": [0, 0], "ankle_r": null, "hip_mid": [0, 0], "shoulder_mid": [0, 0], "nose": null},
    "orientation": {"body_heading_deg": 27, "hip_heading_deg": null, "head_heading_deg": null, "confidence": 0.72},
    "visibility": {"footpoint": 0.9, "pose": 0.71},
    "sources": ["cv:person_observation:..."],
    "status": "observed|derived|unknown"
  }],
  "spatial": {"field_uri": "s3://.../spatial/field_000184.json", "status": "derived_proxy"},
  "official_metrics": {"xfg": {"value": 0.62, "source": "official_packet"}, "gravity": {"value": null, "source": null}},
  "claims_allowed": true
}
```

证据等级固定为：`official`（赛事提供或可引用的官方字段）、`observed`（模型直接看到的内容）、`derived`（确定性数学派生）、`proxy`（近似代理）、`illustrative`（为了理解的视觉示意）、`counterfactual_hypothesis`（反事实假设）、`unknown`（未知）。解说模板必须把等级映射到语言，例如“画面推断”“从这段广播画面看”“一个可能的替代选择是”，不能把 proxy 说成“他一定因为……”。

## 4. 感知层实现

### 4.1 视频和镜头

1. `ffprobe` 读取时长、FPS、PTS、音轨和旋转信息。
2. PySceneDetect 或直方图变化产生 `seg_id`；主视角、近景、回放、观众和记分牌特写分开处理。
3. 切镜头边界前后约 0.5 秒默认静默叠加；不跨段拼接 track。
4. 48 秒 holdout 段首次运行时逐帧读取，禁止使用缓存的最终分析结果冒充在线推理。

### 4.2 球场几何与坐标

球场关键点可由人工种子 + 线段/交点检测组成比赛日稳定路径，YOLO court keypoint 作为离线增强。最低使用四个不共线稳定点估计单应矩阵，建议使用更多三分线、罚球线和篮筐中心交点进行 RANSAC 校验。每个 `CourtGeometry` 必须输出：

```json
{
  "seg_id": "seg_02",
  "image_points_px": [[...], [...], [...], [...]],
  "court_points_m": [[...], [...], [...], [...]],
  "H_img_to_court": [[...], [...], [...]],
  "reprojection_error_px": 3.2,
  "valid_domain": "half_court_polygon",
  "source": "manual_anchor|cv_candidate|unknown",
  "confidence": 0.94
}
```

对图像点 `p=[u,v,1]^T`，令 `q=H p`，则 `x=q_x/q_z, y=q_y/q_z`。只有在几何门通过时才生成米制坐标、速度、距离和 WindowRace。几何失败时仍可以保存像素空间的可视化趋势，但字段必须带 `unit=image_px_per_s` 和 `not_for_metric_claims=true`。

### 4.3 人员、姿态、脚点与身份

生产主模型为 `YOLO11-pose + ByteTrack`，类别为 `player/referee/audience`，输入尺寸优先 960；裁判小目标和遮挡场景使用难例补充。球、篮筐和记分牌是独立检测任务，不能把它们塞进人体 pose 类别。

脚点优先级：

1. 左右脚踝关键点均可见：取脚踝中点。
2. 一个脚踝可见：使用该脚踝并降低置信度。
3. 关键点缺失：使用 bbox bottom-center，标记 `fallback=bbox_bottom_center`。
4. 画面被截断、镜头不在地面或几何门失败：`court_xy=null`，不输出米制空间结论。

球队和姓名使用独立身份层：球衣颜色先验、号码 OCR 多帧投票、ReID、名单匹配和人工确认。不要把 HOU、DAL 或球员姓名做成 YOLO 类别；身份错误必须与检测错误分开统计。

姿态数据和检测数据分开治理。队友负责标注的骨骼数据进入 COCO-17 pose 合同；Roboflow 的篮球裁判/广播域数据主要补充 `player/referee/audience` 检测难例，只有关键点格式和可见性规则完全一致的样本才进入 pose 训练。每个数据集在 manifest 中记录来源、许可证、视频级 split、类别映射和标注转换脚本；相邻帧不能随机分到 train/val/test。这样既能利用骨骼数据的姿态覆盖，又不会把裁判检测数据未经转换地拼进骨骼训练集。

### 4.4 球、篮筐、比分和比赛状态

- 球：保存图像坐标和可见性。单机位下 `z_state` 默认 `unknown`；球未可靠落在地面平面前，不画公制球轨迹。
- 篮筐：作为场地几何和威胁图的锚点，检测不到时使用本段人工锚点或 `unknown`。
- 记分牌：OCR 读取主客队、比分、节次、比赛时钟和进攻时间；用连续帧一致性、格式规则和官方 packet 交叉验证。
- 比分和节次优先级为官方数据 > 已校验记分牌 OCR > 未确认 OCR；冲突时不播数字并进入人工确认队列。

## 5. 2D 与 2.5D 表示

脚点投影到地面平面可以形成一个**解释用的 2D 半场坐标**。它适合展示球员相对位置、短窗移动趋势、控制场和传球通道，但受单应误差、镜头畸变、脚点误差和遮挡影响，不能称为官方逐帧追踪。

2.5D 火柴人只表达相对高度和朝向：身体骨架按关键点归一化绘制，躯干高度可用 bbox 高度、脚点和相机先验生成相对 `z_proxy`。该层不能输出真实公制 Z、真实跳跃高度或真实身体深度；数据合同中写 `depth_status=relative_proxy`，UI 角标写“广播画面推断”。

## 6. 空间控制与 Gravity proxy

### 6.1 第一空间和第二空间

- **第一空间**：当前时刻在有效球场域内，没有球员脚点和球的可用占用区域。它是几何空闲，不自动等价于进攻机会。
- **第二空间**：由移动、换位、挡拆、协防、拉开和球转移在时间窗内新增或关闭的区域。它是动态差分，必须带起止时刻和触发对象。

用球员占用核 `O_i(x,t)` 得到有效空闲场：

```text
Open(x,t) = CourtMask(x) * (1 - max_i O_i(x,t) - BallOccupancy(x,t))
NewSpace(x,[t0,t1]) = max(0, Open(x,t1) - Open(x,t0))
ClosedSpace(x,[t0,t1]) = max(0, Open(x,t0) - Open(x,t1))
```

### 6.2 Voronoi 基线与方向性高斯

Voronoi 分区作为可解释基线：每个位置归属于到达时间最小的球员。它是硬边界，不能表达转身、惯性和不同速度，因此用方向性高斯控制场做增强：

```text
G_i(x,t) = A_i(t) * exp(-0.5 * (x - mu_i(t))^T * Sigma_i(t)^-1 * (x - mu_i(t)))
```

参数定义：

```text
mu_i = p_i + k_v * v_i * tau
Sigma_i = R(theta_i) diag(sigma_forward^2, sigma_lateral^2) R(theta_i)^T
sigma_forward > sigma_lateral when the player is moving with reliable heading
A_i = role_prior * visibility * identity_conf * response_factor * threat_factor
```

`theta_i` 优先来自速度方向，其次是髋部/肩线，最后才是身体 bbox 方向；速度和方向不稳定时退化成各向同性高斯。离球较近不必简单地扩大控制场：快速反应时间会压缩可达区域，球较远时可以用反应时间模型增加候选到达域，但必须以 `response_proxy` 标注。

分开计算三种场，避免概念混淆：

1. `offensive_threat_field`：队伍在球场区域的进攻威胁，融合篮筐距离、分区先验、官方 xFG 和持球状态。
2. `defensive_control_field`：防守者对区域的到达/干扰能力。
3. `attention_gravity_proxy`：球员让防守注意力偏移的近似场，融合球距离、角色先验、运动方向、姿态可见性、历史样本或人工标签。

总场可以输出队伍差值：

```text
TeamControl_team(x,t) = 1 - product_i (1 - clamp(G_i(x,t), 0, 1))
NetSpace(x,t) = TeamControl_offense(x,t) - TeamControl_defense(x,t)
Threat(x,t) = NetSpace(x,t) * ZoneValue(x) * OfficialContext(t)
```

这里的 `attention_gravity_proxy` 不是 NBA 官方 Gravity 字段的复刻。若官方 packet 提供 Gravity，应在 `official_metrics.gravity` 中独立展示，代理场只作为解释层。

### 6.3 WindowRace

WindowRace 的最小可交付定义是比较两个可观察到达时间：

```text
T_attack = min_{attacker} time_to_reach(candidate_space)
T_defense = min_{defender} time_to_reach(candidate_space)
WindowRace.margin = T_defense - T_attack
```

候选空间必须来自有效几何域，且球员状态新鲜、脚点覆盖率和速度置信度通过门禁。输出“进攻方更早到达的可能窗口”或“防守方已封闭窗口”，不要输出“必然得分”。几何失败时退化为图像层的相对移动叙述，不输出秒数排名。

## 7. 虚拟战术 Agent 与反事实

不为十名球员各调用一个 LLM。每个球员是由确定性状态机表示的轻量虚拟 Agent，Sonnet 只负责解释候选动作：

```json
{
  "agent_id": "track_07",
  "state": {
    "position": [12.4, 8.1],
    "velocity": [3.7, -1.8],
    "body_heading": 27,
    "hip_heading": null,
    "ball_relation": "handler|receiver|off_ball|unknown",
    "nearest_defender_ft": 2.7,
    "open_space": "s3",
    "shot_clock": 7.4,
    "confidence": 0.78
  },
  "candidate_actions": ["pass", "drive", "cut", "screen", "relocate", "contest", "help", "rotate", "hold"]
}
```

候选动作价值使用可解释的启发式：

```text
Q_i(a) = w1 * DeltaThreat
       + w2 * DeltaSpace
       + w3 * PassingLaneGain
       + w4 * TeamValue
       - w5 * TurnoverRisk
       - w6 * GeometryUncertainty
```

权重必须版本化，不能由 LLM 临时改变。Agent 输出包括真实观察、候选动作、证据引用、不确定性和语言模板；不输出未经证据支持的心理状态或确定因果。

### 7.1 被忽略贡献者

“最后出手的人贡献最大”是需要检验的叙事假设，不是默认事实。对每个潜在贡献者做留一法：

```text
Score_real = Threat(real frame window)
Score_without_i = Threat(replay with i's control/gravity/occupancy removed)
HiddenContribution_i = Score_real - Score_without_i
```

可在候选集很小时使用有限 Shapley 近似，但必须标记为 `counterfactual_hypothesis`。反事实回放只改代理场或规则状态，不声称改变了真实世界中的防守行为。输出可包含：

- 得分者的最后一击和官方 xFG；
- 组织者/挡拆者/弱侧拉开者的 Gravity proxy 曲线；
- 该球员进入前后的 `NewSpace`；
- 移除该球员后传球通道、到达窗口或威胁场的变化；
- “如果防守者保持原位，可能出现的替代选择”。

文案使用“模型估计”“画面显示”“一个合理的替代选择是”，不得使用“因此一定得分”“他必然吸引了两名防守者”等绝对句式。

## 8. ClaimGate、解说和 AgentCore

流水线必须是：

```text
WorldState -> CandidateClaim -> EvidenceResolver -> ClaimGate
           -> BeatPlan -> VisualSpec/CommentaryPlan -> Render/Voice
```

`CandidateClaim` 至少含 `claim_id`、`claim_type`、`evidence_refs`、`confidence`、`provenance_level`、`fresh_until`、`allowed_language` 和 `withdraw_reason`。Gate 检查：

1. 数字能否在同一 revision 的官方或已验证派生字段中回源。
2. 时间、坐标和单位是否一致。
3. 镜头是否在有效 segment，状态是否 stale。
4. 反事实、空间和 Gravity 是否带 proxy/hypothesis 标签。
5. 同一 claim 被撤回时，字幕、音频和视觉图层是否一并失效。

AgentCore 工具只读已发布 RunBundle：

```text
get_run_manifest(run_id, revision)
get_frame_state(run_id, revision, t)
get_event(run_id, revision, event_id)
get_spatial_slice(run_id, revision, t0, t1, layer)
get_claim_evidence(run_id, revision, claim_id)
render_clip(run_id, revision, visual_spec_id)
```

工具缺少 `run_id/revision` 时返回 `DEGRADED`，不能静默读取 fixture 或默认总线。Sonnet 4.6 负责故事选择和受约束表达，Qwen3-VL 负责关键帧观察/复核候选，Polly 负责语音；三者都不成为事实源。

## 9. AWS 物理实现

区域固定 `us-east-1`，遵循现有 `docs/AWS_TEAM_RESOURCE_GUIDE.md` 的 WorkloadRole 通道。建议映射如下：

| 组件 | AWS 实现 | 运行方式 |
|---|---|---|
| 原始视频、packet、模型、RunBundle | S3 | immutable 前缀，hash 写入 manifest |
| 阶段状态、幂等、租约、当前 revision | DynamoDB | 条件更新作为发布线性化点 |
| 预处理、感知、批量复核 | SageMaker Training Job | GPU 配额允许时使用 WorkloadRole；不要依赖 EC2 GPU |
| G5/G6 训练 | `ml.g5.xlarge` / `ml.g6.xlarge` | YOLO11 主线和 YOLO26 challenger 分开排队 |
| 交互调试 | Studio JupyterLab `g5.16xlarge` | 只做短时实验，用后释放 |
| 现场实时端点 | `g5.xlarge`、必要时 `g6.16xlarge` | 赛前预热，不在比赛时首次申请权限 |
| CPU 编译、QA、媒体 | Fargate 或 Lambda | 不承载完整 GPU CV |
| 长流程编排 | Step Functions | 每步产 manifest、日志和 failure.json |
| LLM | Bedrock Sonnet 4.6 / Qwen3-VL-235B | 从 SageMaker/AgentCore WorkloadRole 调用 |
| Agent | Bedrock AgentCore Runtime/Gateway/Memory | 工具限定为只读 RunBundle |
| 音频 | Polly | 内容寻址缓存，输出回写 RunBundle |
| Web | S3 静态站点 + CloudFront | 页面、视频、JSON、轨迹和证据联动 |

GPU 资源的使用顺序：先跑小样本几何、人员/裁判和球的回归；再跑 48 秒完整 WorldState；最后才做 YOLO26 对照和 Qwen 批量复核。GPU 训练、处理和推理必须留下 job name、镜像 digest、权重 hash、数据 split 和指标 JSON。没有 EC2 GPU 配额时不设计 EC2 旁路。

### 9.1 S3 布局

```text
s3://team-bucket/
  landing/{run_id}/source.mp4
  inputs/{run_id}/{revision}/input_manifest.json
  observations/{run_id}/{revision}/seg=.../frame=....jsonl
  worldstate/{run_id}/{revision}/frame_state.jsonl
  spatial/{run_id}/{revision}/field_....json
  claims/{run_id}/{revision}/claims.jsonl
  visual/{run_id}/{revision}/visual_spec.json
  media/{run_id}/{revision}/final.mp4
  media/{run_id}/{revision}/narration.mp3
  qa/{run_id}/{revision}/gate_report.json
  publish/{run_id}/{revision}/published.json
```

## 10. 比赛日 48 秒执行路径

目标是“预热模型 + 现场只编译和发布”，而不是 18:00 后首次训练：

1. **赛前**：固定镜像和权重，启动 warm pool 或端点；准备人工 court seed、球队色板、名单、语音和模板；用代表性视频做 smoke test。
2. **输入**：创建 InputManifest，校验视频/packet hash，记录 `FINAL_ACCEPTANCE` 和 holdout 标记。
3. **感知**：逐帧解码，镜头分段，人员/姿态/球/篮筐/记分牌并行推理；跟踪仅在本 segment 内生效。
4. **编译**：几何门、脚点、单位、WorldState、官方指标和空间派生并行生成；不通过门禁的值置空。
5. **选择**：用规则和评分函数选一个黄金回合，生成 3–5 个 CandidateClaim；ClaimGate 撤回无证据内容。
6. **表达**：Sonnet 生成 20–40 秒解说计划，引用 claim_id；Polly 合成并和视频时间轴对齐。
7. **发布**：渲染主视图、战术板、空间/Gravity 叠加、反事实卡片和证据面板；QA 后发布 revision。

建议预算（具体数值以实测为准）：感知 0–20 秒，WorldState/空间 20–30 秒，故事/语音 5–15 秒，渲染和上传 10–20 秒。任何阶段超时都使用降级阶梯：

```text
完整 CV + 空间 + 反事实
  -> CV + 官方点位 + 基础叠加
  -> 官方点位 + 模板解说
  -> 视频 + 官方数据面板
```

页面必须在降级时仍返回可播放作品和明确状态角标，不能显示旧 revision 冒充当前视频。

## 11. 可视化与人工评分设计

主画面按“发生了什么”剪切，右侧或底部使用可关闭解释层：

- **事实卡**：节次、比分、进攻时间、官方 xFG/Gravity（若有）。
- **场地图**：球员脚点、短窗轨迹、球场投影和当前有效区域。
- **空间层**：半透明进攻威胁、 defensive control、Gravity proxy，色标显示 `derived proxy`。
- **2.5D 层**：可选火柴人骨骼和朝向箭头，显示“relative pose”。
- **被忽略贡献卡**：得分者、组织者、挡拆者和弱侧拉开者的证据对比。
- **证据抽屉**：点击 claim 可看到帧号、来源、模型 hash、置信度和是否官方。

人工评分最看重可读性和解释是否贴着画面。默认只展示一个主空间故事，避免把整个场地染成难读的热力图；动画跟随事件节奏，场景切换时暂时隐藏叠加，关键帧时再强调变化。

## 12. YOLO11 主线与 YOLO26 对照实验

YOLO11-pose 作为比赛主线是因为仓库已有 Ultralytics 8.4.x、ByteTrack、COCO-17 pose、`player/referee/audience` 合同和历史训练路径。历史指标仅作未复验参考，恢复权重后必须重新跑验证。

YOLO26 只作为 A/B challenger。对照必须冻结：相同视频级 split、输入尺寸、训练预算、增强、seed、tracker、后处理输出和下游 WorldState schema。报告至少包含：

| 类别 | 指标 |
|---|---|
| 检测 | player/referee precision、recall、mAP50、近景/遮挡切片 |
| 姿态 | keypoint AP、脚点有效覆盖率、关键点遮挡切片 |
| 跟踪 | ID switch、断轨率、轨迹连续时长、切镜 reset 正确率 |
| 下游 | court projection 有效率、WindowRace 合法率、ClaimGate 误播率 |
| 工程 | G5/G6 墙钟、显存、冷启动、PT/ONNX 一致性 |

只有在裁判召回、ID 稳定、下游合同和比赛时间全部不恶化时，YOLO26 才能升级为候选生产模型；“NMS-free”或宣传 FPS 不能单独成为替换理由。

## 13. 分阶段实施路径

### P0：闭合事实链（先做）

- 统一 `WorldState` 唯一 writer 和 revision。
- 让 overlay、AgentCore、Commentary、反事实全部从已审核 RunBundle 读取。
- 修复时间键、单位、stale、possessor unknown、segment track namespace。
- 加入 geometry、scoreboard、claim 和 publish gates。
- 完成 CloudFront 页面、AgentCore 真实调用和一键回退成片。

### P1：最小空间产品

- 四点/多点 court geometry 与人工校准工具。
- YOLO11-pose 产生脚点、COCO-17、方向和短窗趋势。
- Voronoi 基线、方向性高斯场、第一/第二空间差分。
- 一个 WindowRace 卡片和一个被忽略贡献者卡片。
- 规则模板 + Sonnet + Polly 形成 20–40 秒解说。

### P2：增强与验证

- YOLO26 冻结 A/B，必要时导出 ONNX。
- Qwen3-VL 对关键帧做号码、球和战术候选复核。
- 官方 Gravity/xFG 与代理场并列校验。
- 有限 Shapley、更多动作候选和多回合知识库。
- 2.5D 火柴人和更精细的骨骼朝向，仅在视觉收益超过误导风险时启用。

## 14. 验收 Gate

| Gate | 必须证明的事实 | 失败行为 |
|---|---|---|
| G0 输入 | source/packet/config/model hash 齐全 | 阻止发布 |
| G1 几何 | 重投影误差、有效域、覆盖率达阈值 | 只允许像素层，米制字段置空 |
| G2 人员 | player/referee recall、脚点覆盖、跟踪稳定 | 不生成轨迹和空间排名 |
| G3 比赛状态 | 比分、节次、时钟跨帧一致且可回源 | 数字改为模板或 unknown |
| G4 空间 | 场、单位、速度和 freshness 合法 | 关闭 WindowRace/Gravity proxy |
| G5 Claim | 每个数字/结论有 evidence_refs | 撤回字幕、音频和图层 |
| G6 一致性 | 页面、成片、Agent 同一 revision/hash | 发布失败，回退上一已验证版 |
| G7 体验 | 页面可播放、叠加可读、降级角标清晰 | 交付基础成片和数据面板 |

示例阈值只作为待实测配置：几何重投影误差 ≤8 px 为正常、≤15 px 为边缘可用；脚点有效覆盖率 ≥0.90；状态 freshness 默认 ≤500 ms；所有阈值写入 config 并带版本，不能在代码和文案中散落硬编码。

## 15. 风险与诚实账

1. **单机位遮挡和镜头切换**：会造成 ID switch、脚点错误和空间场撕裂。用 segment reset、置信度、静默窗口和人工 seed 缓解。
2. **球和 3D**：球经常不可见，不能把空中球映射到地面；球 `z_state=unknown` 时禁画公制球轨迹。
3. **球队/姓名身份**：颜色和 OCR 会错；身份未知时仍可讲“左侧球员/弱侧球员”，不能猜姓名。
4. **Gravity 语义**：官方 Gravity、代理注意力场和团队自研引力不能同名混用；UI 和 JSON 分开字段。
5. **反事实因果**：删掉一个人不会告诉我们真实防守如何反应，只能做代理场敏感性分析；所有输出带 hypothesis 标签。
6. **大模型幻觉**：LLM 不接 raw video 和 raw JSON 自由发挥；只给它 claim、证据片段、语言约束和允许数字。
7. **权限与冷启动**：Bedrock 通过 WorkloadRole 的 SageMaker/AgentCore 通道调用；赛前验证，现场使用 warm pool 或预热端点；不临时申请 EC2 GPU。
8. **服务拆分过度**：比赛前不为了“服务化”重写全部代码；先形成半服务化 RunBundle，赛后再把阶段迁移到 EventBridge/SFN/Fargate。

## 16. 展示脚本

推荐用一个 20–40 秒回合完成闭环：

1. 先显示比分、节次和官方出手/事件点位。
2. 主画面停在持球者吸引防守的瞬间，显示球员脚点、弱侧拉开和 `attention_gravity_proxy`。
3. 画面转到空间差分：第一空间被占用，第二空间由挡拆或转移产生；用一条短箭头说明时间窗口。
4. 得分时显示最后执行者和官方 xFG；旁边弹出组织者/挡拆者的控制场变化。
5. 反事实卡片写“若该球员不占据此位置，模型估计传球窗口会缩小”，链接到两帧证据；明确标记 `counterfactual hypothesis`。
6. 解说结尾回到可验证事实，页面允许展开证据抽屉，AgentCore 可以回答“这句话来自哪一帧、哪个字段”。

这样既能展示“AI 理解比赛世界”的差异化，也不会把自研推导误报成 NBA 官方追踪或因果真值。

## 17. 参考文件

- [`docs/architecture/2026-10-07-A组AgentCore简洁Harness与RAG架构评审.md`](2026-10-07-A组AgentCore简洁Harness与RAG架构评审.md)
- [`docs/WORLD_STATE_SCHEMA.md`](../../WORLD_STATE_SCHEMA.md)
- [`docs/DATA_CONTRACT.md`](../../DATA_CONTRACT.md)
- [`docs/architecture/2026-10-06/P0审查与服务密集型升级方案.md`](2026-10-06/P0审查与服务密集型升级方案.md)
- [`docs/training/2026-10-07-球员裁判识别与YOLO11-YOLO26对照实验方案.md`](../../training/2026-10-07-球员裁判识别与YOLO11-YOLO26对照实验方案.md)
- [`docs/AWS_TEAM_RESOURCE_GUIDE.md`](../../AWS_TEAM_RESOURCE_GUIDE.md)
- [`docs/COMPETITION_BRIEF.md`](../../COMPETITION_BRIEF.md)
- [`docs/CHAMPION_ROADMAP.md`](../../CHAMPION_ROADMAP.md)
- 音频逐字稿：`D:/User/Documents/xwechat_files/wxid_qp43kx9td2fq22_582c/msg/file/2026-10/什么是空间控制模型？顶级球队都在用的无球价值衡量体系 - 1.什么是空间控制模型？顶级球队都在用的无球价值衡量体系(Av115429276189173,P1).txt`（概念参考，不是官方算法来源）
