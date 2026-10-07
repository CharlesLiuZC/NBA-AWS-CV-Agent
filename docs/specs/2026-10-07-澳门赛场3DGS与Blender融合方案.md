# 澳门 NBA 赛场：3D Gaussian Splatting、Blender 与 CloudFront 融合方案

> 状态：PROPOSED；本轮完成了公开仓库和 Marble 文档核验。  
> 目标：用授权的现场图片/视频建立澳门赛场的高保真视觉背景，再把可驱动的篮球、球员、裁判、战术图层和解说接到同一套 WorldState/ScenePacket。  
> 关键判断：**3DGS 负责“看起来像真实场馆”，Blender 网格和骨骼负责“可控制的对象”，两者不要强行合并成一种资产。**

## 1. 结论：可行，但不是“把高斯点云全部转换成 Blender 模型”

这个方向可行，而且比单纯的程序化白色球场更有视觉冲击力。但是 3DGS、Blender 和比赛数据承担的是三种不同职责：

| 技术 | 最适合做什么 | 不适合做什么 |
|---|---|---|
| 3D Gaussian Splatting | 场馆外观、看台、灯光、地板反射、相机环绕、照片级背景 | 球员骨骼、准确碰撞、网格拓扑、战术对象编辑 |
| Blender 网格/骨骼 | 球员、裁判、篮球、篮筐、空间图层、IK、动画、遮挡和物理代理 | 比赛日从单机位视频自动恢复完整场馆 |
| Three.js/WebGPU/WebGL | CloudFront 页面、相机交互、动态对象、叠加战术图层 | 训练 3DGS 或离线建模 |
| WorldState/ScenePacket | 时间、坐标、证据、身份、官方指标和回放 | 生成未经观测的姿态或场馆事实 |

因此推荐的比赛日画面是：

```text
真实澳门场馆 3DGS/SPZ（静态背景）
        + 精确 NBA court_m 网格/碰撞层
        + Blender 导出的 HOU/DAL 球员与裁判 GLB（动态前景）
        + 篮球轨迹、Gravity、空间核、WindowRace SVG/Three.js 图层
        + 原视频小窗、证据帧和同步解说
```

3DGS 本身没有骨骼、动作片段和可编辑的球员拓扑；把数百万个高斯强行重建成干净四边面网格，通常会得到噪声、孔洞、错误拓扑和不可用 UV。场馆 splat 应保留为渲染层，只有地面、墙体、篮板附近和碰撞相关区域另做简化网格。

## 2. 公开技术和仓库核验

### 2.1 OOOSplat：适合作为本地重建入口，不是比赛日运行时

[ooolabdev/ooosplat](https://github.com/ooolabdev/ooosplat) 当前公开信息显示：Apache-2.0、Rust/Tauri + React 本地桌面应用，使用 FFmpeg/FFprobe、COLMAP 和 Brush，把图片序列或环绕视频自动完成抽帧、相机重建、训练、PLY 发布和预览。它支持本地处理、阶段断点和项目日志，适合团队把现场素材快速做成第一版 `final.ply`。

它的路线可以抽象为：

```text
图片/视频 → 帧筛选与 Mask → COLMAP/SfM 相机 → Brush/3DGS 训练 → PLY
```

它并不等于“输入任意球赛转播就获得真实场馆”：

- 适合静态空间和相对稳定的相机运动；
- 移动球员、观众、LED 画面和曝光变化会被烘进高斯，形成重影和涂抹；
- 输入视频主要是相机围绕场地的覆盖素材，不是镜头快速变化的篮球直播；
- 输出的 PLY 仍是高斯表示，没有 Blender 可用的骨架和拓扑。

结论：**用 OOOSplat 做赛前素材质检和快速基线；训练主链保留可复现的 COLMAP + gsplat/Nerfstudio，避免把桌面 GUI 当成生产服务。**

### 2.2 训练和研究实现

| 项目 | 许可证/定位 | 适合本项目的部分 | 主要风险 |
|---|---|---|---|
| [graphdeco-inria/gaussian-splatting](https://github.com/graphdeco-inria/gaussian-splatting) | 官方 3DGS 参考实现；仓库许可证字段为 `NOASSERTION`，需单独审查 | 论文基线、COLMAP 输入、原始质量参考 | CUDA/旧依赖、授权不能只按 GitHub 字段推断 |
| [nerfstudio-project/gsplat](https://github.com/nerfstudio-project/gsplat) | Apache-2.0，CUDA 高斯光栅化库 | SageMaker G5/G6 训练、批量渲染、可控实验、后续服务化 | 需要固定 PyTorch/CUDA/驱动和编译缓存 |
| [nerfstudio-project/nerfstudio](https://github.com/nerfstudio-project/nerfstudio) | Apache-2.0，协作式 NeRF/GS 工具链 | Splatfacto/SfM 数据管理、实验记录和可视化 | 依赖较多，比赛日前应冻结版本 |
| [hustvl/4DGaussians](https://github.com/hustvl/4DGaussians) | Apache-2.0，CVPR 2024 动态 4DGS | 研究动态场景和时序表示 | 旧 PyTorch/CUDA、动态人群和直播镜头不适合 P0 |
| [fudan-zvg/4d-gaussian-splatting](https://github.com/fudan-zvg/4d-gaussian-splatting) | MIT，ICLR 2024 动态 4DGS | 研究时间维度和自由视角动态场景 | 需要多视角/时序数据，不能替代球员检测与骨骼驱动 |
| [sparkjsdev/spark](https://github.com/sparkjsdev/spark) | MIT，Three.js 高斯渲染器 | 浏览器融合 splat、mesh、动态变换和 WebGL2 | 需固定版本、测试移动端和审查第三方格式支持 |
| [playcanvas/supersplat](https://github.com/playcanvas/supersplat) | MIT，浏览器编辑/优化/发布工具 | 删除漂浮点、裁切、预览、导出和素材 QA | 它是编辑器，不是自动采集或战术引擎 |
| [mkkellogg/GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D) | MIT，Three.js 早期实现 | 兼容 PLY/SPLAT/KSPLAT 的参考 | README 已提示维护不足、CPU sort 和移动端限制；优先评估 Spark |
| [antimatter15/splat](https://github.com/antimatter15/splat) | MIT，WebGL viewer | 最小 PLY/SPLAT 浏览器基线 | 功能和大场景扩展有限 |

推荐组合是 **gsplat/Nerfstudio 做可复现训练，SuperSplat 做人工清理，Spark 做 CloudFront 运行时渲染**。OOOSplat 用于快速首版和素材验证，原始 3DGS 仅作参考实验。

### 2.3 Marble 与“李飞飞的 Marble”

Marble 是 [World Labs 的在线 3D world 服务](https://marble.worldlabs.ai/)，不是一个可直接放进本仓库的开源 GitHub 训练仓库。公开文档显示它支持：

- 多图输入：方向控制最多 4 张，Auto Layout 最多 8 张；要求来自同一空间、有重叠、相同宽高比和清晰光照；
- 短视频输入：建议连续、稳定、覆盖 180°–360°，固定焦距和曝光，避免移动人物；
- 生成资产：SPZ/PLY splats、碰撞网格 GLB、高质量网格 GLB；
- 高质量网格约 600k 三角形纹理版本或约 1M 三角形顶点色版本；
- SPZ 需要使用返回的 `metric_scale_factor` 和 `ground_plane_offset` 才能转换到米制地面坐标；默认生成坐标采用 OpenCV 约定，导入 OpenGL/Three.js 时还需单独做轴变换。

官方文档明确提醒：图像看不到的背面、墙后和楼梯会被“合理补全”，不等于真实测量；人物在图像输入中也不是当前擅长对象。因此 Marble 可以做**场馆视觉草模/背景**，不能单独作为澳门球场的精确测量、球员 3D 或官方 Hawk-Eye 数据源。

Marble 的输出可以这样使用：

```text
Marble SPZ/PLY → Spark 浏览器背景
Marble HQ GLB → Blender/Three.js 的场馆外观层
NBA court_m 参数网格 → 精确球场、篮筐和碰撞层
```

如果使用 Marble API，必须把上传、生成、下载 URL、服务条款、内容授权和结果保留期写入 run manifest；不要把私有球迷素材直接上传到第三方服务而没有授权。

## 3. 澳门赛场采集方案

### 3.1 不要混用未经标定的照片

NBA 官方转播截图、球迷手机照片和手机视频都能提供外观信息，但它们不能直接拼成一个可量测的世界。三种素材应分层：

| 素材 | 用途 | 使用要求 |
|---|---|---|
| 官方/授权场馆多机位照片 | 外观、篮架、LED、座席、地板纹理 | 保留来源和授权，尽量知道焦距/位置 |
| 球迷手机环绕视频 | 补充看台、通道、场边材质 | 同一空间、连续走位、固定焦距，筛掉人群遮挡 |
| 官方转播画面 | 比赛镜头、球员和战术事实 | 只能作为比赛观测和视觉参考；不能当成静态场馆扫描 |

赛前应优先拿到一段**空场、静态、连续 180°–360°环绕视频**，再补拍若干固定位置的重叠照片。随机球迷照片可以补纹理，不能决定相机位姿和尺度。

### 3.2 推荐拍摄计划

1. 空场环绕：手机或相机固定焦距、锁定曝光和白平衡，慢速连续走一圈；每帧有 60% 以上视野重叠。
2. 低位环绕：场边、篮架、底线、看台和计分牌分别拍摄，避免快速摇摄。
3. 关键尺寸：用已知 NBA 场地 50×94 ft、篮圈 10 ft、罚球线和三分线作为尺度控制点；能测量则保存原始测距和误差。
4. 纹理补拍：地板、篮架、LED、座椅以近似正视、无运动模糊的照片补充；不把纹理补拍直接参与 SfM。
5. 元数据：每张照片保存 `capture_id/camera_id/source_time/focal_length/pose_hint/license`，视频保存原始文件和 SHA256。

场内观众、球员和屏幕内容应尽量用 Mask 排除；否则会在 splat 中出现多重人体、拖影和融化的 LED 字幕。

## 4. 从照片/视频到高保真场景

### 阶段 A：素材治理

```text
原始素材 → 去重/清晰度/曝光筛选 → 版权与来源登记 → capture_manifest
```

拒绝严重运动模糊、自动变焦、曝光跳变、重复帧和大面积遮挡。官方转播和球迷手机素材不能在没有坐标证据时直接进入同一 COLMAP reconstruction。

### 阶段 B：相机与尺度

```text
筛选帧 → COLMAP/hloc SfM → 相机内外参 → 稀疏点云 → 球场关键点/控制点对齐
```

使用 `tools/court_v2` 的球场关键点与已知 NBA 尺寸求 `splat_raw → court_m` 的 Sim(3) 变换。至少需要：尺度、旋转、平移和地面平面；多段相机素材先单独重建，再通过重叠区域和控制点合并。

输出：`camera_manifest.json`、`sparse/`、`transform_raw_to_court.json`、重投影误差报告。重投影误差不达阈值时，场景只能作为视觉背景，不能生成精确球员距离和 WindowRace 数值。

### 阶段 C：训练 3DGS

两条可复现路径：

```text
快速本地：OOOSplat → COLMAP → Brush → final.ply
生产训练：SageMaker Training Job → gsplat/Nerfstudio Splatfacto → PLY/SPZ/预览帧
```

官方 GPU 配额下，优先用 G5 做基线训练、G6 做同数据 A/B；把 COLMAP、训练日志、checkpoint、配置、代码 SHA 和素材 manifest 写入 S3。GPU 只训练静态场景，不能把比赛日的动态球员视频当作一整个 4D 场馆模型。

### 阶段 D：清理和分层

用 SuperSplat 或等价工具：

- 删除漂浮高斯、重复高斯、观众和球员拖影；
- 裁切场馆边界和摄像机外的虚构区域；
- 保留地板、看台、篮架和灯光背景；
- 为地板、墙体、篮板和场边碰撞建立低模 collider GLB；
- 对需要遮挡动态角色的区域建立 depth/collider layer。

不要让高斯背景承担物理碰撞、球员脚点定位或篮筐精确几何。精确的篮筐、三分线和球场边界仍使用参数化 Blender 网格。

### 阶段 E：Blender 与浏览器融合

Blender 侧：

1. 导入 Marble/重建得到的 HQ mesh 或参考照片；
2. 将标准 `court_m` 网格和篮筐几何对齐；
3. 制作球员/裁判 skinned GLB、动作 clip 和 LOD；
4. 预渲染一条高质量 Hero 视频；
5. 把动态角色和碰撞网格导出 GLB。

浏览器侧：

1. Spark 渲染 SPZ/PLY 场馆背景；
2. Three.js 渲染 Blender GLB 球员、篮球、篮筐和空间图层；
3. ScenePacket 更新角色 root transform、骨骼局部旋转、篮球和相机；
4. SVG/Canvas 绘制箭头、Gravity、WindowRace、证据标注；
5. 在需要电影级画面时切换预渲染 MP4/WebM；交互时回到实时 splat + mesh。

Spark 的公开说明支持与 Three.js mesh 融合、多 splat、动态变换、颜色编辑和骨骼动画；这比把 PLY 转成 Blender 网格更适合本项目。版本必须锁定并在桌面/移动设备上实际测试。

## 5. Marble/SPZ 的坐标转换

World Labs 文档给出的关键字段为：

```json
{
  "metric_scale_factor": 1.23,
  "ground_plane_offset": 0.42,
  "coordinate_frame": "marble_raw_opencv"
}
```

中心和高斯尺寸都要乘 `metric_scale_factor`；地面偏移只作用于中心，不作用于尺寸。然后再做 OpenCV → OpenGL/Three.js 的轴转换。示意公式：

```python
center_m = center_raw * metric_scale_factor
center_m.y -= ground_plane_offset

# 以项目 court_m 为准，实际 R/t 由控制点拟合得到
center_court = R @ center_m + t
```

不能把示例中的 `1.23` 和 `0.42` 当成固定值；每个 Marble world 都必须读取自己的 semantics metadata。转换完成后用球场边线、罚球线、篮圈和地面重投影做验证。

## 6. 3DGS、4DGS 和 Blender 动态角色的选择

### 推荐：静态 3DGS + Blender 动态角色

这是比赛日前最稳的组合。场馆是近似静态的，球员是动态的；将动态部分交给识别与骨骼驱动，解释性、编辑性和延迟都更好。

### 研究备选：4DGS

4DGaussians 能把时间纳入高斯表示，在动态场景上做新视角合成，但它需要时序/多视角训练数据，并且容易把人和背景纠缠在一起。它没有给球员提供可审计的身份、脚点、骨骼关节或官方指标。它可以做赛后“动态场馆效果”研究，不能替换 P0 的 WorldState/Blender 角色链。

### 不建议：用 4DGS 重建整场比赛

整场比赛中存在 10 名运动员、裁判、篮球、观众、LED 和相机切换。把这些一起训练会产生拖影、身份混合和不可控的时间状态，而且无法保证出手前没有读取未来帧。英雄时刻应该使用真实观测的 ScenePacket 加 Blender 角色重演，而不是让 4DGS 猜一套不可解释的动态世界。

## 7. “像 Marble 一样真实”怎样落地

视觉真实度来自四件事，而不是只来自高斯数量：

1. **覆盖**：场馆 180°–360°有效视角和足够的重叠；
2. **标定**：球场尺度、地面、相机和篮筐对齐；
3. **清理**：移除人群、球员、屏幕拖影和漂浮高斯；
4. **融合**：真实 splat 背景 + 精确 Blender 动态对象 + 可解释战术图层。

高斯点数量不是质量的唯一指标。2M splats 如果来自模糊或遮挡素材，效果会比 500k 个清晰、覆盖合理且经过清理的 splats 差。先建立空场背景，再将动态对象分层，是比“上传所有比赛图片让模型自动还原”更可靠的方案。

## 8. AWS 和 CloudFront 目标架构

```text
赛前采集素材/SHA/授权
          │
          ▼
S3 raw → SageMaker Training Job(G5/G6: COLMAP/gsplat) → S3 splat + mesh + report
          │
          ├── SuperSplat QA / collider GLB / Blender asset build
          └── asset_manifest + transform + license manifest
                                   │
                                   ▼
S3 release/<manifest_sha>/ → CloudFront → Spark + Three.js 页面
                                   ▲
比赛日 ScenePacket ← WorldState/ClaimGate ← CV/官方数据
```

发布规则：

- splat、mesh、GLB、纹理、预渲染视频全部使用不可变版本路径；
- `current.json` 只通过条件写切换，DynamoDB 只做镜像；
- manifest 必须包含 `asset_id/version/sha256/provenance/license/capture_method/coordinate_frame/metric_scale/ground_offset/venue_confidence`；
- Agent 只能选场景、相机、图层和解说焦点，不写高斯或骨骼坐标；
- Spark/3DGS 加载失败时回退 Blender Lite/2D/原视频叠加。

## 9. 比赛交付顺序

### P0：可在比赛日前完成

1. 用 OOOSplat 或 gsplat 对空场/授权场馆素材做一版背景 splat；
2. 以 NBA 标准几何校准 `court_m`，建立地面/篮筐/碰撞 GLB；
3. 用 Blender 角色 GLB 驱动 10 人和篮球；
4. 用 Spark + Three.js 做 CloudFront 静态演示页；
5. 保存高斯背景失败时的 Lite 场景和 2D 战术板。

### P1：有授权和数据后提升

- 多段相机合并、球馆看台/LED/篮架材质补拍；
- HQ 场馆 mesh 和 Blender Eevee 灯光烘焙；
- Hero 球员和近防守者高模、IK、动作重定向；
- 深度遮挡和 collider 校验。

### P2：赛后研究

- 4DGS/4K4D 动态场景实验；
- 多机位球员自由视角重建；
- 许可完备后的真实球员 likeness 和高质量场馆扫描；
- 4DGS 与骨骼/ScenePacket 的可解释混合。

## 10. 验收门

- 空场背景在三个相机预设和 360°环绕下无明显漂浮、重复墙面和大块空洞。
- `splat_raw → court_m` 变换在边线、罚球线、三分线、篮圈处通过重投影误差门。
- 任意动态球员都能切换到 Lite GLB，且切换不改变 ScenePacket 数值。
- 3DGS 不写入球员身份、脚点、Gravity、xFG 或 WindowRace 事实。
- 预渲染 Hero 视频和实时 Spark/Three.js 场景使用同一 `run_id`、相机轨道和 evidence refs。
- CloudFront 页面在 HQ 下载失败、移动端性能不足和 AgentCore 不可用时仍能完成 2D/解说降级。
- 所有素材、模型、纹理、队徽、球员肖像和 Marble/第三方服务结果都有授权和保留策略。

## 11. 可核验来源

- [OOOSplat](https://github.com/ooolabdev/ooosplat)
- [原始 3D Gaussian Splatting](https://github.com/graphdeco-inria/gaussian-splatting)
- [gsplat](https://github.com/nerfstudio-project/gsplat)
- [Nerfstudio](https://github.com/nerfstudio-project/nerfstudio)
- [4DGaussians](https://github.com/hustvl/4DGaussians)
- [Fudan 4D Gaussian Splatting](https://github.com/fudan-zvg/4d-gaussian-splatting)
- [Spark Three.js renderer](https://github.com/sparkjsdev/spark)
- [SuperSplat Editor](https://github.com/playcanvas/supersplat)
- [GaussianSplats3D](https://github.com/mkkellogg/GaussianSplats3D)
- [World Labs Marble](https://marble.worldlabs.ai/)
- [Marble 多图输入](https://docs.worldlabs.ai/marble/create/prompt-guides/multi-image-prompt)
- [Marble 视频采集](https://docs.worldlabs.ai/marble/create/prompt-guides/video-prompt)
- [Marble 导出规格](https://docs.worldlabs.ai/marble/export/specs)
- [Marble SPZ 坐标和尺度](https://docs.worldlabs.ai/api/rendering-spz)
- [Marble API 导出](https://docs.worldlabs.ai/api/reference/worlds/export)
- [World Labs 交互世界示例](https://docs.worldlabs.ai/api/interactive-world-examples)

最终建议：**不要把问题定义为“高斯泼溅如何变成 Blender 模型”，而要定义为“高斯场馆背景如何与 Blender 动态对象在同一米制坐标系和同一 ScenePacket 中融合”。**这条路线能获得更真实的澳门场馆观感，同时保留球员骨骼、战术图层和官方数据的可控性。
