# -*- coding: utf-8 -*-
"""wsio — sonnet_viz 窗口数据读取。

从 fullgame-zchhf 的 L1 tracks_normalized.jsonl 读取指定时间窗的逐帧记录。
pose 渲染消费 L1 全量 17 关键点(worldstate_v1 已降采样到 5 点, 不足以画全身骨骼);
不产出任何比赛语义, 不违反 state_builder 唯一 writer 原则。
"""
from __future__ import annotations

import json
from pathlib import Path

DEFAULT_TRACKS = Path("artifacts/runs/fullgame-zchhf/tracks_normalized.jsonl")
VIDEO = Path("videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4")
FPS = 25.0


def load_window(tracks_path: Path, t0: float, t1: float, pad: float = 1.6) -> list[dict]:
    """读取 [t0-pad, t1] 内的帧记录, 按 t 升序返回原始 dict 列表。"""
    lo, hi = t0 - pad, t1
    rows = []
    with open(tracks_path, encoding="utf-8") as f:
        for line in f:
            i = line.find('"t": ')
            if i < 0:
                continue
            t = float(line[i + 5: line.find(",", i)])
            if t < lo:
                continue
            if t > hi:
                break
            rows.append(json.loads(line))
    rows.sort(key=lambda r: r["t"])
    return rows


def nearest(rows: list[dict], t: float, tol: float = 0.08) -> dict | None:
    """二分找最近时刻的帧记录。"""
    lo, hi = 0, len(rows) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if rows[mid]["t"] < t:
            lo = mid + 1
        else:
            hi = mid
    for cand in (rows[lo], rows[lo - 1]) if lo > 0 else (rows[lo],):
        if abs(cand["t"] - t) <= tol:
            return cand
    return None


def history(rows: list[dict], tid: int, t: float, seconds: float = 1.2) -> list[tuple[float, float, float]]:
    """某 track 在 [t-seconds, t] 的 (t, cx, cy) 轨迹, 用于拖尾。"""
    out = []
    for r in rows:
        if r["t"] > t:
            break
        if t - r["t"] > seconds:
            continue
        for p in r.get("players", []):
            if p["id"] == tid and p.get("conf", 0) >= 0.35:
                b = p["bbox"]
                out.append((r["t"], (b[0] + b[2]) / 2, (b[3])))
    return out


def frame_index(t: float) -> int:
    return int(round(t * FPS))
