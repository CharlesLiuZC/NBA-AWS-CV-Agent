# NBA CHINA GAMES 五屏固定展示页

当前范围为固定 UI 框架。2D / 3D 默认使用静态占位，附件模型通过 `courtsideStage.models` 挂载；接入方式见 [INTEGRATION.md](./INTEGRATION.md)，协议样本见 `contracts/`。默认不加载 Three.js / GLB。

全部五个主模块及比分、投篮图、意图箭头、决策树子区域使用统一生命周期接口，清单见 [ALL-MODULES.md](./ALL-MODULES.md)。顶部旧赞助文字已从展示场景移除。

中央视频右上角的“放大观看”打开大尺寸播放器，支持播放、进度拖动和全屏。关闭按钮、Esc 或点击遮罩可返回五屏展示；使用同一视频元素，保留播放位置。程序入口为 `courtsideStage.openVideo()` / `closeVideo()`。

按用户提供的 1672 × 941 参考图复刻。原图作为固定场景素材，保留金色大厅、顶部招牌、金属框架、灯光、支架和地面反射；五块屏幕是独立 HTML / SVG / WebGL 内容，使用四点透视变换对齐原图。窗口变化时整幅场景等比缩放，不改变五屏构图。

## 启动

在 `control-panel` 目录运行 `node serve.cjs`，访问：

- 默认首页：`http://127.0.0.1:4176/`
- 独立入口：`http://127.0.0.1:4176/replica/index.html`
- 原图对照：`http://127.0.0.1:4176/replica/index.html?reference=1`

`replica/index.html` 为页面源文件。修改后运行 `node replica/sync-entry.cjs` 同步默认首页。也可运行 `node replica/serve.cjs` 使用 4188 端口，独立页面地址为 `/replica/index.html`。

## 五块屏幕

| 位置 | 模块 | 实现 |
| --- | --- | --- |
| 中央 | 赛事视频主视觉 | 原图球馆封面、本地示例视频、播放 / 暂停 / 进度 / 全屏 |
| 左上 | 2D 跑位图 | SVG 球场、球员位置和可独立开关的路线 |
| 右上 | 3D 英雄时刻 | 静态占位与模型挂载容器；预留资产、镜头、视频同步接口 |
| 左下 | 胜率心电图 | 双队 SVG 曲线与当前概率 |
| 右下 | 意图箭头 / 决策树图层对比 | 左右并列视图，跑位 / 意图 / 决策树独立开关 |

当前球员、胜率、比分、投篮分布和三维姿态均为固定展示数据；本地比赛视频是现有项目示例，与展示的比分及分析不构成真实同步。未连接实时赛事、识别或胜率服务。

## 预留接口

页面加载后使用 `window.courtsideStage`：

```js
// 1. 更换主视觉视频与封面
courtsideStage.setVideo({ src: '/match.mp4', poster: '/match-cover.jpg' });

// 2. 仅更新 UI 占位数据；附件生产数据使用 models.set2DState(tacticalBoardPacket)
// 此处 UI 坐标在 [0,1] 内，不是附件的英尺制坐标
courtsideStage.setCourt({ players: [
  { id: 'gsw-30', label: '30', team: 'home', x: .49, y: .58 },
  { id: 'lal-23', label: '23', team: 'away', x: .57, y: .55 },
] });

// 3. 将镜头选择传递给已挂载的 3D 模块
courtsideStage.setHeroCamera('rim'); // broadcast / rim / top

// 4. 替换主队胜率样本（0–100，至少两个值）
courtsideStage.setProbability({ samples: [50, 47, 55, 61, 68.4] });

// 5. 图层开关；事件用于通知外部分析模块
courtsideStage.setLayers({ routes: true, intent: true, decision: false });
window.addEventListener('courtside:layers', event => console.log(event.detail));

// 自定义内容挂载：video / court / hero / probability / comparison
// 回调可自行接入播放器、模型画布或前端组件，不改变外层位置与透视。
courtsideStage.mount('hero', element => {
  // 此处挂载真实 3D 英雄时刻模块
});
```

## 验证

`node replica/verify.cjs` 使用项目已有 Chrome 调试连接（默认 9229），检查素材、五屏构图、视频播放暂停、图层开关、接口、视口缩放和脚本异常。截图与检查结果保存在 `replica/artifacts/`。

用户原图保存在 `assets/reference.png`；`arena-poster.png` 与 `nba-mark.png` 均裁自同一张图。
