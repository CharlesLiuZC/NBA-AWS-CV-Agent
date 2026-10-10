# 全部模块接口

固定 UI 的九个可独立挂载区域共用 `window.courtsideStage.modules`，与既有 `.models` 是同一个注册器，挂载、更新、卸载均不改变展架位置与透视。

| 模块 ID | 区域 | 数据入口 |
| --- | --- | --- |
| video | 赛事视频主视觉 | `stage.setVideo({src, poster})` |
| court | 2D 跑位 | `stage.models.set2DState(tacticalBoardPacket)`，附件 `tactical_board.v1` 原包 |
| hero | 3D 英雄时刻 | `stage.models.set3DAssets({assetManifest, assetBaseUrl, timeline})`，附件 GLB / `durant_timeline.v1` |
| probability | 胜率心电图 | `stage.setProbability({samples, ...metadata})` |
| comparison | 意图 / 决策树整体对比 | `stage.setComparison(packet)` |
| intent | 意图箭头独立区域 | `stage.setIntent(packet)` |
| decision | 决策树独立区域 | `stage.setDecisionTree(packet)` |
| stats | 比分 / 技术统计 | `stage.setMatchStats(packet)` |
| shots | 投篮分布图 | `stage.setShotChart(packet)` |

视频放大：`stage.openVideo()`、`stage.closeVideo()`。页面右上角“放大观看”按钮和双击视频空白处也可打开；Esc / 关闭按钮 / 遮罩关闭。放大窗口复用同一个视频和模块容器。`modules.on('video-view', ({expanded}) => {})` 可通知外接播放器按容器尺寸重新布局。

数据可保留 `run_id / revision / state_ref / timestamp / source / evidence_kind` 等来源字段，注册器原样转发，不计算分析结果。除附件已有的 2D / 3D 合同外，其余数据形状由接入模块约定。

```js
const stage = window.courtsideStage;
const modules = stage.modules;

// 所有区域使用同一生命周期；adapter 由接入方提供。
const detach = modules.mount('comparison', {
  mount(container, {video, name}) { /* 挂载组件；video 为主视频元素 */ },
  update(packet) { /* 处理数据原包 */ },
  setLayers(layers) { /* routes / intent / decision */ },
  setStatus({status, message}) { /* idle / loading / ready / empty / error */ },
  dispose() { /* 释放本组件的监听、画布与资源 */ }
});
modules.update('comparison', packet);
modules.setStatus('comparison', 'ready');
const cached = modules.getState('comparison');
detach(); // 恢复静态占位；缓存数据在再次挂载时交付

// 事件订阅返回取消函数。
const unsubscribe = modules.on('data', ({module, packet}) => {});
modules.on('layers', layers => {});
modules.on('camera', ({camera}) => {});
modules.on('focus', ({module}) => {});
modules.on('status', ({module, status, message}) => {});
// modules.unmount('comparison'); modules.dispose(); unsubscribe();
```

3D 视频同步、2D 英尺坐标和真实模型接入参考 [INTEGRATION.md](./INTEGRATION.md)。默认页面只显示 UI 占位，尚未挂载真实分析服务。

GitHub 仓库：`git@github.com:CharlesLiuZC/NBA-AWS-CV-Agent.git`。已使用现有 `AWS_NBA_DSS` SSH 配置验证私有仓库读取，核验时远端 main 为 `d79875036a5d7020ae80a5195bbe538bcada7b77`。该连接核验不表示 UI 已接入实时赛事后端。
