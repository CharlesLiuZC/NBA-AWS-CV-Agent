# -*- coding: utf-8 -*-
"""Annotation JSON 总线加载与访问（DATA_CONTRACT.md 同构）。"""
import json
from functools import lru_cache

from .. import settings


@lru_cache(maxsize=8)
def load_bus(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def bus():
    return load_bus(settings.ANNOT_BUS)


def events():
    return bus().get("events", [])


def game_state():
    return bus().get("game_state", {})


def metrics():
    return bus().get("metrics", {})


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def ev_time(ev) -> float:
    t = ev.get("t")
    if isinstance(t, (list, tuple)) and t:
        return _num(t[0]) or 0.0
    return _num(t) or 0.0


def events_in_window(t0: float, t1: float):
    return [e for e in events() if t0 <= ev_time(e) <= t1]


def players_near(t: float, tol: float = 1.0, limit: int = 10):
    """tracks 里最接近 t 的帧的球员位置摘要（球场坐标系优先）。"""
    out = []
    for tr in bus().get("tracks", []):
        if abs(_num(tr.get("t")) - t) <= tol:
            for p in tr.get("players", []):
                pos = p.get("court") or p.get("bbox")
                out.append({"id": p.get("id"), "pos": pos, "conf": p.get("conf")})
            if len(out) >= limit:
                break
    return out[:limit]
