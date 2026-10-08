# -*- coding: utf-8 -*-
"""L4 事件层单测：姿态源（合成 kpts17 时序）、比分牌 band-diff、投票器三选二。"""
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from events.audio_keyword_source import AudioKeywordSource, KeywordHit
from events.fusion import EventFusionVoter
from events.pose_shot_detector import PoseShotDetector, PoseShotEvent
from events.scoreboard_source import ScoreboardReading, ScoreboardSource


def _kpts(wrist_y, elbow_y, nose_y=90.0, hip_y=500.0, conf=0.9):
    """构造一个 kpts17：只有用到的点有意义。y 向下为正。"""
    k = [[0.0, 0.0, 0.0] for _ in range(17)]
    k[0] = [100.0, nose_y, conf]
    k[5] = [80.0, 260.0, conf]    # 左肩
    k[6] = [120.0, 260.0, conf]   # 右肩
    k[7] = [70.0, elbow_y, conf]  # 左肘
    k[9] = [60.0, wrist_y, conf]  # 左腕
    k[11] = [85.0, hip_y, conf]   # 左髋
    k[12] = [115.0, hip_y, conf]  # 右髋
    return k


def test_pose_shot_basic():
    """腕从肩下升到头上 → 恰一个出手事件；保持时间不足不触发。"""
    det = PoseShotDetector(frame_h=1080.0)
    evs = []
    # 0-0.4s：腕在肘下（未上举）
    for i in range(12):
        evs += det.process_frame(0, i / 30.0, [{"id": 1, "kpts17": _kpts(300, 280)}])
    # 0.4-0.8s：腕升至头上（y=80 < 鼻 y=90）
    for i in range(12, 26):
        evs += det.process_frame(0, i / 30.0, [{"id": 1, "kpts17": _kpts(80, 160)}])
    # 0.9-1.1s：回落
    for i in range(27, 34):
        evs += det.process_frame(0, i / 30.0, [{"id": 1, "kpts17": _kpts(300, 280)}])
    assert len(evs) == 1, f"期望 1 次出手，得 {len(evs)}"
    assert evs[0].conf >= 0.6
    # 二次出手（间隔 >1s）
    evs2 = []
    for i in range(45, 60):
        evs2 += det.process_frame(0, i / 30.0, [{"id": 1, "kpts17": _kpts(80, 160)}])
    assert len(evs2) == 1


def test_pose_shot_hold_reject():
    """上举仅 0.05s（挥手）→ 不触发。"""
    det = PoseShotDetector(frame_h=1080.0)
    evs = []
    for i in range(30):
        up = 10 <= i <= 11          # ~0.07s
        k = _kpts(80, 160) if up else _kpts(300, 280)
        evs += det.process_frame(0, i / 30.0, [{"id": 2, "kpts17": k}])
    assert evs == []


def test_pose_reset_segment():
    det = PoseShotDetector()
    det.process_frame(0, 0.0, [{"id": 1, "kpts17": _kpts(80, 160)}])
    det.reset_segment(0)
    assert all(k[0] != 0 for k in det._trks) or len(det._trks) == 0


def _sb_frame(home_extra: int = 0) -> "np.ndarray":
    """合成 1080p 帧：ESPN 条内 away/home 分数带画白块。"""
    import numpy as np
    frame = np.zeros((1080, 1920, 3), np.uint8)
    x0, y0, x1, y1 = (int(0.24 * 1920), int(0.895 * 1080),
                      int(0.76 * 1920), int(0.965 * 1080))
    roi_w, roi_h = x1 - x0, y1 - y0
    # away band
    ax0, ay0, ax1, ay1 = (x0 + int(0.205 * roi_w), y0 + int(0.08 * roi_h),
                          x0 + int(0.245 * roi_w), y0 + int(0.70 * roi_h))
    cv2.rectangle(frame, (ax0, ay0), (ax1, ay1), (255, 255, 255), -1)
    # home band（base 填 40%，home_extra 向下延伸模拟得分：数字变化→白像素增多）
    hx0, hy0, hx1, hy1 = (x0 + int(0.375 * roi_w), y0 + int(0.08 * roi_h),
                          x0 + int(0.425 * roi_w), y0 + int(0.70 * roi_h))
    base_h = int((hy1 - hy0) * 0.4)
    cv2.rectangle(frame, (hx0, hy0), (hx1, hy0 + base_h + home_extra),
                  (255, 255, 255), -1)
    # 条内其他白字（凑 total 白像素）
    cv2.rectangle(frame, (x0 + 20, y0 + 10), (x0 + 120, y0 + 50),
                  (255, 255, 255), -1)
    return frame


def test_scoreboard_band_diff():
    """合成帧 band-diff：home 分数带白像素突增 → 连续 2 帧确认 changed='home'。"""
    sb = ScoreboardSource(min_white_px=800)
    r1 = sb.read(_sb_frame(), 0.0)
    assert r1.ok and r1.changed is None
    sb.read(_sb_frame(home_extra=25), 1.0)           # 突变帧 1（候选）
    r3 = sb.read(_sb_frame(home_extra=25), 2.0)      # 突变帧 2（确认）
    assert r3.changed == "home"
    mk = sb.feed(r3)
    assert len(mk) == 1 and mk[0]["team"] == "home" and mk[0]["type"] == "make"
    r4 = sb.read(_sb_frame(home_extra=25), 3.0)      # 基准已翻新 → 不再报
    assert r4.changed is None
    assert sb.feed(r4) == []


def test_scoreboard_feed_only_on_change():
    """changed=None → 无事件。"""
    sb = ScoreboardSource()
    r = ScoreboardReading(0.0, 100, 100, None, True)
    assert sb.feed(r) == []
    r2 = ScoreboardReading(1.0, 100, 130, "home", True)
    mk = sb.feed(r2)
    assert mk and mk[0]["team"] == "home"


def test_scoreboard_reset():
    """切镜 reset：基准清空后不再误报。"""
    sb = ScoreboardSource(min_white_px=800)
    sb.read(_sb_frame(), 0.0)
    sb.read(_sb_frame(home_extra=25), 1.0)
    sb.reset()
    r = sb.read(_sb_frame(home_extra=25), 2.0)   # reset 后此帧成为新基准
    assert r.changed is None


def test_fusion_two_of_three():
    """pose+audio 无 make → shot（conf≥0.6 双源 narrate）。"""
    v = EventFusionVoter()
    pe = [PoseShotEvent(t=10.0, player_seg=0, player_id=7, conf=0.75)]
    hits = [KeywordHit(t=10.8, word="三分！", ev_type="shot", prob=0.7)]
    evs = v.fuse(pe, [], hits)
    assert len(evs) == 1 and evs[0]["type"] == "shot"
    assert evs[0]["verify"] == "pose+audio"
    assert evs[0]["narrate"] is True
    assert "scoreboard" not in evs[0]["verify"]


def test_fusion_make_hard_evidence():
    """pose+scoreboard make → make 事件，硬证据抬底 conf≥0.75。"""
    v = EventFusionVoter()
    pe = [PoseShotEvent(t=10.0, player_seg=0, player_id=7, conf=0.62)]
    makes = [{"team": "home", "delta": 2, "t": 11.5, "type": "make"}]
    evs = v.fuse(pe, makes, [])
    assert evs[0]["type"] == "make"
    assert evs[0]["conf"] >= 0.75
    assert evs[0]["narrate"] is True
    assert evs[0]["make"] is True


def test_fusion_miss_when_no_make():
    """pose+audio 但 make_window 内无比分变化 → shot（miss 候选由渲染层注解）。"""
    v = EventFusionVoter()
    pe = [PoseShotEvent(t=10.0, player_seg=0, player_id=7, conf=0.75)]
    evs = v.fuse(pe, [], [KeywordHit(t=10.5, word="出手", ev_type="shot", prob=0.7)])
    assert evs[0]["type"] == "shot"


def test_fusion_orphan_make_single_source():
    """孤立 make（姿态漏检）→ 单源 conf=0.75、narrate=False（只叠加）。"""
    v = EventFusionVoter()
    evs = v.fuse([], [{"team": "away", "delta": 3, "t": 20.0, "type": "make"}], [])
    assert len(evs) == 1 and evs[0]["type"] == "make"
    assert evs[0]["verify"] == "scoreboard"
    assert evs[0]["narrate"] is False


def test_audio_match():
    words = [{"t0": 5.0, "t1": 5.4, "word": "三分命中！"},
             {"t0": 8.0, "t1": 8.3, "word": "for three"},
             {"t0": 9.0, "t1": 9.2, "word": "篮板"}]
    hits = AudioKeywordSource.match_keywords(words)
    types = {h.ev_type for h in hits}
    assert "make" in types and "shot" in types
    near = AudioKeywordSource.hits_near(hits, 5.2, window=1.0)
    assert all(abs(h.t - 5.2) <= 1.0 for h in near)


if __name__ == "__main__":
    test_pose_shot_basic()
    test_pose_shot_hold_reject()
    test_pose_reset_segment()
    test_scoreboard_band_diff()
    test_fusion_two_of_three()
    test_fusion_make_hard_evidence()
    test_fusion_miss_when_no_make()
    test_fusion_orphan_make_single_source()
    test_audio_match()
    print("test_events: ALL PASSED")
