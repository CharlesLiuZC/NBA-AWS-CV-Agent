# 2D / 3D 模块接入

当前只交付固定 UI 框架，2D / 3D 默认显示静态占位，不自动加载 Three.js、GLB 或执行识别。

接口以附件 `NBA_SVG_2D_Hero_20261010.zip` 为参考；`contracts/` 原样保留其 2D schema、示例与未绑定的 3D 时间轴模板。

## 2D

附件路径：`02_project_snapshot/tools/tactical_board/`。
协议 `tactical_board.v1`，半场 x=0..50、y=0..47 英尺，原点在底线左侧。保留 `run_id / revision / timestamp / court / players / officials / ball / arrows / spaces / gravity / insights`，缺失位置保持 null。支持的坐标字段由附件渲染器处理，不在 UI 中转换。

```js
const ports = window.courtsideStage.models;
// tacticalRenderer 是调用方提供的附件 SVG 渲染适配器。
const detach2D = ports.mount2D({
  mount(container) { tacticalRenderer.mount(container); },
  update(scene) { tacticalRenderer.update(scene); },
  setLayers(layers) { tacticalRenderer.setLayers(layers); },
  dispose() { tacticalRenderer.dispose(); }
});
ports.set2DState(tacticalBoardPacket); // tactical_board.v1 原包
// detach2D(); // 卸载后恢复静态占位
```

Python `render_svg` / `render_to_file` 可在上游执行，挂载适配器将产出的 SVG 放入容器。框架不包含 Python 渲染服务。

## 3D

附件入口：`03_durant_motion_player/tools/hero_scene/durant_action_player.html`。
资产清单：`03_durant_motion_player/artifacts/durant_web_v6/asset_manifest.json`。
时间轴：`durant_timeline.v1`；坐标 `Y-up metres, forward +Z`。

```js
const detach3D = ports.mount3D({
  mount(container) { heroRenderer.mount(container); },
  setAssets(config) { heroRenderer.setAssets(config); },
  setCamera(name) { heroRenderer.setCamera(name); }, // broadcast / rim / top
  setLayers(layers) { heroRenderer.setLayers(layers); },
  dispose() { heroRenderer.dispose(); }
});
ports.set3DAssets({ assetManifest, assetBaseUrl, timeline });
```

`tacticalRenderer` / `heroRenderer` 是接入方适配器名称，不是声称附件已导出的对象。`mount` 为同步挂载，模型异步加载可由适配器内部管理。各容器使用本地尺寸，外层负责透视与整体缩放。

视频同步直接注入附件既有桥接函数，不在 UI 重写同步算法：

```js
import { bindVideoSync } from '/your-model-package/tools/durant_player/video_sync_bridge.mjs';
// 等主视频 loadedmetadata 后调用；timeline 必须已经完成正式视频绑定。
const bridge = await ports.bindVideoSync({
  bindVideoSync, timeline, assetManifest,
  loadedVideo: { sha256, duration_s },
  prepareClip: clip => heroRenderer.prepareClip(clip), // 就绪后返回 true
  onSample: (sample, frame) => heroRenderer.applySample(sample, frame), // 同步回调
  onClear: () => heroRenderer.hideActor(),
  onError: error => console.error(error)
});
bridge.start();
// ports.stopSync(); 或 ports.dispose();
```

主视频自动使用页面的 `#matchVideo`。时间来自附件桥接的 `requestVideoFrameCallback.metadata.mediaTime`；该函数负责视频哈希、时间轴、动作相位和空间校验。模板保持 `awaiting_video`，预留接口不表示已经完成赛事同步。
