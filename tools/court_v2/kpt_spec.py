# -*- coding: utf-8 -*-
"""court_v2 关键点规范：27 个语义明确的球场地标（新模型自己的索引体系）。

设计要点：
- 彻底告别旧 W48 索引语义错位：新索引 0..26 每个点都有明确世界坐标与名字；
- 双模板表：NBA（英尺，50×94）/ FIBA（米，15×28，DeepSportradar/SportCenter 用）；
- flip_idx：球场左右对称 → 水平翻转合法，但语义点必须成对互换（镜像世界坐标 x→W-x）；
- 自检：python kpt_spec.py 跑对称性/表完整性单测。
"""
import json
from pathlib import Path

import numpy as np

# (new_idx, name, old_w48_idx | None, flip_partner)
# 世界坐标在下方 NBA_W / FIBA_W 表中按 new_idx 排列
SPEC = [
    (0,  "cNL",       27, 1),    # 近端左角
    (1,  "cNR",       32, 0),    # 近端右角
    (2,  "cFR",        5, 3),    # 远端右角
    (3,  "cFL",        0, 2),    # 远端左角
    (4,  "t3N_L",     28, 5),    # 近端三分·底线左
    (5,  "t3N_R",     31, 4),    # 近端三分·底线右
    (6,  "t3N_Lend",  24, 7),    # 近端三分·直线段左端
    (7,  "t3N_Rend",  25, 6),
    (8,  "t3N_apex",  19, 8),    # 近端三分·弧顶（自镜像）
    (9,  "t3F_L",      1, 10),
    (10, "t3F_R",      4, 9),
    (11, "t3F_Lend",   7, 12),
    (12, "t3F_Rend",   8, 11),
    (13, "t3F_apex",  13, 13),
    (14, "laneN_L",   29, 15),   # 近端禁区·底线左
    (15, "laneN_R",   30, 14),
    (16, "laneN_Lft", 21, 17),   # 近端禁区·罚球线左端
    (17, "laneN_Rft", 23, 16),
    (18, "ftN_mid",   22, 18),   # 近端罚球线中点
    (19, "laneF_L",    9, 20),
    (20, "laneF_R",   11, 19),
    (21, "laneF_Lft",  2, 22),
    (22, "laneF_Rft",  3, 21),
    (23, "ftF_mid",   10, 23),
    (24, "mid_L",     15, 25),   # 中线左端
    (25, "mid_R",     14, 24),
    (26, "mid_C",     16, 26),   # 中线中点
]
N_KPT = len(SPEC)
FLIP_IDX = [p for _, _, _, p in SPEC]
NAMES = [n for _, n, _, _ in SPEC]

# NBA 官方规格（英尺，x∈[0,50] 横跨，y∈[0,94] 纵深，与历史 W48 表同源核对过）
NBA_W = [
    (0, 0), (50, 0), (50, 94), (0, 94),            # 0-3 四角
    (3, 0), (47, 0), (3, 14), (47, 14), (25, 29),   # 4-8 近端三分
    (3, 94), (47, 94), (3, 80), (47, 80), (25, 65),  # 9-13 远端三分
    (17, 0), (33, 0), (17, 19), (33, 19), (25, 19),  # 14-18 近端禁区
    (17, 94), (33, 94), (17, 75), (33, 75), (25, 75),  # 19-23 远端禁区
    (0, 47), (50, 47), (25, 47),                    # 24-26 中线
]
# FIBA 解析规格（米，x∈[0,15] 横跨，y∈[0,28]；篮心 (7.5,1.575)，3pt R=6.75，
# 禁区 4.9×5.8，中线 y=14）。用于 SportCenter/DeepSportradar，下载后须 viz 校验。
FIBA_W = [
    (0, 0), (15, 0), (15, 28), (0, 28),
    (0.9, 0), (14.1, 0), (0.9, 1.415), (14.1, 1.415), (7.5, 8.325),
    (0.9, 28), (14.1, 28), (0.9, 26.585), (14.1, 26.585), (7.5, 19.675),
    (5.05, 0), (9.95, 0), (5.05, 5.8), (9.95, 5.8), (7.5, 5.8),
    (5.05, 28), (9.95, 28), (5.05, 22.2), (9.95, 22.2), (7.5, 22.2),
    (0, 14), (15, 14), (7.5, 14),
]

COURT_RECT = [(0, 0), (1, 0), (1, 1), (0, 1)]  # 归一化四角（世界坐标按表归一后使用）


def world_table(template="nba"):
    return np.array(NBA_W if template == "nba" else FIBA_W, np.float32)


def world_centered(template="fiba"):
    """FIBA/NBA 表(角原点) → 球场中心系米/英尺（SportCenter world 原点=球场中心）。"""
    w = world_table(template).astype(np.float64)
    if template == "fiba":
        return np.stack([w[:, 0] - 7.5, w[:, 1] - 14.0], 1)
    return np.stack([w[:, 0] - 25.0, w[:, 1] - 47.0], 1)


def norm_world(template="nba"):
    """世界坐标归一化到 [0,1]²，供单应与四角使用（保持长宽比语义在 H 内自然处理）。"""
    w = world_table(template).astype(np.float64)
    span = np.array([50.0, 94.0] if template == "nba" else [15.0, 28.0])
    return (w / span).astype(np.float32)


def rect_px(template="nba"):
    """四角的归一化世界坐标（顺序：近左/近右/远右/远左，与 B0 poly 同序）。"""
    n = norm_world(template)
    return np.array([n[0], n[1], n[2], n[3]], np.float32)  # cNL,cNR,cFR,cFL


def H_from_quad(quad_px, template="nba"):
    """人工四角(近左,近右,远右,远左 像素) → world→pixel 单应。"""
    import cv2
    return cv2.getPerspectiveTransform(rect_px(template).astype(np.float32),
                                       np.asarray(quad_px, np.float32))


def quad_from_H(H):
    """world→pixel H → 全场四角像素（不裁剪，允许画外）。"""
    import cv2
    r = np.array([COURT_RECT], np.float32)
    return cv2.perspectiveTransform(r, H).reshape(-1, 2)


def project_kpts(H, template="nba"):
    """world→pixel H → 27 点像素坐标 (27,2)。"""
    import cv2
    n = norm_world(template).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(n, H).reshape(-1, 2)


def solve_H_from_kpts(px, template="nba", thresh=4.0):
    """像素点(27,2, nan=不可见) → RANSAC world→pixel H。"""
    import cv2
    n = norm_world(template)
    ok = np.isfinite(px).all(axis=1)
    src = px[ok].astype(np.float32).reshape(-1, 1, 2)
    dst = n[ok].astype(np.float32).reshape(-1, 1, 2)
    if ok.sum() < 4:
        return None
    H, _ = cv2.findHomography(dst, src, cv2.RANSAC, thresh)
    return H


def write_yolo_pose_txt(path, img_w, img_h, px, vis, pad_frac=0.02):
    """27 点 → YOLO-pose 标签行。px=(27,2) 原始像素, vis=(27,) 0/1。
    bbox=可见点外扩 pad；全不可见返回 False 不落盘。
    YOLO-pose 校验拒绝负/超界坐标（实测 23.5% 帧被标 corrupt 丢弃）→
    出画点一律 vis=0，坐标钳到 [0,1]（画外几何交给模型外推，不监督）。"""
    ok = vis.astype(bool) & (px[:, 0] >= 0) & (px[:, 0] <= img_w) & \
         (px[:, 1] >= 0) & (px[:, 1] <= img_h)
    if not ok.any():
        return False
    xs, ys = px[ok, 0], px[ok, 1]
    pad = pad_frac * max(img_w, img_h)
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1, y1 = min(img_w, xs.max() + pad), min(img_h, ys.max() + pad)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return False
    kpts = []
    for i in range(N_KPT):
        if ok[i]:
            kpts += [min(max(px[i, 0] / img_w, 0), 1),
                     min(max(px[i, 1] / img_h, 0), 1), 2]
        else:
            kpts += [0, 0, 0]
    line = "0 %.6f %.6f %.6f %.6f %s" % (
        (x0 + x1) / 2 / img_w, (y0 + y1) / 2 / img_h,
        (x1 - x0) / img_w, (y1 - y0) / img_h, " ".join(f"{v:.6f}" for v in kpts))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(line + "\n", encoding="utf-8")
    return True


def self_test():
    # ① 表完整性
    assert len(NBA_W) == len(FIBA_W) == N_KPT == 27
    # ② 翻换对自反 + 镜像坐标一致性（x→W-x 必须等于 partner 的坐标）
    for t, W in (("nba", 50.0), ("fiba", 15.0)):
        tab = world_table(t)
        for i, (_, _, _, p) in enumerate(SPEC):
            assert FLIP_IDX[p] == i, f"flip 不自反 {t}#{i}"
            mir = np.array([W - tab[i][0], tab[i][1]])
            assert np.allclose(mir, tab[p], atol=0.01), \
                f"{t}#{i}({NAMES[i]}) 镜像 {mir} ≠ partner {tab[p]}"
    # ③ 四角投影往返：随机 H → 投影 → 解回 → 四角误差 < 1e-6
    import cv2
    rng = np.random.default_rng(0)
    H = np.eye(3) + rng.normal(0, 0.02, (3, 3))
    H[2, 2] = 1.0
    px = project_kpts(H)
    H2 = solve_H_from_kpts(px)
    q1, q2 = quad_from_H(H), quad_from_H(H2)
    assert np.abs(q1 - q2).max() < 1e-5, np.abs(q1 - q2).max()
    print(f"self_test OK: 27 kpt, flip 对称(nba/fiba), 投影往返 "
          f"err={np.abs(q1 - q2).max():.2e}px")
    print("flip_idx =", FLIP_IDX)


if __name__ == "__main__":
    self_test()
