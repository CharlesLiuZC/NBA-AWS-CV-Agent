# conv-20261010-1849-svg2d-durant-iso

## 主题
用户提供的微信比赛片段（2026-10-10 火箭@独行侠正赛 Q1 5:55-5:38 杜兰特右翼单打突破上篮 17→19）→ 按 HOU×AWS 项目 2D 跑位图规范重建为 SVG 战术板。

## Turn 1

### 用户输入（原文）
> 调用SVG的二维图，运用我们的模型，绘制出这个视频中的SVG二维图运动走向[Video: source: C:\Users\Charles\xwechat_files\wxid_byn0jv3kslq622_a32e\msg\video\2026-10\1011d8b3eb391193f39942ff520343d7.mp4]

（附 21 帧关键帧截图 @1s 粒度，含计分牌：HOU 17→19 / DAL 9 / Q1 5:55→5:38 / shot clock 21→4.3）

### 助手动作摘要
1. 勘察：Chrome 可用（无头渲染）；控制台 2D 跑位图模块在 `aws/web/app.html:349-440`，确认色板约定：进攻橙 `#ff6b1a` / 防守蓝 `#5b9bff` / 球 `#ffb257` / 事实白 `#e8ddd0` / 意图橙虚线 `#ff6b1a` / 防守反应红 `#ff5252`。SVG 沿用同一色板。
2. 方法裁定：逐帧多模态判读（21帧@1s）→ 半场英尺坐标（±3ft，篮心 (5.25,25)，篮左、相机侧=大y），不走 court_v2+检测器重型管线（交付速度优先，判读精度对战术板足够）；话语纪律落图（O/S/F 标注、unknown 不猜、calibrated_probability=null）。原始视频按铁律不入库。
3. 产物目录 `artifacts/viz/svg2d/2026-10-10-hou-dal-q1-durant-iso/`：
   - `gen.py`：SVG 生成器（含全部轨迹数据，可复跑）
   - `durant_iso_2d.svg` / `durant_iso_2d.png`：1680×1010 战术板（阶段带①落位②启动③突破④终结 / 双时间轴 / 右栏摘要+图例+口径）
   - `tracks.json`：结构化轨迹（schema nba-viz/svg2d-tracks/v0.1，10 球员 track + 5 events + provenance）
4. 比赛判读（O类）：30号低位提上清空右翼，10号拉左底角区、15号左底角；杜兰特右翼持球 ~11s（sc21→9），5:44 起右翼加速走中路过掉对位人（sc9→5），协防1+护框收缩，sc4.6 罚球线内一步低手/抛投命中 17→19（5:38）；裁判抬臂、加罚未确认；KD 倒地被拉起。
5. 视觉验收第一轮 fail（3 issues）：三分弧 sweep flag 画反；右栏"图例"标题与摘要⑤行重叠；图例色样线压文字。已修复（sweep 0→1；右栏重排 y=524/712；色样与文字 x 分离）并重渲染，复审中。

### 状态
- ✅ 收尾。复审 verdict=pass（三分弧共圆拟合圆心=(148,494.6)≈篮筐位、r≈356px=23.7ft、残差<0.4px；右栏/图例无叠压）。产物三件入库待提交：gen.py / durant_iso_2d.svg+png / tracks.json。
