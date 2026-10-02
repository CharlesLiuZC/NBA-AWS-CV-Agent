# -*- coding: utf-8 -*-
"""L2↔L4 集成单测：CalibrationTimeline（时间索引 + 投影 + 场内判定 + zone 回填）。

合成单应构造：像素 = 英尺 × 10 + 平移（无透视的退化为仿射的 H，
足以验证索引/分段/边界逻辑；数值精度由 L2 层的 RANSAC 拟合保证）。
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spatial.alignment import CalibrationTimeline, CourtProjection
from spatial.calibrator import CalibrationResult


def _synth_h(scale=10.0, dx=100.0, dy=200.0):
    """px = ft*scale + offset（court→px 方向）；alignment 需要 px→court，取逆。"""
    m = np.array([[scale, 0, dx], [0, scale, dy], [0, 0, 1.0]], dtype=np.float64)
    return np.linalg.inv(m)


def _res(h, method="keypoints"):
    return CalibrationResult(ok=h is not None, h=h, reproj_err_px=5.0, conf=0.8,
                             n_inliers=8, n_mapped=9, method=method,
                             origin="auto_motion")


def _feed(tl, h, t0=0.0, n=10, dt=0.12):
    """喂一段 n 帧有效标定（8.3Hz 网格）。"""
    for i in range(n):
        tl.add(t0 + i * dt, _res(h))


def test_project_on_court_zone():
    """场内点：投影坐标正确、in_court=True、zone/dist 为几何事实。"""
    tl = CalibrationTimeline()
    h = _synth_h()
    _feed(tl, h, t0=0.0)
    # 半场 (25, 10)（禁区外、三分内 inner）→ px = (350, 300)
    p = tl.project(0.5, 350.0, 300.0)
    assert p is not None
    assert abs(p.x_ft - 25.0) < 0.01 and abs(p.y_ft - 10.0) < 0.01
    assert p.in_court
    assert p.zone in ("paint", "inner", "midrange", "three_out")
    assert abs(p.dist_to_basket_ft - np.hypot(0, 10 - 5.25)) < 0.01


def test_project_offcourt_rejected():
    """看台点（x=-30ft，远超 margin）→ in_court=False（姿态源过滤依据）。"""
    tl = CalibrationTimeline(court_margin_ft=6.0)
    _feed(tl, _synth_h(), t0=0.0)
    p = tl.project(0.5, (-30.0 * 10) + 100.0, 15.0 * 10 + 200.0)   # x_ft=-30
    assert p is not None and not p.in_court
    assert p.x_ft == -30.0


def test_project_margin_tolerance():
    """场边 4ft（<margin=6）算场内；8ft（>margin）不算。"""
    tl = CalibrationTimeline(court_margin_ft=6.0)
    _feed(tl, _synth_h(), t0=0.0)
    near = tl.project(0.5, 25.0 * 10 + 100.0, -4.0 * 10 + 200.0)    # y_ft=-4
    far = tl.project(0.5, 25.0 * 10 + 100.0, -8.0 * 10 + 200.0)     # y_ft=-8
    assert near.in_court and not far.in_court


def test_cut_isolates_segments():
    """切镜后旧段 H 不得跨段使用（I-4）；新段无有效帧 → None。"""
    tl = CalibrationTimeline()
    _feed(tl, _synth_h(), t0=0.0, n=8)
    tl.cut(1.1)
    tl.add(1.2, _res(None))            # 新段首帧标定失败（仍计段统计）
    p = tl.project(1.3, 350.0, 300.0)  # 时刻上新段，旧段 H 不可用
    assert p is None


def test_max_dt_window():
    """事件时刻距最近有效帧 > max_dt → None（时距过期）。"""
    tl = CalibrationTimeline(max_dt_s=0.3)
    _feed(tl, _synth_h(), t0=0.0, n=4)          # 覆盖 0~0.36s
    assert tl.project(0.5, 350.0, 300.0) is not None   # 距 0.36 差 0.14 ≤ 0.3
    tl2 = CalibrationTimeline(max_dt_s=0.3)
    _feed(tl2, _synth_h(), t0=0.0, n=2)         # 覆盖 0~0.12s
    assert tl2.project(0.5, 350.0, 300.0) is None  # 距 0.12 差 0.38 > 0.3


def test_segments_summary_origin():
    """段级摘要：coverage 统计 + calib_origin=auto_motion（manual 需显式）。"""
    tl = CalibrationTimeline()
    _feed(tl, _synth_h(), t0=0.0, n=6)
    tl.add(0.72, _res(None))           # 1 帧失败
    segs = tl.segments_summary()
    assert len(segs) == 1
    s = segs[0]
    assert s["frames"] == 7 and s["valid_frames"] == 6
    assert abs(s["coverage"] - 6 / 7) < 0.001
    assert s["calib_origin"] == "auto_motion"


def test_foot_px_populated_and_zone_carried():
    """贯通：姿态事件带 foot_px；zone 经 PoseShotEvent → 融合 events[].zone。"""
    from events.fusion import EventFusionVoter
    from events.pose_shot_detector import PoseShotDetector

    def kpts(wrist_y, elbow_y):
        k = [[0.0, 0.0, 0.0] for _ in range(17)]
        k[0] = [100.0, 90.0, 0.9]      # nose
        k[7] = [70.0, elbow_y, 0.9]    # 左肘
        k[9] = [60.0, wrist_y, 0.9]    # 左腕
        k[11] = [85.0, 500.0, 0.9]
        k[12] = [115.0, 500.0, 0.9]
        return k

    det = PoseShotDetector(frame_h=1080.0)
    evs = []
    for i in range(30):                # 1s：先垂手 0.4s 再上举
        up = i >= 12
        k = kpts(80, 160) if up else kpts(300, 280)
        p = {"id": 7, "bbox": [300.0, 200.0, 360.0, 420.0], "kpts17": k}
        evs += det.process_frame(0, i / 30.0, [p])
    assert len(evs) == 1
    assert evs[0].foot_px == (330.0, 420.0)      # 踝缺失 → bbox 底中点兜底

    # 踝点可见时优先于 bbox（遮挡场景脚部位置更真）
    det2 = PoseShotDetector(frame_h=1080.0)
    evs2 = []
    for i in range(30):
        up = i >= 12
        k = kpts(80, 160) if up else kpts(300, 280)
        k[15] = [315.0, 415.0, 0.9]              # 左踝
        k[16] = [345.0, 413.0, 0.9]              # 右踝
        p = {"id": 7, "bbox": [300.0, 200.0, 360.0, 420.0], "kpts17": k}
        evs2 += det2.process_frame(0, i / 30.0, [p])
    assert evs2[0].foot_px == (330.0, 414.0)     # 踝中点（≠ bbox 底 420）

    evs[0].zone = "paint"                        # 模拟标定回填
    fused = EventFusionVoter().fuse(evs, [], [])
    assert fused[0]["zone"] == "paint"
    # 无标定事件：zone 恒空串（I-2）
    evs[0].zone = ""
    fused2 = EventFusionVoter().fuse(evs, [], [])
    assert fused2[0]["zone"] == ""


def _pev(t, seg=0, pid=1, foot=(350.0, 300.0)):
    from events.pose_shot_detector import PoseShotEvent
    return PoseShotEvent(t=t, player_seg=seg, player_id=pid, conf=0.62,
                         foot_px=foot)


def test_court_filter_implausible_dist():
    """场内但 dist>35ft（heave/中圈）→ implausible 丢弃；正常三分保留。"""
    from events.court_filter import court_filter
    tl = CalibrationTimeline()
    _feed(tl, _synth_h(), t0=0.0, n=10)
    far = _pev(0.5, foot=(25.0 * 10 + 100.0, 42.0 * 10 + 200.0))   # y=42, dist≈36.8
    near = _pev(0.6, pid=2, foot=(25.0 * 10 + 100.0, 28.0 * 10 + 200.0))  # dist≈22.8
    kept, stats = court_filter([far, near], tl)
    assert kept == [near] and near.zone != ""
    assert stats["dropped_implausible"] == 1
    assert stats["dropped_implausible_detail"][0]["dist_ft"] > 35.0


def test_court_filter_offcourt_band():
    """场外带分区：越界 2~60ft=看台证据（丢）；>60ft=外推爆炸（无证据保留）。"""
    from events.court_filter import court_filter
    tl = CalibrationTimeline()
    _feed(tl, _synth_h(), t0=0.0, n=10)
    stand = _pev(0.5, foot=((-30.0) * 10 + 100.0, 10.0 * 10 + 200.0))   # x=-30
    blowup = _pev(0.6, pid=2,
                  foot=((-100.0) * 10 + 100.0, 10.0 * 10 + 200.0))      # x=-100
    kept, stats = court_filter([stand, blowup], tl)
    assert kept == [blowup] and blowup.zone == ""      # 爆炸→无证据（I-2）
    assert stats["dropped_offcourt"] == 1
    assert stats["no_calibration"] == 1


def test_court_filter_burst_suppression():
    """同段 1.5s 内连发（庆祝）→ 只留首个；跨段不受抑制。"""
    from events.court_filter import court_filter
    tl = CalibrationTimeline()
    _feed(tl, _synth_h(), t0=0.0, n=20)     # 0~2.28s
    tl.cut(2.5)
    _feed(tl, _synth_h(), t0=2.6, n=10)
    a = _pev(0.5, pid=1)
    b = _pev(0.9, pid=2)                    # 0.4s 后不同球员 → 庆祝连发
    c = _pev(2.4, pid=3)                    # 1.9s 后 → 保留
    d = _pev(2.7, seg=1, pid=4,
             foot=(25.0 * 10 + 100.0, 10.0 * 10 + 200.0))   # seg1（切镜后）
    kept, stats = court_filter([a, b, c, d], tl)
    assert [e.t for e in kept] == [0.5, 2.4, 2.7]
    assert stats["dropped_burst"] == 1


def test_court_filter_no_evidence_kept():
    """timeline=None（无标定）→ 不按位置误杀（I-2）；窗口抑制仍生效。"""
    from events.court_filter import court_filter
    evs = [_pev(0.5), _pev(0.6, pid=2)]
    kept, stats = court_filter(evs, None)
    assert kept == [evs[0]]                 # 0.1s 连发仍被时间窗仲裁
    assert stats["no_calibration"] == 2     # 两事件均无投影证据
    assert stats["dropped_burst"] == 1
    assert kept[0].zone == ""
