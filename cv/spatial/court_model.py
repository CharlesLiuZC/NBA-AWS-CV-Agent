# -*- coding: utf-8 -*-
"""NBA 半场标准几何（英尺，v3.0/TECH_STACK §2 口径，沿用 spatial_pipeline.py 坐标系）。

坐标系（与 _annot/spatial/spatial_pipeline.py 一致）：
- 原点 = 本方底线与左边线交点，X 沿底线向右 [0,50]，Y 向对方中线纵深 [0,47]
- 禁区（paint）：X∈[17,33]，Y∈[0,19]
- 篮筐中心：(25, 5.25)
- 罚球线：Y=19；罚球圆：圆心 (25,19) 半径 6
- 三分：弧心=篮筐，半径 23.75；角部直线段 X∈{3,47}，Y∈[0,14]
- 弧顶：(25, 5.25+23.75) = (25, 29)
"""
from __future__ import annotations

import math

# 半场常量（英尺）
COURT_W = 50.0
COURT_L = 47.0
PAINT_X = (17.0, 33.0)
PAINT_Y = 19.0
BASKET = (25.0, 5.25)
FT_Y = 19.0
FT_R = 6.0
THREE_R = 23.75
THREE_X = (3.0, 47.0)          # 角部直线段
THREE_CORNER_Y = 14.0          # 直线段长（从底线）
ARC_APEX = (25.0, BASKET[1] + THREE_R)   # (25, 29)
RESTRICTED_R = 4.0

# 三分弧与角部直线段交点（wing）
_WING_DY = math.sqrt(THREE_R ** 2 - (THREE_X[0] - BASKET[0]) ** 2)  # ≈8.95
WING_L = (THREE_X[0], BASKET[1] + _WING_DY)   # ≈(3, 14.2)
WING_R = (THREE_X[1], BASKET[1] + _WING_DY)   # ≈(47, 14.2)


def zone_of(x: float, y: float) -> str:
    """区域判定（沿用 spatial_pipeline.zone_of 语义）。"""
    if y < 0:
        return "backcourt"
    if y > COURT_L:
        return "offcourt"
    db = math.hypot(x - BASKET[0], y - BASKET[1])
    if db > THREE_R:
        return "three_out"
    if PAINT_X[0] <= x <= PAINT_X[1] and 0 <= y <= PAINT_Y:
        return "paint"
    if db < 12:
        return "inner"
    return "midrange"


def is_three(x: float, y: float) -> bool:
    return math.hypot(x - BASKET[0], y - BASKET[1]) > THREE_R
