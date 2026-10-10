# -*- coding: utf-8 -*-
"""
OnceSport 绘图元素生成器
═══════════════════════════════════════════════════════════════════════════
把分析结论变成 OnceSport 能渲染的 `<drawingelement>`。

## 序列化格式（来自 AnalysisRW.SaveDBDrawingElementToXmlWriter，源码 :164）

    <drawingelement
        id="<guid>"
        type="ParabolicArrow2"
        drawingTimeStart="00:00:05"      drawingTimeStart_seconds="5"
        drawingTimeEnd="00:00:08"        drawingTimeEnd_seconds="8"
        isChromaKeyOn="False"
        StartPoint="0.12 0.50"           ← 属性直接写成 XML attribute
        EndPoint="0.94 0.50"
        Color="255 40 40 255"            ← byte[4] → 空格分隔
        ... />

坐标一律**归一化 [0,1]²**（x 沿场地长边、y 沿短边）。

## 属性全集（源码 `.Properties.Add("…")` 去重得到，共 71 个键）

几何：StartPoint · EndPoint · CenterPoint · LeftPoint · RightPoint · Position · Size · Radius
颜色：Color · LineColor · FillColor · FillColor1 · FillColor2 · TextColor · TextFillColor ·
      TextBackground · NumberColor · NumberBackground · CircleColor · DotColor · RadarColor ·
      RaysColor · RimColor · ShineColor · InnerColor · OuterColor · ShadowColor ·
      DecorationColor · LineDecorationColor · TrailColor · VisionColor · WaveColor
样式：IsDashed · HasShadow · Opacity · IsBold · IsItalic · FontFamilyName · FontSize ·
      TextAlignment · LineSpacing · AspectRatioLocked · IsRectangleShape · IsFullHeight
文本：Text · MainText · NumberAsText · IncludeActionName · IncludeCategoryName ·
      IncludeLabels · IncludeNote · ActionName · CategoryName · Labels · Note
专用：UseForDistanceMeasure · GhostPlayerSize · ZoomSize · TrackingBoundingBoxPosition ·
      TrackingBoundingBoxSize · Draw3DText · Transform3DText · IsNewSpotlight · IsTimer ·
      HasTrailColor · Origin

> `UseForDistanceMeasure` —— **距离测量开关**（源码里唯一的长度标注字段）
"""

import uuid

# ═══ 元素类型（权威出处：DrawingSymbol.cs:958-1015 工厂 switch）═══
# 共 51 个**可渲染**类型。另有两个「只在 XML 读取分支里出现、没有符号类」的遗留类型，
# 写了也画不出来 —— 见 NO_RENDER。
TYPES = {
    # 箭头与轨迹
    "PlayerArrow": "球员移动箭头（实线）★跑位/传球方向",
    "PlayerDashedArrow": "球员移动箭头（虚线·旧别名→PlayerArrow+IsDashed）",
    "FieldLine": "直线（连线）",
    "FieldDashedLine": "虚线（弱化连线）",
    "FieldCurvedLine": "波浪线（非贝塞尔，曲率不可调）",
    "CurvedLineArrow": "波浪箭头",
    "PickAndRoll": "挡拆箭头（直线+末端横杠）",
    "DashedPickAndRoll": "挡拆箭头（虚线）",
    "DistanceArrow": "距离箭头 ★自带真实测距",
    "ParabolicArrow2": "抛物线箭头 ★投篮轨迹（二次贝塞尔）",
    "ParabolicPickAndRoll": "抛物线挡拆箭头",
    # 球员标记
    "PlayerCircle": "球员高亮圈",
    "PlayerCircle2": "球员光环（更强视觉）",
    "PlayerCross": "球员十字标记",
    "RadarAndDashedCircle": "雷达虚线环（影响范围）",
    "CircleWithRadar": "圆 + 雷达弧",
    "DashedCircleAndRadar": "虚线圆 + 雷达弧",
    "Spotlight3D": "3D 聚光柱",
    "Spotlight": "2D 聚光灯（不依赖标定）",
    "TargetObject": "目标锁定标记",
    "Magnifier": "放大镜（含倍率文字）",
    # 文本
    "SimpleText2D": "文本块 ★",
    "SimpleText2DWithTriangle": "带三角指示的文本",
    "SimpleText2DWithNumber": "文本 + 数字徽标 ★适合 xFG%",
    "SimpleText2DAndNumber": "文本 + 数字（箭头版）",
    "SimpleText2DStaticTracking": "跟踪浮层文本",
    "ExportOverlay": "导出信息条（读入即丢弃，仅导出用）",
    # 其他
    "Image": "贴图",
    "TerrainLine": "场地线（需场地映射）",
    "Freehand2D": "手绘折线",
    "PlayerGhost": "球员残影 ★预测移动",
    "PlayerVision": "球员视野 ★视线扇形+波前",
    "PlayerFormation": "阵型（圆点+连线）",
    "PlayerFormationWithPlayerCircle2": "阵型（光环点）",
    "PlayerFormationWithRadarAndDashedCircle": "阵型 + 雷达虚线环",
    "PlayerFormationWithFilledCircleAndRadar": "阵型 + 实心圆雷达",
    "PlayerFormationWithDashedCircleAndRadar": "阵型 + 虚线圆雷达",
    "PlayerFormationWithSpotlight": "阵型 + 聚光",
    "PlayerArea": "阵型区域（连线围成填充区）",
    "PlayerAreaWithDashedCircleAndRadar": "阵型区域 + 虚线圆雷达",
    "PlayerAreaWithFilledCircleAndRadar": "阵型区域 + 实心圆雷达",
    "PlayerAreaWithRadarAndDashedCircle": "阵型区域 + 雷达虚线环",
    "PlayerAreaWithTexture": "阵型区域（斜纹理）",
    "PlayerAreaWithTextureDashedCircleAndRadar": "纹理区域 + 虚线雷达",
    "PlayerAreaWithTextureFilledCircleAndRadar": "纹理区域 + 实心雷达",
    "PlayerAreaWithTextureRadarAndDashedCircle": "纹理区域 + 雷达虚线环",
    "PlayerAreaWithTextureAndPlayerCircle2": "纹理区域 + 光环点",
    "PlayerAreaWithTextureAndSpotlight": "纹理区域 + 聚光",
    "FieldArea": "场地区域（多边形，不绑球员）",
    "FieldAreaWithDynamicLines": "场地区域 + 流动条纹",
    "AreaWithTexture": "纹理区域",
    "AreaWithTextureAndDynamicLines": "纹理区域 + 流动条纹",
}

# ⚠️ 这两个类型**能读进 XML 但没有符号类、没有渲染实现**（遗留）——
#    写进 analysis XML 不会报错，但画面上什么都不会出现。不要用。
NO_RENDER = {"PlayerTrajectory", "PlayerDashedTrajectory"}


def _n(v, nd=5):
    """数值格式化（保留精度但去掉多余 0）。"""
    s = f"{float(v):.{nd}f}".rstrip("0").rstrip(".")
    return s or "0"


def _pt(p):
    """(x,y) → "x y"，归一化坐标。"""
    return f"{_n(p[0])} {_n(p[1])}"


def _rgba(c):
    """★ 颜色序列化 —— **OnceSport 的 byte[4] 是 A R G B 顺序**（不是 RGBA！）。

    来源：`DBDrawingElement.cs:145-160`。例：`"255 255 0 0"` = A255 R255 G0 B0 = 不透明红。

    为可读性，本函数**入参用惯常的 (r,g,b,a)**，输出时转成 ARGB。
    """
    if isinstance(c, str):
        h = c.lstrip("#")
        if len(h) == 6:
            c = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)
        elif len(h) == 8:                       # #RRGGBBAA
            c = (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16))
        else:
            c = (255, 255, 255, 255)
    c = list(c)
    while len(c) < 4:
        c.append(255)
    r, g, b, a = (int(x) for x in c[:4])
    return f"{a} {r} {g} {b}"                   # ← A R G B


class Element:
    """一个绘图元素。可直接渲染成 XML 行。"""

    def __init__(self, etype, t0=0.0, t1=0.0, eid=None, **props):
        if etype not in TYPES:
            raise ValueError(f"未知绘图元素类型: {etype}（见 TYPES）")
        self.type = etype
        self.t0 = float(t0)
        self.t1 = float(t1)
        self.id = eid or str(uuid.uuid4())
        self.props = {k: v for k, v in props.items() if v is not None}

    def to_xml(self, indent="\t\t\t"):
        a = [f'id="{self.id}"', f'type="{self.type}"',
             f'drawingTimeStart="{_ts(self.t0)}"', f'drawingTimeStart_seconds="{_n(self.t0, 3)}"',
             f'drawingTimeEnd="{_ts(self.t1)}"', f'drawingTimeEnd_seconds="{_n(self.t1, 3)}"',
             'isChromaKeyOn="False"']
        for k, v in self.props.items():
            if isinstance(v, (tuple, list)) and len(v) == 2 and all(isinstance(i, (int, float)) for i in v):
                a.append(f'{k}="{_pt(v)}"')
            elif isinstance(v, (tuple, list)) and len(v) in (3, 4) and all(isinstance(i, int) for i in v):
                a.append(f'{k}="{_rgba(v)}"')
            elif isinstance(v, tuple) or (isinstance(v, list) and v and isinstance(v[0], (tuple, list))):
                # 点列
                a.append(f'{k}="{";".join(_pt(p) for p in v)}"')
            elif isinstance(v, bool):
                a.append(f'{k}="{v}"')
            elif isinstance(v, float):
                a.append(f'{k}="{_n(v)}"')
            elif isinstance(v, (int, str)):
                a.append(f'{k}="{v}"')
        body = "\n".join(f"{indent}\t{x}" for x in a)
        return f"{indent}<drawingelement\n{body} />"

    def __repr__(self):
        return f"<{self.type} {list(self.props)[:3]}>"


def _ts(sec):
    """秒 → HH:MM:SS.fffffff（与 .NET TimeSpan.ToString() 逐字一致）。

    .NET 会把秒补成两位（`00:00:05.0000000`），不能写成 `00:00:5.0000000`。
    """
    sec = max(0.0, float(sec))
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:010.7f}"


# ═══════════════════════ 具体可视化构造器 ═══════════════════════

def bezier_control_from_apex(start_norm, end_norm, apex_offset=0.14, apex_norm=None):
    """★ 由「想要的弧顶位置」反算二次贝塞尔控制点。

    权威事实（`NewSymbols/ParabolicArrow2Symbol.cs:831`）：
        `path.MoveTo(StartPoint); path.QuadTo(CenterPoint, EndPoint)`
    即 **`CenterPoint` 是贝塞尔控制点，不是弧顶**（曲线一般不经过它）。
    二次贝塞尔在 t=0.5 处： B(0.5) = (P0 + 2C + P2)/4
    要让弧顶落在 `apex`：
        C = 2·apex − (P0 + P2)/2

    apex 未给时，按 start→end 的中垂方向偏移 `apex_offset` 自动求弧顶
    （视频里投篮弧线总是"向上鼓"，所以默认朝画面外侧）。
    """
    sx, sy = start_norm
    ex, ey = end_norm
    mx, my = (sx + ex) / 2, (sy + ey) / 2
    if apex_norm is None:
        # 中垂方向；取 "向上"（y 更小）那一侧
        dx, dy = ex - sx, ey - sy
        L = (dx * dx + dy * dy) ** 0.5 or 1.0
        nx, ny = -dy / L, dx / L
        if ny > 0:                      # 让弧顶朝画面上方
            nx, ny = -nx, -ny
        apex_norm = (mx + nx * apex_offset, my + ny * apex_offset)
    ax, ay = apex_norm
    return (2 * ax - mx, 2 * ay - my)


def shot_arc(start_norm, end_norm, t0, t1, apex_offset=0.14, apex_norm=None,
             color=(255, 40, 40, 255), dashed=False, shadow=True,
             measure_distance=False, dist_color=(255, 255, 255, 255),
             dist_bg=(0, 0, 0, 255)):
    """★ 投篮抛物线（对应附件图 1 的红色弧线）。

    **必须给 `CenterPoint`** —— 它是二次贝塞尔控制点，缺了画不出弧。
    末端带实心箭头；`measure_distance=True` 时 OnceSport **自己在弧线中点标真实距离**
    （`GetDistanceText` → 按设置单位输出 m/ft/yd，1 位小数；未标定显示 `"??? m"`）——
    这正是图 1 顶上那个「10.7 m」。
    """
    cp = bezier_control_from_apex(start_norm, end_norm, apex_offset, apex_norm)
    props = dict(StartPoint=start_norm, EndPoint=end_norm, CenterPoint=cp,
                 Color=color, IsDashed=dashed, HasShadow=shadow)
    if measure_distance:
        props.update(UseForDistanceMeasure=True,
                     TextColor=dist_color, TextFillColor=dist_bg)
    return Element("ParabolicArrow2", t0, t1, **props)


def distance_arrow(start_norm, end_norm, t0, t1, color=(255, 255, 0, 255),
                   text_color=(255, 255, 255, 255), text_bg=(0, 0, 0, 255)):
    """★ 距离箭头 —— **天生自带测距**（`DistanceArrowSymbol.cs:453 RequiresFieldMapping => true`）。

    画一段箭头，中点自动显示真实距离。用它量「这两人间距 8.2 m」比用抛物线更直接。
    """
    return Element("DistanceArrow", t0, t1,
                   StartPoint=start_norm, EndPoint=end_norm, Color=color,
                   TextColor=text_color, TextFillColor=text_bg,
                   UseForDistanceMeasure=True)


def distance_label(start_norm, mid_norm, distance_m, t0, t1,
                   color=(255, 40, 40, 255), font_size=0.022):
    """距离文本（自算数值）。

    注意：若只是想让 OnceSport 自己标距离，优先用
    `shot_arc(measure_distance=True)` 或 `distance_arrow()`——那两个是**原生测距**，
    会跟随设置里的单位（m/ft/yd）。本函数用于**要把数值写死**的场合。
    """
    from court import M_PER_FOOT
    return Element("SimpleText2D", t0, t1,
                   Position=mid_norm, Size=(0.16, 0.035),
                   Text=f"{distance_m:.1f} m ({distance_m/M_PER_FOOT:.1f} ft)",
                   FontSize=font_size, TextColor=color,
                   UseForDistanceMeasure=True)


def probability_label(pos_norm, est, official=None, t0=None, t1=None,
                      color=(255, 214, 0, 255), font_size=0.024):
    """★ 命中概率标注（xFG% 估算 + NBA 官方值）。

    放在弧线旁：
        xFG% 42.4% · 官方 39.0% · Δ +3.4% · 防守 1.8 m

    ⚠️ 属性值里**不能有裸换行**（会破坏 XML）。多行显示应拆成多个文本元素，
    或用一个分隔符连成一行 —— 这里用 ` · `。
    """
    parts = [f"xFG% {est['xfg_pct']}"]
    if official is not None:
        parts.append(f"官方 {official*100:.1f}%")
        d = est["xfg"] - official
        parts.append(f"Δ {d*100:+.1f}%")
    parts.append(f"防守 {est['def_dist_m']:.1f} m" if est.get("def_dist_m") is not None
                 else est["difficulty"])
    txt = " · ".join(parts)
    return Element("SimpleText2DWithNumber", t0 if t0 is not None else 0.0,
                   t1 if t1 is not None else 0.0,
                   Position=pos_norm, Size=(0.24, 0.05),
                   MainText=txt,
                   NumberAsText=f"xFG% {est['xfg']*100:.0f}",
                   FontSize=font_size,
                   TextColor=color, TextBackground=(0, 0, 0, 170),
                   NumberColor=(255, 255, 255, 255), NumberBackground=(200, 30, 30, 235),
                   IsBold=True, TextAlignment="Center")


def number_badge(pos_norm, value, t0, t1,
                 color=(255, 255, 255, 255), bg=(220, 30, 30, 235)):
    """★ 数字徽标（例如把 xFG% 显示成一个大数字）。"""
    return Element("SimpleText2DWithNumber", t0, t1,
                   Position=pos_norm, Size=(0.06, 0.06),
                   NumberAsText=str(value), NumberColor=color,
                   NumberBackground=bg, TextColor=color, TextBackground=bg,
                   FontSize=0.028, IsBold=True, TextAlignment="Center")


def vision_cone(origin_norm, dir_points, t0, t1,
                vision_color=(255, 235, 59, 90), wave_color=(255, 255, 255, 60)):
    """★ 球员视线（对应附件图 2 的骨骼视线）。

    `PlayerVision` 的两个颜色字段：`VisionColor`（视锥填充）、`WaveColor`（波前描边）。
    dir_points 是视锥轮廓点列（起点=眼睛位置），交给 `CenterPoint`/`StartPoint` 布局。
    """
    return Element("PlayerVision", t0, t1,
                   StartPoint=origin_norm, CenterPoint=origin_norm,
                   Points=dir_points,
                   VisionColor=vision_color, WaveColor=wave_color,
                   Opacity=0.85)


def pass_lane(points_norm, t0, t1, dashed=True, color=(64, 196, 255, 230)):
    """★ 传球/跑动路线（对应附件图 3 的箭头）。

    ⚠️ **必须用 `PlayerArrow`**：`PlayerTrajectory` / `PlayerDashedTrajectory`
    虽然能读进 XML，但**没有符号类、没有渲染实现**（遗留类型）——写了也画不出来。
    `PlayerArrow` 支持 `IsDashed`，虚线用于「预测/备选路线」。

    多段路径只取首尾两点——`PlayerArrow` 是直线段。要画折线请串联多个元素。
    """
    return Element("PlayerArrow", t0, t1,
                   StartPoint=points_norm[0], EndPoint=points_norm[-1],
                   Color=color, IsDashed=dashed)


def ghost_player(pos_norm, t0, t1, size=0.045, color=(255, 255, 255, 120)):
    """★ 幽灵球员：预测跑位终点（半透明，表示"他应该会到这里"）。"""
    return Element("PlayerGhost", t0, t1,
                   CenterPoint=pos_norm, GhostPlayerSize=size, Color=color, Opacity=0.5)


def spotlight(pos_norm, t0, t1, radius=0.10, color=(255, 255, 255, 150)):
    """★ 聚光：把注意力引到一个人身上。"""
    return Element("Spotlight3D", t0, t1,
                   CenterPoint=pos_norm, Radius=radius,
                   Color=color, IsNewSpotlight=True, Opacity=0.7)


def radar(pos_norm, t0, t1, radius=0.08, color=(0, 200, 255, 200)):
    """★ 雷达圈：表示影响范围 / 防守覆盖半径。"""
    return Element("RadarAndDashedCircle", t0, t1,
                   CenterPoint=pos_norm, Radius=radius,
                   RadarColor=color, CircleColor=color, RaysColor=color)


def target(pos_norm, t0, t1, radius=0.03, color=(255, 60, 60, 240)):
    """★ 目标标记：圈出关键位置（空位点、错位点、篮下空档）。"""
    return Element("TargetObject", t0, t1,
                   CenterPoint=pos_norm, Radius=radius, Color=color)


def magnifier(pos_norm, t0, t1, zoom=0.12, color=(255, 255, 255, 220)):
    """★ 放大镜：局部放大（脚步、手部接触、踩线）。"""
    return Element("Magnifier", t0, t1,
                   CenterPoint=pos_norm, ZoomSize=zoom, Size=(zoom, zoom), Color=color)


def pick_and_roll(left_norm, right_norm, t0, t1, color=(255, 200, 0, 230)):
    """★ 挡拆标记：标出掩护人与持球人。"""
    return Element("PickAndRoll", t0, t1,
                   LeftPoint=left_norm, RightPoint=right_norm, Color=color)


def zone_highlight(points_norm, t0, t1, color=(0, 160, 255, 70), dashed=True):
    """★ 区域高亮：标出一块区域（联防范围、空档区、进攻强侧）。"""
    return Element("FieldArea", t0, t1,
                   Points=points_norm, Color=color, FillColor=color,
                   LineColor=color, IsDashed=dashed, Opacity=0.35)


def player_marker(pos_norm, t0, t1, idx=1, color=(255, 255, 255, 230)):
    """球员标记：圆圈 + 双层（突出被分析对象）。"""
    return Element("PlayerCircle2", t0, t1,
                   CenterPoint=pos_norm, Radius=0.028, CircleColor=color,
                   FillColor=(255, 255, 255, 30), RingNumber=str(idx))


def overlay_text(pos_norm, text, t0, t1, color=(255, 255, 255, 255), font_size=0.026):
    """通用文本（说明、结论、战术名）。"""
    return Element("SimpleText2D", t0, t1,
                   Position=pos_norm, Size=(0.24, 0.05), Text=text,
                   FontSize=font_size, TextColor=color,
                   TextBackground=(0, 0, 0, 160))


def wrap(elements, indent="\t\t\t"):
    """包成 `<drawingelements>` 块，可直接嵌进 analysis `<action>`。"""
    lines = ["\t\t\t<drawingelements>"]
    for e in elements:
        lines.append(e.to_xml(indent))
    lines.append("\t\t\t</drawingelements>")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"绘图元素类型 {len(TYPES)} 个\n")
    els = [
        shot_arc((0.30, 0.82), (0.945, 0.50), 5.0, 8.0),
        distance_label((0.30, 0.82), (0.60, 0.96), 10.7, 5.0, 8.0),
        probability_label((0.72, 0.30), {"xfg": 0.424, "xfg_pct": "42.4%",
                                          "def_dist_m": 1.8, "difficulty": "正常"}, 0.390, 5.0, 8.0),
        vision_cone((0.40, 0.55), [(0.40, 0.55), (0.55, 0.42), (0.62, 0.30)], 3.0, 5.0),
        pass_lane([(0.42, 0.60), (0.60, 0.72), (0.80, 0.80)], 6.0, 7.2),
        ghost_player((0.70, 0.35), 6.0, 8.0),
        spotlight((0.50, 0.50), 4.0, 6.0),
        radar((0.35, 0.40), 4.0, 6.0),
        target((0.88, 0.62), 4.0, 6.0),
        pick_and_roll((0.45, 0.55), (0.48, 0.62), 5.0, 7.0),
        zone_highlight([(0.60, 0.30), (0.85, 0.30), (0.85, 0.70), (0.60, 0.70)], 5.0, 9.0),
        number_badge((0.72, 0.22), 42, 5.0, 8.0),
        magnifier((0.30, 0.82), 5.0, 5.6),
    ]
    print(wrap(els)[:1400])
    print("…")
    print(f"\n共生成 {len(els)} 个元素，{len(wrap(els))} 字符")
