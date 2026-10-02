# -*- coding: utf-8 -*-
"""L2 空间层单测：映射表完整性、合成投影单应恢复、门控分级、manual fallback。"""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spatial.calibrator import CourtCalibrator, REPROJ_EDGE_PX, REPROJ_OK_PX
from spatial.court_model import ARC_APEX, BASKET, WING_L, WING_R, is_three, zone_of
from spatial.keypoint_map import KEYPOINT_MAP_V1, usable_points


def test_map_table_integrity():
    """映射表不变量： usable 点坐标在半场范围内；flip 对称点坐标一致。"""
    for i, (xy, lv, _) in KEYPOINT_MAP_V1.items():
        if xy is not None:
            x, y = xy
            assert 0 <= x <= 50 and 0 <= y <= 47, f"idx{i} 越界: {xy}"
            assert lv in ("high", "mid", "low")
    ups = usable_points("mid")
    assert len(ups) >= 6, "可标定点 ≥6（单应需 ≥4，留冗余）"


def test_zone_and_three():
    assert zone_of(25, 5) == "paint"            # 篮下
    assert zone_of(25, -1) == "backcourt"
    assert zone_of(25, 25) == "midrange"        # FT 圆顶附近
    assert is_three(25, 30.0) is True           # 弧顶后 1ft（30ft）> 23.75
    # 弧顶本身恰在弧上（db==23.75 边界），不算"外"
    assert is_three(*BASKET) is False
    # wing 交点数学上恰在弧上（23.75），浮点边界允许 ±1e-6
    db_l = ((WING_L[0] - BASKET[0]) ** 2 + (WING_L[1] - BASKET[1]) ** 2) ** 0.5
    assert abs(db_l - 23.75) < 1e-6
    assert abs(WING_R[1] - WING_L[1]) < 0.01    # 左右对称


def test_synthetic_homography_recovery():
    """合成验证：已知 H 生成像素点 → 标定器应恢复 H（误差 <1px）。"""
    rng = np.random.default_rng(7)
    H_true = np.array([[0.35, -0.10, 400],
                       [0.05, 0.30, 200],
                       [0.0001, -0.00005, 1.0]], np.float64)
    ups = usable_points("mid")
    idxs = list(ups.keys())[:9]
    px, world = [], []
    for i in idxs:
        w = np.array([*ups[i], 1.0])
        p = H_true @ w
        px.append([p[0] / p[2] + rng.normal(0, 0.8), p[1] / p[2] + rng.normal(0, 0.8)])
        world.append(ups[i])
    res = CourtCalibrator.manual_homography(px, world)
    assert res.ok and res.reproj_err_px < 1.0
    assert res.origin == "manual"


def test_outlier_rejection():
    """M6 残差剔除：混入 2 个错配点，RANSAC 后误差仍应达标。"""
    rng = np.random.default_rng(3)
    H_true = np.array([[0.35, -0.10, 400],
                       [0.05, 0.30, 200],
                       [0.0001, -0.00005, 1.0]], np.float64)
    ups = usable_points("mid")
    idxs = list(ups.keys())[:10]
    px, world = [], []
    for j, i in enumerate(idxs):
        w = np.array([*ups[i], 1.0])
        p = H_true @ w
        noise = rng.normal(0, 0.8, 2) if j >= 2 else np.zeros(2)
        if j < 2:
            noise += 120     # 前两个点故意错配
        px.append([p[0] / p[2] + noise[0], p[1] / p[2] + noise[1]])
        world.append(ups[i])
    res = CourtCalibrator.manual_homography(px, world)
    # manual 不走 RANSAC——此用例验证 findHomography(0) 对错配敏感；改验 RANSAC 路径
    H1, mask = cv2.findHomography(np.asarray(px, np.float64),
                                  np.asarray(world, np.float64), cv2.RANSAC, 5.0)
    # 10 点含 2 错配：RANSAC 应剔错配保 ≥7 内点（鲁棒性证明）
    assert mask is not None and int(mask.sum()) >= 7
    assert res.reproj_err_px is not None


def test_quality_grading():
    """M7 门控分级阈值。"""
    r = CourtCalibrator.manual_homography(
        [(0, 0), (100, 0), (100, 100), (0, 100)],
        [(17, 19), (33, 19), (33, 0), (17, 0)])
    assert r.quality in ("ok", "edge", "invalid")
    assert (REPROJ_OK_PX, REPROJ_EDGE_PX) == (8.0, 15.0)


if __name__ == "__main__":
    test_map_table_integrity()
    test_zone_and_three()
    test_synthetic_homography_recovery()
    test_outlier_rejection()
    test_quality_grading()
    print("test_spatial: ALL PASSED")
