# -*- coding: utf-8 -*-
"""Gate 0-7 benchmark 指标：观测重心 = state age p50/p95 与队列行为（不是裸 mAP/FPS）。

依据 docs/TECH_STACK.md §10（v3.0 复核 §4 写死）：检测只占帧预算的小头，
真正的瓶颈在解码/标定/队列；因此本收集器以：
  1) capture→commit 时延分布（= 最新状态的 state age）
  2) 队列丢弃数 / 高水位 / 推入弹出速率
为核心指标；effective_analysis_fps 仅作参考。
"""
from __future__ import annotations

from typing import List, Optional


def pct(values: List[float], q: float) -> Optional[float]:
    """最近邻法百分位（空列表返回 None）。"""
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round(q / 100.0 * (len(s) - 1)))))
    return s[idx]


def _dist(values: List[float]) -> dict:
    if not values:
        return {"p50": None, "p95": None, "max": None, "mean": None}
    return {
        "p50": round(pct(values, 50), 1),
        "p95": round(pct(values, 95), 1),
        "max": round(max(values), 1),
        "mean": round(sum(values) / len(values), 1),
    }


class MetricsCollector:
    def __init__(self) -> None:
        self.capture_to_commit_ms: List[float] = []   # ← state age（核心）
        self.perceive_ms: List[float] = []            # 检测+跟踪单帧耗时
        self.players_per_frame: List[int] = []
        self.frames_processed = 0
        self.cut_ts: List[float] = []

    def record_frame(self, frame: int, t: float, age_ms: float,
                     perceive_ms: float, n_players: int, cut: bool) -> None:
        self.frames_processed += 1
        self.capture_to_commit_ms.append(float(age_ms))
        self.perceive_ms.append(float(perceive_ms))
        self.players_per_frame.append(int(n_players))
        if cut:
            self.cut_ts.append(round(float(t), 3))

    def summary(self, elapsed_s: float, queue_stats: Optional[dict] = None) -> dict:
        n = self.frames_processed
        return {
            "frames_processed": n,
            "players_per_frame_mean": round(sum(self.players_per_frame) / n, 1) if n else 0.0,
            "capture_to_commit_ms": _dist(self.capture_to_commit_ms),   # ← 核心指标
            "perceive_ms": _dist(self.perceive_ms),
            "scene_cuts": len(self.cut_ts),
            "scene_cut_ts": self.cut_ts[:20],
            "effective_analysis_fps": round(n / elapsed_s, 1) if elapsed_s > 0 else None,
            "wall_elapsed_s": round(elapsed_s, 1),
            "queue": queue_stats or {},
        }
