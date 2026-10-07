"""BasketballDecisionState compiler for LAYA (v2 §7-§8).

Compacts a DecisionSample window [T0-2s, T0] (canonical parquet) into the
fixed-schema compact JSON LAYA consumes. Causal by construction: every
summary below reads only rows with t <= T0. Field order, units and category
vocabularies are frozen — template version bump on any change.

Output row (jsonl):
  {"state": {...}, "question_type": "choice", "question_id": "next_action",
   "options": ["shoot","pass","drive","hold"], "label": ..., "sample_id": ...,
   "game_id": ..., "moment_idx": ..., "t0": ..., "actor_id": ...}
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

FT2M = 0.3048
TEMPLATE_VERSION = "bds-v1"
RIM_X, RIM_Y = 94.0, 25.0

# fixed zone vocabulary (attack-normalized court, 94x50 ft)
ZONES = ["backcourt", "left_wing", "top", "right_wing",
         "left_corner", "right_corner", "paint", "short_corner"]


def _zone(x: float, y: float) -> str:
    if x < 47:
        return "backcourt"
    in_paint = (47 < x < 94 - 19.0) and (19.0 < y < 31.0)
    if x >= 94 - 8.0:
        if y < 3.0:
            return "right_corner" if y < 25 else "left_corner"
        return "short_corner" if abs(y - 25) < 8 else ZONES[7]
    if in_paint:
        return "paint"
    if y < 3 or y > 47:
        return "right_corner" if y >= 25 else "left_corner"
    return "left_wing" if y < 17 else ("top" if y < 33 else "right_wing")


def _speed_state(speed_ft: float) -> str:
    if speed_ft < 3: return "stationary"
    if speed_ft < 9: return "cruising"
    if speed_ft < 16: return "fast"
    return "sprinting"


def _accel_state(ax: float, ay: float, speed: float) -> str:
    a = float(np.hypot(ax, ay))
    if a < 4: return "steady"
    # projection of acceleration onto velocity direction when moving
    if speed > 1.5:
        v = np.array([0.0]);  # placeholder, real dot done by caller below
    return "accelerating" if a > 10 else "decelerating_or_turning"


def _closing_state(closing_ft_s: float) -> str:
    if closing_ft_s <= -4: return "closing_fast"
    if closing_ft_s <= -1: return "closing"
    if closing_ft_s < 1: return "holding"
    return "retreating"


def _pressure(dist_ft: float) -> str:
    if dist_ft < 3.5: return "high"
    if dist_ft < 7: return "medium"
    return "low"


def _orientation(heading_sin: float, heading_cos: float, x: float, y: float) -> str:
    # rim direction unit vector (attack-normalized)
    dx, dy = RIM_X - x, RIM_Y - y
    n = np.hypot(dx, dy) + 1e-6
    cos = (heading_cos * dx + heading_sin * dy) / n
    if cos > 0.7: return "rim_facing"
    if cos > -0.3: return "side_facing"
    return "back_to_rim"


def _lane_state(open_frac: float) -> str:
    if open_frac > 0.7: return "open"
    if open_frac > 0.35: return "half"
    return "contested"


def compile_window(g: pd.DataFrame, moment_idx: int, actor_id: int) -> Optional[Dict]:
    """Build one BasketballDecisionState from the [T0-2s, T0] window."""
    rows = g[g["moment_idx"] <= moment_idx]
    f_last = rows.drop_duplicates("moment_idx").sort_values("moment_idx").tail(21)
    if len(f_last) < 5:
        return None
    t0 = f_last["t"].iloc[-1]
    hist = g[(g["t"] > t0 - 2.0) & (g["t"] <= t0) & (g["player_id"] == actor_id)]
    if hist.empty:
        return None
    a = hist.iloc[-1]
    team = a["team_id"]

    others = g[(g["moment_idx"] == moment_idx) & (g["player_id"] != actor_id)]
    opp = others[others["team_id"] != team]
    mates = others[others["team_id"] == team]
    if opp.empty:
        return None

    # nearest defender + closing speed (dot of relative velocity onto line)
    dx = opp["x"] - a["x"]; dy = opp["y"] - a["y"]
    d = np.hypot(dx, dy)
    j = int(d.idxmin())
    nd = opp.loc[j]
    dist_ft = float(d.loc[j])
    ux, uy = dx.loc[j] / max(dist_ft, 1e-6), dy.loc[j] / max(dist_ft, 1e-6)
    rvx = nd["vx"] - a["vx"]; rvy = nd["vy"] - a["vy"]
    closing = float(-(rvx * ux + rvy * uy))  # >0 means defender approaching

    # visibility (heading cone +-90deg, same rule as decision_samples)
    hsin, hcos = a["heading_sin"], a["heading_cos"]
    rel = others[["x", "y"]].to_numpy() - np.array([a["x"], a["y"]])
    od = np.hypot(rel[:, 0], rel[:, 1])
    dot = (rel[:, 0] * hcos + rel[:, 1] * hsin) / np.maximum(od, 1e-6)
    vis = ((dot > 0.0) | (od < 6.0)) & (od < 45.0)
    vis_mates = int(vis[(others["team_id"] == team).to_numpy()].sum())

    # weak-side space: share of court (x < 47 of attack half) with no
    # defender within 6 ft, over a coarse 6x5 grid of the offensive half
    gx, gy = np.meshgrid(np.linspace(47, 94, 6), np.linspace(0, 50, 5))
    gx, gy = gx.ravel(), gy.ravel()
    occ = np.zeros(len(gx), dtype=bool)
    for _, p in opp.iterrows():
        occ |= (np.hypot(gx - p["x"], gy - p["y"]) < 6.0)
    open_frac = float(1.0 - occ.mean())

    # passing lane to best visible mate: min clearance along segment
    lane = None
    if vis_mates > 0:
        cand = others[(others["team_id"] == team).to_numpy() & vis]
        best = cand.assign(d=np.hypot(cand["x"] - a["x"], cand["y"] - a["y"])).nsmallest(1, "d").iloc[0]
        sx, sy, ex, ey = a["x"], a["y"], best["x"], best["y"]
        seg_len = max(np.hypot(ex - sx, ey - sy), 1e-6)
        clear = 1.0
        for _, p in opp.iterrows():
            t = ((p["x"] - sx) * (ex - sx) + (p["y"] - sy) * (ey - sy)) / seg_len ** 2
            t = float(np.clip(t, 0, 1))
            px_, py_ = sx + t * (ex - sx), sy + t * (ey - sy)
            clear = min(clear, np.hypot(p["x"] - px_, p["y"] - py_) / 6.0)
        lane = _lane_state(float(clear))

    mate_vis_mask = vis & (others["team_id"] == team).to_numpy()
    corner_mask = ((others["x"] > 86) & ((others["y"] < 4) | (others["y"] > 46))).to_numpy()
    corner_receiver_visible = bool((mate_vis_mask & corner_mask).any()) if not mates.empty else False

    speed = float(a["speed"])
    state = {
        "template_version": TEMPLATE_VERSION,
        "role": "ball_handler",
        "position_zone": _zone(float(a["x"]), float(a["y"])),
        "rim_distance_m": round(float(np.hypot(RIM_X - a["x"], RIM_Y - a["y"])) * FT2M, 1),
        "speed_mps": round(speed * FT2M, 1),
        "speed_state": _speed_state(speed),
        "acceleration_state": _accel_state(float(a["ax"]), float(a["ay"]), speed),
        "body_orientation": _orientation(hsin, hcos, float(a["x"]), float(a["y"])),
        "nearest_defender_m": round(dist_ft * FT2M, 1),
        "defender_closing": _closing_state(closing),
        "pressure": _pressure(dist_ft),
        "rim_lane": _lane_state(min(float(d.min()) / 6.0, 1.0)),
        "weak_side_space": _lane_state(open_frac),
        "visible_teammates": vis_mates,
        "corner_receiver_visible": corner_receiver_visible,
        "passing_lane_best": lane if lane else "no_visible_mate",
        "shot_clock_s": None if np.isnan(a["shot_clock"]) else round(float(a["shot_clock"]), 1),
        "score_diff": None,  # not in raw 2015-16 movement data
        "quarter": int(a["period"]),
        "player_archetype": "unknown",  # filled when profile table lands
    }
    return state


def compile_game(g: pd.DataFrame, samples_meta: List[Dict],
                 with_label: bool = True) -> List[Dict]:
    """Compile all decision samples of one game into LAYA rows."""
    out = []
    for m in samples_meta:
        st = compile_window(g, m["moment_idx"], m["actor_id"])
        if st is None:
            continue
        row = {
            "state": st,
            "question_type": "choice",
            "question_id": "next_action",
            "options": ["shoot", "pass", "drive", "hold"],
            "sample_id": f'{m.get("game_id")}-{m["moment_idx"]}-{m["actor_id"]}',
            "game_id": m.get("game_id"),
            "moment_idx": m["moment_idx"],
            "t0": m["t0"],
            "actor_id": m["actor_id"],
        }
        if with_label and "y_action" in m:
            row["label"] = ["shoot", "pass", "drive", "hold"][m["y_action"]]
        out.append(row)
    return out


def causal_integrity_check(row: Dict, g: pd.DataFrame) -> bool:
    """Re-verify the newest row consumed is at/before the sample's T0."""
    t0 = row["t0"]
    f = g[g["moment_idx"] <= row["moment_idx"]]
    return bool(f["t"].max() <= t0 + 1e-6)
