# 3DGS 场馆资产接入

这里保存静态场馆 splat 接入的 manifest 和坐标转换约定。它不训练模型，也不把高斯点伪装成球员骨骼事实。

## 生产顺序

1. 原始照片/视频登记到 `capture_manifest`，保留授权和 SHA256。
2. OOOSplat 做快速基线，或 SageMaker Training Job 用 COLMAP + gsplat/Nerfstudio 做可复现实验。
3. 用 `transform_scene.py` 读取 Marble SPZ semantics 或训练报告，应用尺度、地面偏移和 `court_m` 的 Sim(3) 变换。
4. 用 SuperSplat 清理漂浮点，并在 Blender/Three.js 中加载背景；地面、篮筐和碰撞层仍使用参数化 GLB。

## 坐标纪律

`metric_scale_factor` 和 `ground_plane_offset` 必须来自当前场景返回的 metadata，不能使用示例常数。完成原始坐标到米制后，再应用项目自己的旋转/平移矩阵；OpenCV 到 OpenGL 的轴转换和场地坐标转换是两个步骤。
