# 队友交接：NBA CHINA GAMES 固定 UI

版本：1.3.0，2026-10-10。

## 直接运行

安装 Node.js 18 或更高版本，解压后在项目根目录运行 `node serve.cjs`，访问 `http://127.0.0.1:4176/`。Windows 可双击 `start.cmd`。这是原生 HTML / CSS / JavaScript 页面，无需安装 npm 依赖。ES Modules、视频和模型资源需通过 HTTP 访问。

## 已完成

- 参考图固定舞台、灯光、金属框架与透视；窗口整体等比缩放。
- 五个主模块：中央视频、2D 跑位、3D 英雄时刻、胜率心电图、意图 / 决策树对比。
- 九个独立挂载区域与统一数据更新、缓存、状态、事件和卸载接口。
- 中央视频“放大观看”、播放 / 暂停、进度拖动、全屏与 Esc 返回。放大窗口复用主视频元素。
- 已移除旧的 Taobao 88VIP 赞助文字。

## 继续工作的入口

| 文件 | 职责 |
| --- | --- |
| `replica/index.html` | 页面源文件与模块容器 |
| `replica/screen.css` | 舞台、透视屏幕和放大播放器样式 |
| `replica/screen.js` | 固定占位内容、播放器与 `window.courtsideStage` |
| `replica/model-ports.js` | 九个区域统一生命周期与附件模型接入入口 |
| `replica/ALL-MODULES.md` | 全部模块接口清单 |
| `replica/INTEGRATION.md` | 2D / 3D 模型协议与同步桥接 |
| `replica/contracts/` | 附件的 2D schema / 示例、未绑定的 3D 时间轴模板 |
| `replica/assets/` | 舞台、封面和 NBA 图标素材 |
| `public/demo_dense_labels.mp4` | 当前演示视频 |

编辑 `replica/index.html` 后执行 `node replica/sync-entry.cjs` 同步首页。使用 `courtsideStage.setVideo({src, poster})` 更换成品视频；视频路径可以指向 `public/` 内素材。API 返回的来源字段（run/revision/state_ref 等）应保留。

## 后续接入

1. 替换真实成品展示视频与封面。
2. 挂载附件的 2D SVG 渲染器，直接消费 `tactical_board.v1` 英尺制半场数据；保留缺失值。
3. 挂载附件的 3D GLB 人物 / 动作播放器；注入既有 `bindVideoSync`，完成正式视频、相位和位置绑定后才同步。
4. 接入真实胜率、意图、决策树、比分与投篮数据。当前均为 UI 占位示例，不会自行生成比赛分析。

2D / 3D 模型原包使用用户提供的 `NBA_SVG_2D_Hero_20261010.zip`，此交付包提供 UI 和协议容器，未重复放入完整模型原包。

GitHub：`https://github.com/CharlesLiuZC/NBA-AWS-CV-Agent`。已核验 SSH 读取，核验时 main 为 `d79875036a5d7020ae80a5195bbe538bcada7b77`。队友使用自己的 GitHub 访问配置获取仓库。

## 验证

`node replica/verify-video.cjs` 检查放大窗口、播放位置、暂停、关闭返回和小屏适配；`node replica/capture-entry.cjs` 检查所有模块生命周期。验证脚本需要 Node.js 22 或更高版本及 Chrome 调试端口 9229，也可通过 `CHROME_DEBUG_URL` 配置。运行页面不需要调试端口。`replica/artifacts/` 中包含交付截图和本次检查结果。
