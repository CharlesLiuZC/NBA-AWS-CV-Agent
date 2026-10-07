# Blender HQ 资产管线

这里保存赛前的 Blender 建模、骨骼和 GLB 导出脚手架。当前环境没有安装 Blender，因此脚本只做 Python 语法检查，未声称已经生成 `.blend` 或高保真球员资产。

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
