# conv-20261010-1703 · 中国赛展厅交互复刻（附件2效果 × 附件1内容）

## 轮 1（用户）
> 以附件2的压缩包为基准，复刻附件2压缩包中的HTML交互式的视觉效果，但是呢，画面内容变成附件1的图片，然后也是有这种交互式的，按照附件1图片进行三重的分布。然后在交互的过程中不断的往前推进，到后面进入到某个空间之后，可以选择三张屏幕中的任何一张

- 附件1（图片）：NBA China Games 2026 奢华展厅，三重分布屏幕墙（左翼 EVENT OVERVIEW/SCHEDULE；中央灯箱+主屏 LIVE/GAME STATS/SHOT CHART；右翼 TEAMS/CITY TOUR），大理石地面反光、金柱、暖金+冷蓝对比。
- 附件2（zip）：仓库快照，目标 HTML = `aws/web/index.html`（WebGL2 滚动驱动沉浸式官网，相机推进/五幕/飘浮面板/点击模态/导航轨/自定义光标/加载器）。
- 计划交付：`tools/china_games_scene/index.html` — 单文件自包含（全部纹理程序化 canvas 生成，无外部媒体依赖），滚动推进穿厅 → 左翼→主屏→右翼 → 终点 Lounge 三屏任选点击。

## 轮 1（助手）
- 解压 zip 至 artifacts/hero_rebuild/src_zip，确认基准页 aws/web/index.html（64KB，WebGL2）。
- 两次图像分析拿到三重分布全部文字与配色。
- [进行中] 写 tools/china_games_scene/index.html。
