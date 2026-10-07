"""Weak/silver label mining on canonical games: Shoot / Pass / Drive / Hold.

Label source tiers (audit trail per event):
  silver — two independent signals agree (ball trajectory + possession logic)
  weak   — single heuristic signal

Definitions (label window = (T0, T0+1.0s] unless noted):
  Pass   : possessor A -> B, same team, with ball leaving A's control radius
           then arriving at B. target_player recorded.
  Shoot  : ball z launches from low (<2.5ft), gains >=4.5ft within 0.5s while
           horizontal speed >= 12 ft/s; silver if the ball later comes within
           6ft of either rim (attempt geometry) within 1.5s.
  Drive  : holder keeps control, rim_dist drops >= 4ft within (T0, T0+1.5s],
           speed >= 9 ft/s in that stretch, and no pass/shot fires first.
  Hold   : still in control at T0+1.0s with none of the above.

PBP alignment (for Gold/Eval upgrade) is out of scope here; it happens in
tools/label_review once PBP is joined.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np
import pandas as pd

ACTION_NAMES = ["shoot", "pass", "drive", "hold"]

SHOOT_Z_LAUNCH_MAX = 2.5      # ball z at launch must be below this
SHOOT_Z_GAIN_MIN = 4.5        # ft gained within 0.5s
SHOOT_XY_SPEED_MIN = 12.0     # ft/s horizontal
SHOOT_RIM_SILVER = 6.0        # ft to either rim => silver evidence
DRIVE_RIM_DROP_MIN = 4.0      # ft
DRIVE_SPEED_MIN = 9.0         # ft/s
DRIVE_WINDOW_S = 1.5
LABEL_WINDOW_S = 1.0


@dataclass
class GameEvent:
    moment_idx: int
    t: float
    action: str                  # shoot | pass | drive
    actor_id: int
    team_id: float
    target_id: Optional[int] = None
    tier: str = "weak"           # weak | silver
    evidence: dict = field(default_factory=dict)


def _frame_index(g: pd.DataFrame) -> pd.DataFrame:
    """Per-moment frame table with possessor + ball state."""
    f = (g[["moment_idx", "t", "period", "game_clock_remain", "shot_clock",
            "ball_x", "ball_y", "ball_z", "possessor_id", "possessor_team"]]
         .drop_duplicates("moment_idx").sort_values("moment_idx").reset_index(drop=True))
    return f


def detect_events(g: pd.DataFrame, dt: float = 0.1) -> List[GameEvent]:
    f = _frame_index(g)
    n = len(f)
    if n < 30:
        return []
    events: List[GameEvent] = []

    t = f["t"].to_numpy()
    bz = f["ball_z"].to_numpy()
    bx, by = f["ball_x"].to_numpy(), f["ball_y"].to_numpy()
    poss = f["possessor_id"].to_numpy()

    p2team = (g.drop_duplicates("player_id").set_index("player_id")["team_id"])

    # ---- Pass: same-team possession handoff across the ball-flight gap ----
    # The holder reads NaN while the ball is in flight (and on dribble
    # push-offs), so a pass never appears as adjacent-frame a->b; we track
    # the last controlled holder and close the transfer when control
    # re-appears on a different same-team player within 2s.
    MAX_FLIGHT_FRAMES = int(2.0 / dt)
    last_holder: Optional[int] = None
    last_hold_i = -1
    for i in range(n):
        b = poss[i]
        if np.isnan(b):
            continue
        if last_holder is not None and b != last_holder \
                and (i - last_hold_i) <= MAX_FLIGHT_FRAMES:
            ta = p2team.get(last_holder)
            tb = p2team.get(b)
            if not (pd.isna(ta) or pd.isna(tb)) and ta == tb:
                zmid = bz[max(0, last_hold_i - 1):i + 2]
                tier = "silver" if (np.nanmax(zmid) < 8.0) else "weak"
                events.append(GameEvent(
                    moment_idx=int(f["moment_idx"].iloc[i]), t=float(t[i]),
                    action="pass", actor_id=int(last_holder), team_id=float(ta),
                    target_id=int(b), tier=tier,
                    evidence={"flight_frames": i - last_hold_i,
                              "z_max_window": float(np.nanmax(zmid))}))
        last_holder = int(b)
        last_hold_i = i

    # ---- Shoot: ball launch geometry ----
    dz = np.gradient(np.nan_to_num(bz), dt)
    bxv = np.gradient(np.nan_to_num(bx), dt)
    byv = np.gradient(np.nan_to_num(by), dt)
    hspeed = np.hypot(bxv, byv)
    actor_rows = (g[g["has_ball"] == 1].drop_duplicates("moment_idx")
                  .set_index("moment_idx")[["rim_dist", "speed"]])
    i = 1
    while i < n - 5:
        if (bz[i] < SHOOT_Z_LAUNCH_MAX and bz[i] >= bz[i - 1]
                and np.nanmax(bz[i:i + 6]) - bz[i] >= SHOOT_Z_GAIN_MIN
                and np.nanmax(hspeed[i:i + 6]) >= SHOOT_XY_SPEED_MIN):
            j = min(n - 1, i + 15)
            d_rim = np.hypot(94.0 - bx[i:j + 1], 25.0 - by[i:j + 1])
            d_rim2 = np.hypot(0.0 - bx[i:j + 1], 25.0 - by[i:j + 1])
            near_rim = min(np.nanmin(d_rim), np.nanmin(d_rim2)) <= SHOOT_RIM_SILVER
            holder = poss[i - 1]
            if np.isnan(holder):
                i += 1
                continue
            team = p2team.get(holder)
            events.append(GameEvent(
                moment_idx=int(f["moment_idx"].iloc[i]), t=float(t[i]),
                action="shoot", actor_id=int(holder),
                team_id=float(team) if not pd.isna(team) else -1.0,
                tier="silver" if near_rim else "weak",
                evidence={"z_gain": float(np.nanmax(bz[i:i + 6]) - bz[i]),
                          "min_rim_dist": float(min(np.nanmin(d_rim), np.nanmin(d_rim2)))}))
            i += 15  # skip past the flight
        i += 1

    # ---- Drive ----
    # walk frames; for holder stretches evaluate future window
    i = 0
    ev_frames = {e.moment_idx for e in events}
    while i < n - int(DRIVE_WINDOW_S / dt):
        holder = poss[i]
        if np.isnan(holder) or f["moment_idx"].iloc[i] in ev_frames:
            i += 1
            continue
        j = i + int(DRIVE_WINDOW_S / dt)
        stretch = poss[i:j + 1]
        if not np.all(stretch == holder):
            i += 1
            continue
        mids = f["moment_idx"].iloc[i:j + 1]
        if not all(m in actor_rows.index for m in mids):
            i += 1
            continue
        rim0 = float(actor_rows.loc[mids.iloc[0], "rim_dist"])
        rim1 = float(actor_rows.loc[mids.iloc[-1], "rim_dist"])
        spd = float(actor_rows.loc[mids, "speed"].max())
        if (rim0 - rim1) >= DRIVE_RIM_DROP_MIN and spd >= DRIVE_SPEED_MIN:
            # drive only if no pass/shoot tagged within this stretch
            if not any(e.action in ("pass", "shoot") and 0 <=
                       (e.moment_idx - mids.iloc[0]) <= len(mids) - 1 for e in events):
                team = p2team.get(holder)
                events.append(GameEvent(
                    moment_idx=int(mids.iloc[0]), t=float(t[i]),
                    action="drive", actor_id=int(holder),
                    team_id=float(team) if not pd.isna(team) else -1.0,
                    tier="weak",
                    evidence={"rim_drop": rim0 - rim1, "max_speed": spd}))
                i = j
                continue
        i += 1

    events.sort(key=lambda e: e.moment_idx)
    return events


def label_possessions(g: pd.DataFrame) -> pd.DataFrame:
    """Convenience: events -> DataFrame with label_tier/label columns."""
    ev = detect_events(g)
    rows = [{
        "moment_idx": e.moment_idx, "t": e.t, "action": e.action,
        "actor_id": e.actor_id, "team_id": e.team_id,
        "target_id": e.target_id, "label_tier": e.tier,
        "evidence": e.evidence,
    } for e in ev]
    return pd.DataFrame(rows, columns=["moment_idx", "t", "action", "actor_id",
                                       "team_id", "target_id", "label_tier",
                                       "evidence"])
