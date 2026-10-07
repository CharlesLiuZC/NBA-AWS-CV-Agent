# NBA×AWS：Blender 高保真资产、骨骼驱动与 CloudFront 发布方案

> 状态：PROPOSED；与 [预制 3D 资产与英雄时刻技术实现路径](2026-10-07-预制3D资产与英雄时刻技术实现路径.md) 配套。  
> 决策：**保留当前 Three.js 原型作为 Lite 降级与验收基线，增加 Blender HQ 资产通道；不把 Blender 直接塞进 CloudFront 运行时。**

如果需要把澳门场馆从照片/视频重建为高斯背景，见配套的 [3DGS 与 Blender 融合方案](2026-10-07-澳门赛场3DGS与Blender融合方案.md)。该方案把 splat 场馆、Blender 动态对象和 Spark/Three.js 渲染拆成独立层。

## 1. 是否保留当前原型

保留，而且它必须保留。当前原型承担三个作用：

1. **P0 降级**：真实球员资产、场馆贴图或 GLB 下载失败时，页面仍可用标准球场、低面数代理和 2D 战术板。
2. **数据合同验收器**：它验证 `ScenePacket → renderer`，不依赖 Blender、CUDA、外部授权或比赛日 GPU。
3. **开发基准**：它是高保真 GLB 的接收端。未来只替换 `asset_manifest` 指向的 GLB、材质和动画，不改 WorldState、ClaimGate、VisualSpec 和解说合同。

因此不是二选一：**Blender 负责制作和烘焙，Three.js 负责 CloudFront 浏览器运行，现有原型负责可靠降级。**

## 2. 目标体验与现实边界

高保真可以显著提升球衣、体型、球场材质、灯光和英雄时刻的观感，但资产精度无法凭空产生真实观测。单个广播机位仍无法唯一恢复背面关节、身体前后深度和球的真实高度；资产只能把有证据的脚点、朝向和姿态呈现得更清楚。

“360°”指围绕已重建或示意场景旋转相机，不指恢复原摄像机背后的真实画面。出手前预测与出手后回放继续分开：后验结果不能倒灌到 `pre_release` 的排序和解说。

如果赛事方没有授权球员肖像、队徽、球衣纹理或澳门场馆扫描，不能制作声称“真实球员数字孪生”的模型。合规的高质量替代是：真实身高/臂展区间 + 球衣号码/颜色 + 无肖像头部 + 可解释骨骼姿态。只有得到书面授权，才升级到脸部、纹理、发型和场馆商业标识。

按 10/9 比赛日前的交付风险分层：

| 阶段 | 比赛日前可交付内容 | 明确不承诺 |
|---|---|---|
| P0 | NBA 标准场地、原创低模 rig、队色/号码、英雄相机、预渲染片、CloudFront GLB、Lite 降级 | 真实脸部、完整澳门场馆扫描 |
| P1 | 获授权的体型/球衣/材质、场馆照片复刻、关键球员 HQ、IK/动作重定向 | 全场馆摄影测量和十人电影级实时角色 |
| P2 | 赛后多机位同步、摄影测量/扫描、完整球员 likeness 和更精细动作 | 比赛日前强行接入未经验证的新资产 |

## 3. 三种资产档位

| 档位 | 用途 | 内容 | 比赛日角色 |
|---|---|---|---|
| HQ-licensed | 决赛演示/英雄镜头 | 经授权球员外观、球衣、澳门场馆材质、完整 skinned rig | 只加载关键球员和关键镜头 |
| HQ-stylized | 无肖像授权时的高质方案 | 体型/身高/臂展、号码、球队色、通用头部、完整骨骼 | 默认 10 人场景 |
| Lite-proxy | P0 降级和开发 | 当前原创关节代理、标准球场、程序材质 | 永不阻塞主链 |

两队资产不要按固定“首发十人”硬编码。赛前从经过确认的比赛 `roster_manifest` 建立双方完整可出场名单；比赛日只把当前五人映射到 10 个 `entity_ref`，替补进入预加载池。未确认的球员姓名、号码和出场状态保留 `pending`。

## 4. Blender 资产工程

### 4.1 工程目录

```text
assets/blender/
  source/
    court/macau_court.blend
    athletes/HOU/<player_asset_id>.blend
    athletes/DAL/<player_asset_id>.blend
    officials/referee_generic.blend
    ball/official_ball.blend
  export/
    glb/hq/<asset_version>/*.glb
    glb/lite/<asset_version>/*.glb
    preview/<asset_version>/*.png
  animation/
    clips/idle.glb
    clips/run.glb
    clips/screen.glb
    clips/contest.glb
    clips/shoot.glb
    clips/jump.glb
  manifest/
    roster_manifest.json
    venue_manifest.json
    asset_manifest.json
```

每个源文件写入 Blender 自定义属性：`asset_id`、`asset_version`、`source_url`、`license_id`、`license_status`、`creator`、`sha256`、`coordinate_frame`、`approved_at`。导出包不能包含外部纹理路径；所有贴图要打包或转为可验证的 S3 对象。

### 4.2 统一坐标和比例

- Blender 场景单位为米，`Y` 向上；球场横向为 `X`，球场长度为 `Z`。
- NBA 标准全场为 50×94 ft（15.24×28.6512 m），篮筐高度 10 ft（3.048 m）。
- 球场中心、篮筐中心、进攻方向、镜像和相机坐标写入 `venue_manifest`；渲染器不猜镜像。
- 摄像机标定的 `court_m` 与资产的原点必须通过一个可复现的 `asset_to_court` 变换连接。

澳门场馆高保真还原分两步：先建立 NBA 标准几何和篮筐/篮板；取得官方场地照片、尺寸、地板纹理、篮架型号、灯光和转播机位后，再制作场馆外观层。没有这些资料前，页面只能显示“标准 NBA 球场示意”，不能声称已经复刻澳门场馆。

### 4.3 骨架合同

统一骨骼名，检测器和 Blender 不直接互相依赖：

```text
root
 └─ pelvis
    ├─ spine → chest → neck → head
    ├─ clavicle.L → upper_arm.L → lower_arm.L → hand.L
    ├─ clavicle.R → upper_arm.R → lower_arm.R → hand.R
    ├─ upper_leg.L → lower_leg.L → foot.L → toe.L
    └─ upper_leg.R → lower_leg.R → foot.R → toe.R
```

每个球员导出前必须检查骨长、T-pose、脚底高度、前向轴和左右侧。姿态适配器把 COCO17/RTMPose/统一骨骼观测映射到这套骨架；缺失关节使用 `unknown` 和可信区间，不能静默复制上一帧。

### 4.4 绑定与动作

1. 先绑定通用骨架和低面数 skinned mesh，确认权重、脚锁和肩髋旋转。
2. 录制或制作 `idle/run/screen/contest/shoot/jump` 动作，烘焙为短 clip。
3. 比赛日只写入 `root` 的球场脚点、yaw 和可观测关节；动画层通过 IK 修正脚底、手到球和落地接触。
4. 关键球员允许使用较完整的姿态重定向；其余球员使用 LOD-1/LOD-2 骨骼动画，避免十名角色都运行昂贵的全身升维。
5. 动画 clip 的 `evidence_kind` 必须是 `observed`、`retargeted` 或 `illustrative` 之一。预制动作只能补视觉连续性，不能成为战术事实。

当前仓库新增的 Blender 脚本会生成可替换的原创关节代理、球场和 armature，作为资产制作起点；它不伪装成真实球员建模，也不替代获得授权的 HQ 网格。

脚手架入口：[build_courtside_asset.py](../../tools/blender_pipeline/build_courtside_asset.py)。它输出 `.blend`、GLB 和 manifest，但本机当前没有 Blender，因此尚未执行 Blender smoke render。代理对象采用骨骼父级来验证驱动契约；接入高保真网格后必须在 Blender 中重新做顶点权重、IK、动作烘焙和 GLB 验证，不能把代理脚本输出称为最终 skinned mesh。

## 5. 球员和场馆资产如何准备

### 5.1 球员

为火箭和独行侠各建立一个待确认的资产清单，而不是立即写死名字：

```json
{
  "asset_id": "HOU-roster-slot-01",
  "team": "HOU",
  "player_ref": null,
  "display_name": null,
  "jersey_number": null,
  "appearance_mode": "stylized_no_likeness",
  "height_m": null,
  "wingspan_m": null,
  "model_ref": "athlete_stylized_v1",
  "rig_ref": "nba_humanoid_v1",
  "license_status": "pending",
  "status": "pending_official_roster"
}
```

正式比赛名单到位后才填 `player_ref`、号码和身体数据。身体数据只能来自有来源的官方或授权数据。展示真实姓名与号码不等于获得肖像权；HQ-licensed 档位需要另外的授权字段。

### 5.2 澳门场馆

```json
{
  "venue_id": "macau_pending",
  "status": "pending_official_confirmation",
  "geometry_source": null,
  "texture_sources": [],
  "camera_calibration": [],
  "court_dimensions_m": [15.24, 28.6512],
  "branding_license": "pending"
}
```

拿到官方资料后按以下顺序建模：球场结构 → 篮板/篮架 → 场边广告与座席 → 计分牌/灯光 → 转播机位标定 → 材质和细节。将结构几何、可替换材质和品牌贴图分离，比赛日可用无品牌版本降级。

## 6. Blender 与 CloudFront 的分工

### 6.1 不把 Blender 当 CloudFront 运行时

CloudFront 是 CDN，不能执行 Blender。Blender 适合：

- 资产建模、绑定、材质、灯光和动作烘焙；
- 赛前用 Eevee/Cycles 生成高质量预览、Hero 回放视频和 GLB；
- 在本地或受控构建环境执行 headless export 和验证。

CloudFront + S3 适合：

- 分发 HTML、Three.js、GLB、KTX2 纹理、ScenePacket 和预渲染视频；
- 浏览器内用 Three.js/WebGL 进行相机旋转、姿态更新、箭头/空间层和时间轴；
- 通过版本化 manifest 和不可变对象保证回放可复现。

如果决赛需要纯 Blender 电影级镜头，赛前把 Eevee/Cycles 输出为 MP4/PNG 序列上传 S3；交互 360° 仍使用 GLB 浏览器渲染。不要在比赛日把 Blender headless 渲染放进关键延迟链。

### 6.2 CloudFront 发布布局

```text
s3://<bucket>/releases/<release_id>/
  index.html
  viewer.js / vendor/
  assets/court/*.glb
  assets/athletes/<asset_version>/*.glb
  assets/textures/*.ktx2
  runs/<run_id>/scene/*.json
  runs/<run_id>/hero/*.mp4
  manifest.json
```

S3 对象使用版本路径和 `Cache-Control: public,max-age=31536000,immutable`；`current.json` 使用短缓存并通过 If-Match 条件更新。CloudFront 配置 HTTPS、CORS、压缩和 Range 请求；GLB/视频必须支持 Range。页面只读取经过校验的 `manifest.json`，不从用户输入拼接任意对象 key。

### 6.3 前端加载顺序

1. 首屏先加载 Lite 标准球场和 2D 战术板。
2. 读取 `manifest.json`，检查版本、SHA256、授权状态和 `ScenePacket` 的 run_id。
3. 后台预加载场馆、当前十名角色和英雄镜头所需的 HQ LOD；下载失败不阻塞 2D。
4. GPU 能力允许时切换 HQ；移动设备或帧率下降时切到 LOD-1/LOD-2 或 Lite。
5. 当前 ScenePacket 只更新实体变换和动画参数，资产本身保持不可变。

## 7. 性能预算

| 项目 | 目标 |
|---|---:|
| 首屏 Lite 静态资源 | ≤ 8 MB |
| HQ 首次增量下载 | ≤ 25 MB |
| 单角色 HQ GLB | 1–3 MB（压缩后） |
| 主场景纹理 | 1K/2K，KTX2 优先 |
| 桌面交互帧率 | 45–60 FPS |
| 移动端降级 | 30 FPS，LOD-2 |
| 同时高精度全身角色 | 1–3 名；其余使用 LOD/骨骼代理 |
| ScenePacket 更新 | 10–30 Hz，渲染器插值 |

模型使用 Draco 或 meshopt 压缩，纹理使用 KTX2/Basis；删除不可见内饰和重复材质，动画裁剪到关键片段。目标不是让十个电影级角色同时满质量，而是在英雄时刻把关注对象做清楚，其余球员维持空间关系。

## 8. 与现有仓库的接口接入

当前 `tools/hero_scene` 作为 Lite renderer 保留。HQ 接入只增加资产加载和 manifest 选择：

```text
ScenePacket.actors[].model_ref
        │
        ▼
asset_manifest.models[model_ref]
        │
        ▼
Three.js GLTFLoader → AnimationMixer → IK/transform adapter
```

`scene.js` 的程序球场和关节代理仍是兜底实现；高保真 GLB 不能回写 `WorldState`。`official_metrics.xfg/gravity` 仍只接受官方事件 join；模型更漂亮不等于指标更真实。

建议新增的 renderer contract 字段：

```json
{
  "model_ref": "athlete_stylized_v1",
  "lod": "hq|lod1|lod2|lite",
  "animation_clip": "contest",
  "animation_status": "retargeted",
  "asset_evidence_ref": "asset-manifest-sha256",
  "pose_confidence": 0.82
}
```

ScenePacket 还应固定 `asset_manifest_ref`、`venue_profile_ref` 和每个 actor 的 `appearance_profile.asset_id/variant/likeness_status`。根节点位姿包含 `position_m/yaw/source_ref/confidence`；姿态包含 `pose_ref/skeleton_schema/pose_status`；渲染项包含 `lod/opacity/evidence_kind`。这样替换高模、Lite 或澳门场景只改不可变 manifest 引用，不改 Agent、WorldState 和前端逻辑。

## 9. 训练与比赛日部署

- SageMaker G5/G6 训练模型、姿态和检测器；不要用 GPU 训练额度承载 Blender 资产制作。
- Blender 构建可以在开发机、Studio 交互实例或受控 CI 容器运行；产物通过 SHA256 上传 S3。
- Fargate 只做 CPU 侧的 FFmpeg、GLB manifest 校验、QA 和发布编译；不承载 CV GPU 推理。
- AgentCore 只调用 `get_scene_packet`、`get_asset_manifest`、`get_evidence_frames`、`build_focus_view` 等只读工具。Agent 选择关注对象和镜头，不直接修改骨骼坐标。
- 比赛日优先保证 2D/视频 overlay、解说和证据抽屉；HQ 3D 是增强层，下载/渲染/姿态置信度下降就自动降级。

## 10. 验收门

### 资产门

- 每个 GLB 可独立加载，包含骨架、材质、动画和版本属性；无外部 URI。
- 资产 manifest 有来源、许可证、SHA256、坐标系、LOD 和审批状态。
- 角色 T-pose、骨骼命名、左右侧、脚底和尺度通过自动检查。
- 场馆没有正式测量资料时，页面明确显示 `venue_status=pending`。

### 运行门

- 以同一个 `run_id` 加载 Lite 与 HQ，切换不会改变 `ScenePacket` 数值。
- 切镜或标定失效时不沿用上一镜头坐标；unknown 可见且可撤回。
- HQ 下载失败时 2D 和 Lite 仍在首屏工作。
- 移动端和低 GPU 环境达到目标帧率，所有 Hero 视角可回放。

### 真实性门

- 真实观测、派生量、情景和官方指标在 UI 和 JSON 中分层。
- 代理动作不会被解说称为真实姿态；轨迹分支不会被称为命中概率。
- xFG/Gravity 无官方 join 时保持 null，绝不因模型换成 HQ 就填值。

## 11. 交付顺序

1. 保留并锁定现有 Lite 原型和 GLB，作为 P0 回归基线。
2. 用新增 Blender 脚本生成标准球场、armature、代理角色和导出检查包。
3. 接入已确认 roster manifest；先做 HQ-stylized，再决定是否有条件制作 licensed likeness。
4. 获取澳门场馆官方资料后制作 venue 外观层；资料未到位时不阻塞标准球场与 2D 链。
5. 为 Three.js 加 GLB/LOD/AnimationMixer/IK adapter，仍消费同一个 ScenePacket。
6. 用 CloudFront + S3 发布版本化页面、资产和运行包，完成完整和降级彩排。

这条路线能同时满足视觉冲击、可解释性和比赛可靠性：高保真资产负责“看起来像真实比赛”，证据管线负责“说出来的确实有依据”，Lite 降级负责“比赛日一定能展示”。
