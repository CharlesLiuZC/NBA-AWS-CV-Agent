# -*- coding: utf-8 -*-
"""NFR-5 状态库单测：age/stale、segment 命名空间（I-4）、reset、gc。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rtchain.core.state_store import StateStore


def test_age_and_stale():
    st = StateStore(stale_after_ms=500)
    st.update(0, 1, bbox=[0, 0, 1, 1], conf=0.9, obs_ms=1000.0)
    snap = st.snapshot(now_ms=1200.0)
    assert snap[0]["state_age_ms"] == 200 and snap[0]["stale"] is False
    snap = st.snapshot(now_ms=2000.0)
    assert snap[0]["stale"] is True                      # I-3：由消费方过滤
    assert st.snapshot(now_ms=2000.0, include_stale=False) == []


def test_segment_namespace_and_reset():
    st = StateStore()
    st.update(0, 1, bbox=[0, 0, 1, 1], conf=0.9)
    st.update(1, 1, bbox=[2, 2, 3, 3], conf=0.8)         # 同 track_id 不同 segment
    assert len(st) == 2                                   # I-4：命名空间隔离
    assert st.reset_segment(0) == 1                       # NFR-3：转场清段
    assert len(st) == 1


def test_gc():
    st = StateStore()
    st.update(0, 7, bbox=[0, 0, 1, 1], conf=0.9, obs_ms=0.0)
    assert st.gc(max_age_ms=5000, now_ms=10000.0) == 1
    assert len(st) == 0


if __name__ == "__main__":
    test_age_and_stale()
    test_segment_namespace_and_reset()
    test_gc()
    print("test_state_store: ALL PASSED")
