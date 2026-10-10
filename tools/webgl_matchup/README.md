# webgl_matchup · 欧文防守杜兰特 出手定格 WebGL 页

> conv-20261010-blender-3d场景建模 交付。最终形态=网页内嵌 WebGL（用户裁定），本地离线运行。

## 运行

资产大文件不入库（git 纪律），页面在素材包内运行：

```
cd C:\Users\Charles\Desktop\NBA-WebGL-Complete-20261010
python -m http.server 8890 --bind 127.0.0.1
# 打开 http://127.0.0.1:8890/tools/hero_scene/irving_vs_durant.html
```

本目录的 html/js 是其镜像（相对路径 `../../artifacts/...` 依赖包结构）；final_web_*.png 为验收图。

## 仓内资产存档（assets/）

`assets/irving_v1/`（rest+7 动作 GLB+manifest，33MB）与 `assets/hoop_v1/hoop_web.glb`（50MB，环口 3.048m 锚定/校平/朝向烘焙版）为本会话转换产出的仓内版本存档——页面运行时读素材包路径，仓内副本供版本追踪与复用（复制到包内 `artifacts/` 同名路径即可替换）。桌面另有自包含交付包 `NBA_WebGL_IrvingVsDurant_20261010.zip`（103.7MB，含球场/篮球/启动脚本，双击即跑）。

## 内容

- **场景**：用户球场(court_web.glb) + 用户篮筐(hoop_web.glb, 环高3.048m锚定) + 用户篮球(ball_web.glb)
- **杜兰特**=durant_web_v6 clip_03(basketball_shot)，出手瞬间定格（运行时扫帧：手部峰值前2帧=离手）
- **欧文**=irving_v1 clip_05(cheer 举手段@1.0s)=举臂垂直干扰（7段动作画像数据驱动选段；无真防守动作是已知缺口）
- **标注（D派生示意, 非比赛观测）**：出手点1.96m/出手角度51.4°/起跳0.26m/距离7.21m/防守间距1.55m/离手速度1.5m/s(实测)/示意弧顶4.33m（弧线=实测角度+解算命中篮筐初速；演示动作离手速度未按真实动力学校准）
- **机位**：英雄/正侧·看角度/俯瞰/篮下 + OrbitControls 自由旋转

## 替换槽（页面 CONFIG 常量）

- `irvingClipUrl`：欧文动作段（7 段已转换: 01 afraid/02 basketball_shot/03 dribble/04 run/05 cheer/06 wave_goodbye_02/07 cast_a_spell）
- `hoopUrl/hoopYawDeg`：篮筐资产与朝向
- `rimCenter/durantAnchor/irvingAnchor`：落位

## 已知问题

- 篮筐资产为玩具比例（环径0.36>板宽0.30 raw），按环高锚定后整体偏大（环径1.9m/通高5.16m）；建议换 NBA 比例篮架
- 欧文 7 段动作无真正"防投手"姿态（afraid=护胸/cheer=举手 最近似）；建议补 Mixamo blocking/defense idle
- Blender 侧资产转换管线与坑见 `conversations/conv-20261010-blender-3d场景建模/`（retarget FBX 无网格→rigging 载体法 / glTF 导出动作库污染 / MCP timer 上下文 FBX mode_set 崩）
