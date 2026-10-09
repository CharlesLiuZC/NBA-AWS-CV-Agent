# Blender HQ 资产管线

这里保存赛前的 Blender 建模、骨骼、GLB 导出和 `freeze_scene.v1` 渲染流程；当前运行方式与验收边界见下方各节。脚本生成的程序化代理用于验证资产和渲染管线，不是高保真真人球员资产。

## 运行

在安装 Blender 4.x 的机器上执行：

```powershell
blender -b --python build_courtside_asset.py -- --output-dir exports/courtside_proxy --players-per-team 5
```

输出：

- `courtside_proxy.blend`：可继续编辑的源场景。
- `courtside_proxy.glb`：浏览器/Three.js 验收包。
- `asset_manifest.json`：坐标、骨架、证据和授权状态。

脚本生成标准 NBA 几何和 `nba_humanoid_v1` armature，并用无肖像关节代理绑定到骨骼。把真正的 HOU/DAL 角色替换进 `PLAYER_*` collection 时，必须保留骨骼名称和 manifest 字段；需要高保真 skinned mesh 时，在 Blender 中重新绑定权重并通过 GLB 检查。

## 生产资产规则

真实球员网格、脸部、球衣、队徽、澳门场馆纹理和扫描数据必须有独立授权。脚本的 `project_original_demo` 只覆盖它生成的程序化几何和代理，不覆盖外部模型。比赛日前执行 GLB 无外部 URI、骨骼命名、单位、LOD、材质和 SHA256 检查，再上传到版本化 S3 前缀供 CloudFront 使用。

`retarget_map.json` 固定 COCO17 到 `nba_humanoid_v1` 的映射。生产动作先在 Blender 内用控制骨骼/IK 调整，再 bake 到导出骨骼；浏览器不加载 Rigify 控制骨或 SMPL 面部骨骼。

建议将 Blender 4.x 固定在构建机，并在导出后运行 Khronos glTF Validator；浏览器端由 Three.js `GLTFLoader`、`AnimationMixer`、`SkeletonUtils.clone` 和可选的 Draco/meshopt/KTX2 扩展加载。CloudFront 只分发静态文件，不运行 Blender。

无 Blender 依赖的基础门：

```powershell
python validate_asset_pack.py exports/courtside_proxy/asset_manifest.json
# Existing hero fixture with its assets[] manifest:
python validate_asset_pack.py ..\hero_scene\asset_manifest.json --glb ..\..\artifacts\hero_scene\courtside-synthetic-scene.glb
```

它会检查 manifest 必填字段、GLB glTF 2.0 头、长度、JSON chunk 和外部 URI；完整的骨架权重和材质视觉检查仍要在 Blender/Three.js 中完成。

## freeze_scene.v1 定格渲染

`render_freeze.py` 只消费已经由上游从 WorldState 编译出的
`freeze_scene.v1` JSON 与本地资产包，不读取 tracks、CSV 或原始视频。先在普通
Python 环境执行无 Blender 依赖的合同门：

```powershell
python validate_freeze_scene.py ..\..\tests\fixtures\freeze_scene_smoke.json
```

然后用 Blender 4.2+ 渲染：

```powershell
blender -b --python render_freeze.py -- `
  --scene ..\..\tests\fixtures\freeze_scene_smoke.json `
  --out ..\..\artifacts\freeze_smoke `
  --assets exports\courtside_proxy `
  --engine EEVEE `
  --res 1920x1080
```

资产目录是 `build_courtside_asset.py` 的完整输出目录；渲染器从
`asset_manifest.json` 读取单个 `courtside_proxy.glb`，不会寻找不存在的独立
`court.glb`。输出为 30 fps H.264/AAC `freeze.mp4` 与
`freeze_manifest.json`。

### 坐标合同

- `freeze_scene` 的 `court_xy=[x,y]` 使用全场米制角点原点：`x` 沿 15.24 m
  球场宽，`y` 沿 28.6512 m 球场长，并直接映射到地面 `Z=0` 的 Blender
  世界坐标。相机 `pos/look_at` 使用同一个角点原点坐标系。
- 当前程序化 proxy 虽由 Blender 生成，几何实际按 Y-up 编写：宽沿 X、身高沿
  Y、球场长沿 Z。GLB 导入后渲染器给整个资产根绕 X 轴 `+90` 度，明确执行
  `(x,y,z) -> (x,-z,y)`，再将资产根平移 `(7.62,14.3256,0)`，把原本居中的
  GLB 对齐到 spec 的角点原点。因此 `retarget_map.json` 的局部
  `forward_axis=-Z` 映射到世界 `+Y`，`yaw_deg=0` 面向世界 `+Y`。
- 玩家 armature 在应用 spec 前会清除 builder 的演示位置，再写入转换后的
  位置，避免旧位置与 `court_xy` 或资产根发生双重平移。

球轨迹每项的 `t` 是渲染片段内的 presentation-relative 秒，范围为
`[0,camera.total_sec]`，不是 source `t0`。非定格球在每个真实输出帧用相邻三个
时间样本做二次 Lagrange 插值，再写入 LINEAR 位置关键帧；轨迹时间范围外夹持到
首尾位置，不把已有样本拉伸到整段视频。`camera.total_sec*30` 必须为整数，确保
manifest 时长、帧数与 30 fps 输出一致。

程序化 proxy 不含动作 clip。请求不存在的 `animation_clip`，或 v1 尚未实现的
`retarget_per_frame` 时，渲染器保持 `nba_humanoid_v1` rest pose，并在画面上
显示球员短标签与 `ILLUSTRATIVE / 示意`，具体 fallback 原因写入 stdout；
`illustrative_parts` 也会得到半透明发光标记和同样的可见标签。证据牌始终显示
O/D/S/F 类型与短 `evidence_ref`，并按 spec 顺序点亮。
