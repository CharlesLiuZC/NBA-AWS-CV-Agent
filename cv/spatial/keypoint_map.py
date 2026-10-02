# -*- coding: utf-8 -*-
"""48 关键点索引 → 半场世界坐标（英尺）映射表 v1。

推导过程（2026-10-02，HITL）：
- 数据源：Roboflow `basketball-court-detection-2-btzpp`（CC BY-4.0，48 点，kpt_shape[48,3]）
  的 GT 标注样例（train #0-#4，多视角）+ `flip_idx` 对称结构交叉验证；
- 关键结论：flip 对 = 同半场左右地标互换（图0中 29/30/31 与 12/13/14 同时出现在
  禁区左右两侧），自对称点（flip_idx[i]==i）落在球场纵轴上；
- 置信分级：high=多视角位置吻合；mid=单视角+几何吻合；low/None=歧义（标定器不使用，
  由 calibrator 的 RANSAC+残差剔除兜底——GSR 论文的离群点剔除思想）。

本表与 schemas/court_keypoints.json 同步维护（JSON 为权威落档，本模块为运行时加载）。
"""
from __future__ import annotations

from .court_model import (ARC_APEX, FT_Y, PAINT_X, THREE_X, WING_L, WING_R,
                          COURT_W)

# 半场 X 常量
XL, XR = PAINT_X            # 17, 33
WING_LY = WING_L[1]         # ≈14.2
WING_RY = WING_R[1]

# 索引 → (世界坐标 or None, 置信级, 说明)
# 坐标系：X 沿底线 [0,50]，Y 纵深 [0,47]，篮筐 (25,5.25)
KEYPOINT_MAP_V1: dict[int, tuple[tuple[float, float] | None, str, str]] = {
    # ---- 禁区 8 点（高置信：双视角交叉验证）----
    29: ((XL, FT_Y), "high", "FT线左端(elbow L)"),
    12: ((XR, FT_Y), "high", "FT线右端(elbow R)"),
    31: ((XL, 0.0), "high", "禁区左下角(底线端)"),
    14: ((XR, 0.0), "high", "禁区右下角(底线端)"),
    30: ((XL, FT_Y / 2), "mid", "禁区左线中点"),
    13: ((XR, FT_Y / 2), "mid", "禁区右线中点"),
    22: ((25.0, FT_Y), "high", "FT线中点(轴上,自对称)"),
    # ---- FT 圆与禁区顶线交点 ----
    8:  ((25.0 - 4.0, FT_Y), "mid", "FT圆∩顶线左(19,19)"),
    34: ((25.0 + 4.0, FT_Y), "mid", "FT圆∩顶线右(31,19)"),
    # ---- 三分线 ----
    27: ((THREE_X[0], WING_LY), "high", "三分左wing(弧∩直线段)"),
    38: ((THREE_X[1], WING_RY), "high", "三分右wing(弧∩直线段)"),
    37: ((ARC_APEX[0], ARC_APEX[1]), "high", "三分弧顶(轴上,自对称)"),
    28: ((THREE_X[0], 0.0), "mid", "左底角三分点(直线段∩底线)"),
    39: ((THREE_X[1], 0.0), "mid", "右底角三分点(直线段∩底线)"),
    # ---- 底线/边线 ----
    35: ((COURT_W, 0.0), "mid", "底线右端∩边线"),
    # ---- 歧义点（可见但不用于标定；M6 残差剔除兜底）----
    0: (None, "low", "远端半场对称点(35的flip对)"),
    1: (None, "low", "远端半场对称点(36的flip对)"),
    36: (None, "low", "底线区第二点(待HITL确认)"),
    41: (None, "low", "近端边线点(待HITL确认)"),
    33: (None, "low", "近端边线点(待HITL确认)"),
    32: (None, "low", "FT圆顶/弧顶歧义(待HITL确认)"),
    16: (None, "low", "待确认"),
    17: (None, "low", "待确认"),
    26: (None, "low", "待确认(16的flip对)"),
}


def load_map() -> dict[int, tuple[tuple[float, float] | None, str, str]]:
    """返回映射表（后续版本从 schemas/court_keypoints.json 加载）。"""
    return dict(KEYPOINT_MAP_V1)


def usable_points(threshold: str = "high") -> dict[int, tuple[float, float]]:
    """取可用于标定的点（置信 ≥ threshold）。
    默认 high（8 点：禁区 4 角+FT 线 3 点+双 wing+弧顶）——mid 档的
    35/28/39 在部分视角会产生错误对应（实测 seg5 误差 307px），默认排除；
    RANSAC + 几何校验兜底。"""
    order = {"high": 0, "mid": 1, "low": 2}
    min_lv = order.get(threshold, 1)
    return {i: xy for i, (xy, lv, _) in KEYPOINT_MAP_V1.items()
            if xy is not None and order.get(lv, 2) <= min_lv}
