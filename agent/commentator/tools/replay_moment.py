# -*- coding: utf-8 -*-
"""replay_moment — 取某时刻的比赛切片：比分时钟 + 窗口事件 + 球员位置摘要。"""
import json

from ..compat import tool

from . import _bus


@tool
def replay_moment(t: float, window: float = 6.0) -> str:
    """回放某时刻的比赛切片，用于解说前掌握局势。

    Args:
        t: 中心时间（秒，源视频时间轴）
        window: 前后窗口半径（秒，默认6）
    """
    t0, t1 = max(0.0, t - window), t + window
    evs = _bus.events_in_window(t0, t1)
    return json.dumps({
        "t": t,
        "game_state": _bus.game_state(),
        "events_in_window": [{k: e.get(k) for k in ("id", "type", "t", "actors", "zone", "narrate")} for e in evs],
        "players_near_t": _bus.players_near(t),
        "metrics": _bus.metrics(),
    }, ensure_ascii=False)
