# -*- coding: utf-8 -*-
"""query_events — 按类型/时间窗过滤语义事件（与 AgentCore Gateway MCP 同名同参）。"""
import json

from ..compat import tool

from . import _bus


@tool
def query_events(event_types: str = "", t0: float = 0.0, t1: float = 1e9) -> str:
    """查询比赛语义事件流。按类型与时间窗过滤 Annotation 总线的 events 数组。

    Args:
        event_types: 逗号分隔的事件类型过滤，空=全部。可选: shot,make,miss,possession_change,on_ball_screen,off_ball_screen,handoff,cut,post_up,crowd_peak
        t0: 起始时间（秒，含）
        t1: 结束时间（秒，含）
    """
    types = [s.strip() for s in event_types.split(",") if s.strip()]
    picked = []
    for ev in _bus.events():
        if types and ev.get("type") not in types:
            continue
        t = _bus.ev_time(ev)
        if not (t0 <= t <= t1):
            continue
        picked.append({k: ev.get(k) for k in ("id", "type", "t", "actors", "zone", "conf", "narrate")})
    return json.dumps({"count": len(picked), "events": picked}, ensure_ascii=False)
