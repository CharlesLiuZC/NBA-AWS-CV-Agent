# -*- coding: utf-8 -*-
"""
球场几何与坐标系
═══════════════════════════════════════════════════════════════════════════
OnceSport 用 `fieldMapper` 描述场地：`<名称> ;;fm;; <长(m)> ;;fm;; <宽(m)>`
篮球用 `NBA_Basketball ;;fm;; 28.6512 ;;fm;; 15.24`（= 94 ft × 50 ft）。

本模块统一两种坐标：
    · 米制球场坐标 (x, y)：原点在**左下角**（面向球场，底线×边线交点）
      x ∈ [0, 28.6512]  沿长边（底线 → 对面底线）
      y ∈ [0, 15.24]    沿短边
    · 归一化坐标 (u, v) ∈ [0,1]²：OnceSport 绘图元素的默认存储方式

篮筐位置：距底线 1.575 m（5.25 ft），居中于 y = 7.62 m
"""

import math

# ── NBA 标准球场尺寸（米）───────────────────────────────────────────────
COURT_LEN = 28.6512        # 94 ft
COURT_WID = 15.24          # 50 ft

RIM_FROM_BASELINE = 1.575  # 5.25 ft
RIM_HEIGHT = 3.048         # 10 ft = 3.048 m
RIM_RADIUS = 0.2286        # 篮圈半径 9 inch

# 两个篮筐
HOOPS = {
    "left":  (RIM_FROM_BASELINE, COURT_WID / 2),                 # 近端（x≈1.575）
    "right": (COURT_LEN - RIM_FROM_BASELINE, COURT_WID / 2),     # 远端（x≈27.076）
}

# 三分线
THREE_ARC_RADIUS = 7.239   # 23.75 ft —— 弧线部分，以篮筐中心为圆心
CORNER_Y = 0.9144          # 3 ft —— 底角直线段距边线距离
# 底角直线段与弧线的交点横坐标（相对底线）：sqrt(7.239² − (7.62−0.9144)²) ≈ 2.728
CORNER_X = math.sqrt(THREE_ARC_RADIUS ** 2 - (COURT_WID / 2 - CORNER_Y) ** 2)

# 罚球线 / 油漆区
FT_LINE_FROM_BASELINE = 5.791   # 19 ft
PAINT_WID = 4.877               # 16 ft
PAINT_LEN = 5.791

# 内线 / 外线分界（NBA 官方口径：距篮筐 20 英尺）
INTERIOR_RADIUS = 6.096         # 20 ft

M_PER_FOOT = 0.3048


def ft(x):
    return x / M_PER_FOOT


def dist_to_hoop(x, y, hoop="left"):
    """球员/球到篮筐的直线距离（米）。"""
    hx, hy = HOOPS[hoop]
    return math.hypot(x - hx, y - hy)


def nearest_hoop(x, y):
    """离哪个篮筐更近。"""
    a = dist_to_hoop(x, y, "left")
    b = dist_to_hoop(x, y, "right")
    return ("left", a) if a <= b else ("right", b)


def is_three(x, y, hoop="left"):
    """是否在三分线外。

    NBA 三分线 = 弧线（半径 7.239 m，圆心为篮筐）+ 两段底角直线（距边线 0.9144 m）。
    判定：
        ① 到篮筐距离 ≥ 7.239 m → 在弧线外
        ② 落在底角条带（y ≤ 0.9144 或 y ≥ 14.3256）→ 在直线外
    """
    hx, hy = HOOPS[hoop]
    if math.hypot(x - hx, y - hy) >= THREE_ARC_RADIUS:
        return True
    if y <= CORNER_Y or y >= COURT_WID - CORNER_Y:
        return True
    return False


def is_interior(x, y, hoop="left"):
    """内线（距篮筐 20 英尺内）—— NBA 官方引力值的内外线分界。"""
    return dist_to_hoop(x, y, hoop) <= INTERIOR_RADIUS


def zone_of(x, y, hoop="left"):
    """区域标签（与 panel.py 的 zone 维度一致）。"""
    hx, hy = HOOPS[hoop]
    d = dist_to_hoop(x, y, hoop)
    dy = y - hy
    dx = x - hx
    if d <= 1.5:
        return "paint"
    if d <= 3.0:
        return "paint"
    if d <= 4.6:
        return "short_mid"
    if d <= 5.8:
        return "elbow" if abs(dy) < 2.0 else "short_mid"
    if d >= THREE_ARC_RADIUS:
        # 三分线外细分
        if abs(dy) > 6.0:
            return "three_corner"
        if abs(dy) < 1.6:
            return "three_top"
        return "three_wing"
    return "long_mid"


# ── 坐标转换 ────────────────────────────────────────────────────────────
def to_norm(x, y):
    """米制 → 归一化 [0,1]²（OnceSport 绘图元素用）。"""
    return (x / COURT_LEN, y / COURT_WID)


def to_meters(u, v):
    """归一化 → 米制。"""
    return (u * COURT_LEN, v * COURT_WID)


def to_px(x, y, w, h, origin="top-left", flip_y=True):
    """米制 → 视频像素坐标。

    origin: 'top-left'（视频常用）
    flip_y: 球场坐标 y 向上，视频像素 y 向下 → 需翻转
    """
    px = x / COURT_LEN * w
    py = y / COURT_WID * h
    if flip_y:
        py = h - py
    return (px, py)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"球场 {COURT_LEN}×{COURT_WID} m（{ft(COURT_LEN):.0f}×{ft(COURT_WID):.0f} ft）")
    print("篮筐:", {k: (round(v[0], 3), round(v[1], 3)) for k, v in HOOPS.items()})
    tests = [
        ("篮下", 2.5, 7.62), ("中距离", 6.0, 7.62), ("弧顶三分", 9.2, 7.62),
        ("底角三分", 2.0, 0.90), ("底角两分", 1.6, 1.50), ("超远", 14.0, 7.62),
    ]
    print(f"\n{'位置':<10}{'米':>7}{'英尺':>8}{'区域':<14}{'三分':<6}{'内线':<6}")
    for n, x, y in tests:
        h, d = nearest_hoop(x, y)
        print(f"{n:<10}{d:>7.2f}{ft(d):>8.1f}{zone_of(x,y,h):<14}"
              f"{str(is_three(x,y,h)):<6}{str(is_interior(x,y,h)):<6}")
