# -*- coding: utf-8 -*-
"""court_anchor — 从真实帧锚定 NBA 球场单应, 投影线框模型。

方法: 检测画面中红色油漆区(paint 16ft×19ft)四角 → 与球场模型对应 → H。
篮架侧(左/右)用橙红篮圈像素自动猜, 可手动覆盖。投影仅供光绘网格风格化渲染,
不声称标定精度(校准口径见 cv/spatial/calibrator.py 正线)。
"""
from __future__ import annotations

import cv2
import numpy as np

W_FT, L_FT = 50.0, 94.0          # 球场宽/长
PAINT_HW, PAINT_D = 8.0, 19.0    # 油漆区半宽/深
RIM_Y = 5.25                      # 篮筐中心离底线
FT_R, C3 = 6.0, 23.75             # 罚球圈半径 / 三分弧半径
C3_CORNER_X, C3_CORNER_Y = 22.0, 14.0  # 底角三分: 离边线距离 / 直线段深度


def _order_quad(pts: np.ndarray) -> np.ndarray:
    """任意4点 → tl,tr,br,bl 顺序。"""
    s = pts.sum(1)
    d = np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)],
                     pts[np.argmax(s)], pts[np.argmax(d)]], dtype=np.float32)


def detect_hoop_side(frame_bgr: np.ndarray) -> str:
    """橙红篮圈质心在画面哪侧(相对画面中心), 无检出默认 right。"""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (5, 120, 160), (25, 255, 255))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    ys, xs = np.nonzero(mask)
    if len(xs) < 40:
        return "right"
    return "right" if np.median(xs) > frame_bgr.shape[1] / 2 else "left"


def _detect_quad_one(frame_bgr: np.ndarray) -> tuple[np.ndarray, float] | None:
    """单帧红油漆区四角(tl,tr,br,bl) + 面积。带几何约束, 不合格返回 None。"""
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    red = cv2.inRange(hsv, (0, 90, 70), (8, 255, 255)) | \
        cv2.inRange(hsv, (170, 90, 70), (180, 255, 255))
    red = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    red = cv2.morphologyEx(red, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    # 只取下半幅(球场地板), 避开台/队标红色
    h_img = frame_bgr.shape[0]
    red[: int(h_img * 0.42), :] = 0
    cnts, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    cnt = max(cnts, key=cv2.contourArea)
    area = cv2.contourArea(cnt)
    if area < 2500:
        return None
    peri = cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
    if len(approx) == 4:
        quad = approx.reshape(-1, 2).astype(np.float32)
    else:
        box = cv2.minAreaRect(cnt)
        quad = cv2.boxPoints(box).astype(np.float32)
    tl, tr, br, bl = _order_quad(quad)
    w_top = np.linalg.norm(tr - tl)
    w_bot = np.linalg.norm(br - bl)
    h_left = np.linalg.norm(bl - tl)
    h_right = np.linalg.norm(br - tr)
    # 侧视油漆区: 深度边(左右)应显著长于跨宽边(上下)的投影比例范围内
    ratio = max(h_left, h_right) / max(w_top, w_bot)
    if not (0.10 <= ratio <= 0.62):
        return None
    # 近边(下)应比远边(上)宽(透视)
    if w_bot < w_top * 0.92:
        return None
    return np.array([tl, tr, br, bl], np.float32), area


def anchor_robust(frames_bgr: list[np.ndarray], hoop: str = "auto"
                  ) -> tuple[np.ndarray, dict]:
    """多帧检测 → 几何合格 quad 集合 → 角点中位数(离群帧自动剔除)。"""
    quads = []
    for fr in frames_bgr:
        r = _detect_quad_one(fr)
        if r is not None:
            quads.append(r[0])
    if not quads:
        raise ValueError("no valid paint quad in any sampled frame")
    q = np.median(np.stack(quads), axis=0)
    # 剔除与中位数偏差大的帧后再取一次中位数
    keep = [x for x in quads if np.max(np.linalg.norm(x - q, axis=1)) < 90]
    if keep:
        q = np.median(np.stack(keep), axis=0)
    diag = {"hoop": hoop, "quad_px": q.round(1).tolist(),
            "n_frames": len(frames_bgr), "n_valid": len(quads), "n_kept": len(keep)}
    return quad_to_homography(q, hoop), diag


def quad_to_homography(quad_tl_tr_br_bl: np.ndarray, hoop: str) -> np.ndarray:
    tl, tr, br, bl = [np.asarray(x, np.float32) for x in quad_tl_tr_br_bl]
    sx = 1.0 if hoop == "right" else -1.0
    court = np.array([[sx * PAINT_HW, PAINT_D], [sx * PAINT_HW, 0.0],
                      [-sx * PAINT_HW, 0.0], [-sx * PAINT_HW, PAINT_D]],
                     dtype=np.float32)
    H, _ = cv2.findHomography(court, np.array([tl, tr, br, bl], np.float32))
    return H


def anchor_from_frame(frame_bgr: np.ndarray, hoop: str = "auto") -> tuple[np.ndarray, dict]:
    """返回 (H 3x3 court(ft)→image, 诊断dict)。失败抛 ValueError。"""
    if hoop == "auto":
        hoop = detect_hoop_side(frame_bgr)
    r = _detect_quad_one(frame_bgr)
    if r is None:
        raise ValueError("no valid red paint quad")
    quad, area = r
    H = quad_to_homography(quad, hoop)
    diag = {"hoop": hoop, "quad_px": quad.round(1).tolist(), "area": area}
    return H, diag


def _proj(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """court(ft) 数组 (N,2) → image 像素 (N,2)。"""
    p = cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float32),
                                 H).reshape(-1, 2)
    return p


def court_polylines(H: np.ndarray) -> tuple[list, list]:
    """返回 (强线列表, 网格线列表), 每条线是 image 像素点数组。
    强线=球场标线(底线/边线/油漆区/罚球圈/三分弧/中圈), 网格=5ft 地板网格。"""
    strong, grid = [], []

    def add(dst, poly_ft):
        img = _proj(H, np.array(poly_ft, np.float32))
        dst.append(img)

    # 底线 + 边线(到中线) + 中线
    add(strong, [(-W_FT / 2, 0), (W_FT / 2, 0)])
    add(strong, [(-W_FT / 2, 0), (-W_FT / 2, L_FT / 2)])
    add(strong, [(W_FT / 2, 0), (W_FT / 2, L_FT / 2)])
    add(strong, [(-W_FT / 2, L_FT / 2), (W_FT / 2, L_FT / 2)])
    # 油漆区 + 罚球线
    add(strong, [(-PAINT_HW, 0), (-PAINT_HW, PAINT_D)])
    add(strong, [(PAINT_HW, 0), (PAINT_HW, PAINT_D)])
    add(strong, [(-PAINT_HW, PAINT_D), (PAINT_HW, PAINT_D)])
    # 罚球圈
    th = np.linspace(0, 2 * np.pi, 48)
    add(strong, [(0 + FT_R * np.sin(a), PAINT_D + FT_R * np.cos(a)) for a in th])
    # 三分: 底角直线 + 弧
    add(strong, [(-C3_CORNER_X, 0), (-C3_CORNER_X, C3_CORNER_Y)])
    add(strong, [(C3_CORNER_X, 0), (C3_CORNER_X, C3_CORNER_Y)])
    a0 = np.arcsin(C3_CORNER_X / C3)          # 与底角直线衔接
    arc = [(C3 * np.sin(a), RIM_Y + C3 * np.cos(a))
           for a in np.linspace(-a0, a0, 64)]
    add(strong, arc)
    # 中圈
    add(strong, [(6 * np.sin(a), L_FT / 2 + 6 * np.cos(a)) for a in th])
    # 无限制区弧(合理近似即可)
    add(strong, [(4 * np.sin(a), RIM_Y + 4 * np.cos(a)) for a in th])

    # 5ft 网格
    for x in np.arange(-W_FT / 2, W_FT / 2 + 0.1, 5):
        if abs(abs(x) - PAINT_HW) < 0.5 or abs(abs(x) - C3_CORNER_X) < 0.5:
            continue
        add(grid, [(x, 0), (x, L_FT / 2)])
    for y in np.arange(5, L_FT / 2, 5):
        if abs(y - PAINT_D) < 0.5:
            continue
        add(grid, [(-W_FT / 2, y), (W_FT / 2, y)])
    return strong, grid
