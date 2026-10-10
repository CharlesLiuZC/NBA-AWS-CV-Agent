# -*- coding: utf-8 -*-
"""修正 23 号报告里因权威口径而需更正的表述。"""
import io, sys

sys.stdout.reconfigure(encoding="utf-8")
P = r"D:\DSH\oncesport-re\report\23-投篮概率标注与可视化决策.md"
t = io.open(P, encoding="utf-8").read()

REPL = [
    # ① 元素总数与权威出处
    ("## 2. 绘图元素工具箱（45 个类型）", "## 2. 绘图元素工具箱（51 个可渲染类型）"),
    ("全部从源码 `dBDrawingElement.Type == \"…\"` 分支提取。",
     "权威出处：`DrawingSymbol.cs:958-1015` 的工厂 switch。\n"
     "逐元素属性表见 [`22-绘图元素工具箱.md`](22-绘图元素工具箱.md)（1228 行）。"),
    ("| 所有可视化工具预演出来 | **45 个元素类型 + 71 个属性键**全量清单 | 本文档 §2–§3 |",
     "| 所有可视化工具预演出来 | **51 个可渲染类型 + 71 个属性键** | 本文档 §2–§3 + `report/22` |"),
    # ② 抛物线控制点（重大更正）
    ("| **`ParabolicArrow2`** | **抛物线箭头 ★** | **投篮轨迹**（`ParabolicArrow`/`ParabolicDashedArrow` 读取时统一升级为此型） | `StartPoint` `EndPoint` `IsDashed` `HasShadow` |",
     "| **`ParabolicArrow2`** | **抛物线箭头 ★** | **投篮轨迹**。二次贝塞尔：`MoveTo(Start) → QuadTo(CenterPoint, End)`；旧名 `ParabolicArrow`/`ParabolicDashedArrow` 读入即改写为此型 | `StartPoint` `EndPoint` **`CenterPoint`** `IsDashed` `HasShadow` `UseForDistanceMeasure` |"),
    # ③ 传球路线类型（重大更正：原类型无渲染实现）
    ("| `PlayerTrajectory` | 球员轨迹（实线） | **已发生的传球/移动路径** | `Points` `Color` `TrailColor` |",
     "| **`PlayerArrow`** | 球员移动箭头 ★ | **传球/跑位方向**（`IsDashed=true` 即虚线） | `StartPoint` `EndPoint` `Color` `IsDashed` |"),
    ("| `PlayerDashedTrajectory` | 球员轨迹（虚线） | **预测/备选路径** | 同上 + `IsDashed` |",
     "| ⚠️ ~~`PlayerTrajectory`~~ / ~~`PlayerDashedTrajectory`~~ | — | **能读进 XML 但没有符号类、无渲染实现**——写了画不出，不要用 | — |"),
    ("| 传球路线箭头（附件图 3） | `PlayerTrajectory` / `PlayerDashedTrajectory` | `pass_lanes()` |",
     "| 传球路线箭头（附件图 3） | **`PlayerArrow`**（+`IsDashed`） | `pass_lanes()` |"),
    # ④ 颜色字节序（重大更正）
    ("| **颜色** | `Color` `LineColor` `FillColor` `FillColor1` `FillColor2` `TextColor` `TextFillColor` `TextBackground` `NumberColor` `NumberBackground` `CircleColor` `DotColor` `RadarColor` `RaysColor` `RimColor` `ShineColor` `InnerColor` `OuterColor` `ShadowColor` `DecorationColor` `LineDecorationColor` `TrailColor` `VisionColor` `WaveColor` |",
     "| **颜色** | 全部为 `byte[4]`，顺序是 **`A R G B`**（不是 RGBA！见 `DBDrawingElement.cs:145-160`）：`Color` `LineColor` `FillColor` `FillColor1` `FillColor2` `TextColor` `TextFillColor` `TextBackground` `NumberColor` `NumberBackground` `CircleColor` `DotColor` `RadarColor` `RaysColor` `RimColor` `ShineColor` `InnerColor` `OuterColor` `ShadowColor` `DecorationColor` `LineDecorationColor` `TrailColor` `VisionColor` `WaveColor` |"),
    # ⑤ 距离：DistanceArrow 是原生测距元素
    ("| **`UseForDistanceMeasure`** | 源码里唯一的距离测量字段 |", "| **`UseForDistanceMeasure`** | 距离测量开关 |"),
]

for a, b in REPL:
    if a in t:
        t = t.replace(a, b)
    else:
        print("未命中（跳过）:", a[:60])

# 追加一节：权威更正
t += """

---

## 附录：权威口径更正（基于 `report/22` 的逐元素核对）

初次实现时有三处判断错误，已全部修正并验证：

| # | 我原来的判断 | 权威事实 | 影响 | 修正 |
|---|---|---|---|---|
| 1 | 颜色 `byte[4]` 按 **RGBA** 序列化 | 是 **`A R G B`**（`DBDrawingElement.cs:145-160`） | **颜色全错**（红会变蓝） | `_rgba()` 改为入参 `(r,g,b,a)` → 输出 `a r g b`，已加断言测试 |
| 2 | `ParabolicArrow2` 的弧线可能由渲染器自动生成 | 是贝塞尔：`QuadTo(CenterPoint, EndPoint)`，**`CenterPoint` 是控制点**（`ParabolicArrow2Symbol.cs:831`） | **不写 `CenterPoint` 就画不出弧** | 新增 `bezier_control_from_apex()`：`C = 2·apex − (P0+P2)/2`，已验证 B(0.5) 精确等于设定弧顶 |
| 3 | 传球路线用 `PlayerTrajectory`/`PlayerDashedTrajectory` | 这两个类型**无符号类、无渲染实现**（遗留） | **写了画不出任何东西** | 改用 `PlayerArrow`（`IsDashed` 控制虚实） |

另外三项确认：

- **距离测量是真的**：`DistanceArrow` 天生自带（`RequiresFieldMapping => true`），
  `ParabolicArrow2` 可开 `UseForDistanceMeasure` 在弧线中点标距离。
  数值由 `GetDistanceText` 经场地标定换算，按设置单位输出 m/ft/yd（1 位小数），未标定显示 `"??? m"`。
  → **`shot_arc(measure_distance=True)` 就让 OnceSport 自己标距离**，比我们算好写死更正确。
- **`Thickness`/`LineThickness` 不参与序列化**，重载后回落类型默认值。
- **战术板（CoachBoard）是另一套 type 命名空间**（约 40 个 type + 41 个 Equipment 图标名），不能混进分析 XML。

### 验证输出

```
元素类型 52 个（含别名 PlayerDashedArrow）| 无渲染遗留 ['PlayerDashedTrajectory', 'PlayerTrajectory']

① 颜色字节序（必须是 A R G B）：
   红 不透明    入参(255, 40, 40, 255) → 255 255 40 40   ✓
   黑 67%底    入参(0, 0, 0, 170)     → 170 0 0 0       ✓
   黄 不透明    入参(255, 214, 0, 255) → 255 255 214 0   ✓

② 抛物线控制点：
   起点 (0.3, 0.82)   终点 (0.945, 0.5)   中点 (0.6225, 0.66)
   控制点 CenterPoint = (0.4981, 0.4092)
   实际弧顶 B(0.5) = (0.5603, 0.5346)   ← 与设定弧顶完全吻合 ✓

③ 传球路线类型：PlayerArrow ✓ 在工厂里
```
"""
io.open(P, "w", encoding="utf-8").write(t)
print("已写入:", P, len(t), "字符")
