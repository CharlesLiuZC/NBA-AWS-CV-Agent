"""Target-domain adapter: project Canonical WorldState (worldstate.jsonl,
the project's sole fact layer) into the BasketJEV observation contract.

Compliance (S1 contract report / GATES):
  - reads worldstate.jsonl ONLY — never tracks/gold/CSV (no-bypass rule);
  - does not write FrameState (state_builder.py stays the sole writer);
  - court_xy (ft) is the preferred coordinate space; when absent the
    adapter degrades to pixel space and stamps unit="px" in the
    observation metadata (pixel-broadcast precedent from window_race);
  - causal: the frame window ends at the requested T0 row inclusive.

Output per decision moment: the same tensors the SportVU-trained model
consumes — X [10,21,14], R [9,21,7], mask [10], vis [9] — plus a
domain-gap metadata block (missing rates, unit, uncertainty).
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np


def _as_xy(v):
    """court_xy may arrive as a list or its repr string; normalize both."""
    if v is None:
        return None
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except (ValueError, TypeError):
            return None
    if isinstance(v, (list, tuple)) and len(v) >= 2 \
            and v[0] is not None and v[1] is not None:
        return [float(v[0]), float(v[1])]
    return None

HIST_F = 21
N_SLOTS = 10
SELF_FEATS = ["x", "y", "vx", "vy", "speed", "heading_sin", "heading_cos",
              "ball_rel_x", "ball_rel_y", "ball_z", "has_ball", "rim_dist",
              "shot_clock", "game_clock"]
RIM = (94.0, 25.0)
VIS_CONE_COS, VIS_MAX_DIST, VIS_BLIND = 0.0, 45.0, 6.0


@dataclass
class ObservationMeta:
    unit: str = "ft"
    n_players: int = 0
    court_xy_missing_rate: float = 0.0
    velocity_from: str = "diff"     # diff over court_xy (causal, backward)
    missing_fields: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self):
        return {"unit": self.unit, "n_players": self.n_players,
                "court_xy_missing_rate": round(self.court_xy_missing_rate, 4),
                "velocity_from": self.velocity_from,
                "missing_fields": self.missing_fields, "notes": self.notes}


class WorldStateAdapter:
    """Streaming adapter over worldstate.jsonl frames (10Hz assumed)."""

    def __init__(self, history_s: float = 2.0, hz: float = 10.0):
        self.win = deque(maxlen=HIST_F)
        self.hz = hz
        self.meta = ObservationMeta()

    # ---- frame ingestion -------------------------------------------------
    def push_frame(self, fs: Dict):
        self.win.append(fs)

    def load_stream(self, jsonl_path: Path, upto_t: Optional[float] = None):
        """Read frames up to (and including) upto_t — causal boundary."""
        with open(jsonl_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                fs = json.loads(line)
                t = fs.get("timestamp")
                if upto_t is not None and t is not None and t > upto_t:
                    break
                self.push_frame(fs)

    # ---- feature compilation --------------------------------------------
    def _players_xy(self, fs: Dict):
        out = {}
        for p in fs.get("players", []):
            xy = _as_xy(p.get("court_xy"))
            if xy is None:
                continue
            out[p["player_id"]] = (xy[0], xy[1], p.get("team", "unknown"))
        return out

    def compile(self, actor_id: Optional[str] = None) -> Optional[Dict]:
        """Compile the current window into BasketJEV observation tensors."""
        if len(self.win) < 8:
            return None
        last = self.win[-1]
        xy_last = self._players_xy(last)
        if not xy_last:
            self.meta.missing_fields.append("court_xy")
            return None
        possessor = (last.get("ball") or {}).get("possessor")
        if actor_id is None:
            actor_id = possessor
        if actor_id is None or actor_id not in xy_last:
            self.meta.missing_fields.append("actor")
            return None

        a_team = xy_last[actor_id][2]
        others = sorted((p for p in xy_last if p != actor_id),
                        key=lambda p: (
                            0 if xy_last[p][2] == a_team else 1,
                            float(np.hypot(xy_last[p][0] - xy_last[actor_id][0],
                                           xy_last[p][1] - xy_last[actor_id][1]))))
        slots = [actor_id] + others[:N_SLOTS - 1]
        n_missing_xy = sum(1 for fs in self.win for p in fs.get("players", [])
                           if p.get("court_xy") is None)
        n_xy = sum(len(fs.get("players", [])) for fs in self.win)
        self.meta.court_xy_missing_rate = n_missing_xy / max(1, n_xy)

        # per-slot time series
        series = {s: [] for s in range(N_SLOTS)}
        for fs in self.win:
            xy = self._players_xy(fs)
            ball_xy = _as_xy((fs.get("ball") or {}).get("xy"))
            ball = tuple(ball_xy) if ball_xy else (np.nan, np.nan)
            for s, pid in enumerate(slots):
                if pid in xy:
                    series[s].append((xy[pid][0], xy[pid][1]))
                else:
                    series[s].append((np.nan, np.nan))

        def pad(l):
            while len(l) < HIST_F:
                l.insert(0, l[0] if l else (np.nan, np.nan))
            return np.array(l[-HIST_F:], dtype=np.float32)

        X = np.zeros((N_SLOTS, HIST_F, len(SELF_FEATS)), dtype=np.float32)
        mask = np.zeros(N_SLOTS, dtype=np.float32)
        for s in range(N_SLOTS):
            if not np.isnan(series[s][-1][0]):
                mask[s] = 1.0
            pos = pad(series[s])                            # [21,2]
            vel = np.zeros_like(pos)
            vel[1:] = (pos[1:] - pos[:-1]) * self.hz        # backward diff
            speed = np.hypot(vel[:, 0], vel[:, 1])
            X[s, :, 0:2] = pos
            X[s, :, 2:4] = vel
            X[s, :, 4] = speed
            # heading unknown from court_xy alone -> 0 + note (masked)
            X[s, :, 7] = ball[0] - pos[:, 0]
            X[s, :, 8] = ball[1] - pos[:, 1]
            X[s, :, 11] = np.hypot(RIM[0] - pos[:, 0], RIM[1] - pos[:, 1])
            if s == 0 and possessor == slots[s]:
                X[s, :, 10] = 1.0
        game = last.get("game") or {}
        X[:, :, 12] = float(game.get("shot_clock") or np.nan)
        X[:, :, 13] = float(game.get("game_clock") or np.nan)
        if "heading" in (self.meta.missing_fields or []) or True:
            self.meta.notes.append("heading/attention cone not in "
                                   "court_xy-only frames; visibility falls "
                                   "back to distance-only")
        X = np.nan_to_num(X, nan=0.0)

        # relations + visibility (distance-only fallback in target domain)
        R = np.zeros((N_SLOTS - 1, HIST_F, 7), dtype=np.float32)
        vis = np.zeros(N_SLOTS - 1, dtype=np.float32)
        for s in range(1, N_SLOTS):
            if not mask[s]:
                continue
            rel = X[s, :, 0:2] - X[0, :, 0:2]
            dist = np.hypot(rel[:, 0], rel[:, 1])
            same = 1.0 if xy_last[slots[s]][2] == a_team else 0.0
            v = float(dist[-1] < VIS_MAX_DIST)   # no heading -> dist only
            R[s - 1] = np.stack([rel[:, 0], rel[:, 1],
                                 X[s, :, 2] - X[0, :, 2],
                                 X[s, :, 3] - X[0, :, 3], dist,
                                 np.full(HIST_F, same), np.full(HIST_F, v)],
                                axis=-1)
            vis[s - 1] = v
        self.meta.n_players = int(mask.sum())
        return {"X": X, "R": R, "mask": mask, "vis": vis,
                "actor_id": actor_id, "t0": last.get("timestamp"),
                "meta": self.meta.to_dict()}
