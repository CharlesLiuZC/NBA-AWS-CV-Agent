# -*- coding: utf-8 -*-
"""NFR-5：状态库 —— 按 (seg_id, track_id) 维护最新状态与 freshness。

语义（docs/DATA_CONTRACT.md §4）：
- state_age_ms = 当前时刻 − 观测时刻（monotonic 毫秒）；
- stale = state_age_ms > stale_after_ms（默认 500ms，参数化）；
- 契约不变量 I-3：stale 状态禁止进入展示与解说（消费方 snapshot 过滤）；
- 契约不变量 I-4：track 只在 segment 命名空间内有效（键含 seg_id）。
"""
from __future__ import annotations

import threading
import time
from typing import List, Optional


class StateStore:
    """线程安全的最新状态存储（展示层/Agent 查询的实时快照源）。"""

    def __init__(self, stale_after_ms: float = 500.0):
        self.stale_after_ms = float(stale_after_ms)
        self._states = {}  # (seg_id, track_id) -> dict
        self._lock = threading.Lock()

    def update(self, seg_id: int, track_id: int, *, bbox, conf,
               kpts17=None, frame: int = -1, t: Optional[float] = None,
               obs_ms: Optional[float] = None) -> None:
        rec = {
            "seg_id": seg_id,
            "id": track_id,
            "bbox": bbox,
            "conf": conf,
            "kpts17": kpts17,
            "frame": frame,
            "t": t,
            "obs_ms": obs_ms if obs_ms is not None else time.monotonic() * 1000.0,
        }
        with self._lock:
            self._states[(seg_id, track_id)] = rec

    def snapshot(self, now_ms: Optional[float] = None,
                 seg_id: Optional[int] = None,
                 include_stale: bool = True) -> List[dict]:
        """当前状态快照；stale 状态默认保留并打标（I-3 由调用方过滤）。"""
        now = time.monotonic() * 1000.0 if now_ms is None else now_ms
        out: List[dict] = []
        with self._lock:
            for (seg, tid), s in self._states.items():
                if seg_id is not None and seg != seg_id:
                    continue
                age = max(0.0, now - s["obs_ms"])
                item = dict(s)
                item["state_age_ms"] = int(age)
                item["stale"] = age > self.stale_after_ms
                if not include_stale and item["stale"]:
                    continue
                out.append(item)
        out.sort(key=lambda x: (x["seg_id"], x["id"]))
        return out

    def reset_segment(self, seg_id: int) -> int:
        """NFR-3：转场时清空该 segment 全部状态（track 命名空间切换）。"""
        with self._lock:
            keys = [k for k in self._states if k[0] == seg_id]
            for k in keys:
                del self._states[k]
            return len(keys)

    def gc(self, max_age_ms: float = 5000.0,
           now_ms: Optional[float] = None) -> int:
        """回收长期未更新的僵尸状态（segment 切换后的残余等）。"""
        now = time.monotonic() * 1000.0 if now_ms is None else now_ms
        with self._lock:
            keys = [k for k, s in self._states.items()
                    if now - s["obs_ms"] > max_age_ms]
            for k in keys:
                del self._states[k]
            return len(keys)

    def __len__(self) -> int:
        with self._lock:
            return len(self._states)
