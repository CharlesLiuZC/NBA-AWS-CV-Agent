"""Canonicalize: 25Hz long table -> 10Hz training table with causal physics.

All derived kinematics (velocity, acceleration, heading) use backward
differences only — no future smoothing anywhere in the feature path.

Also computes:
  - possession chain: nearest-player-to-ball control with hysteresis
  - attack direction per (period, possession team): inferred from which
    half-court the offense occupies; normalized so the offense always
    attacks toward x=94 (the canonical rim).
  - score_diff is not in raw 2015-16 movement data; left NaN (masked).

Output wide-ish per-frame table (one row per player-frame) + possession table.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .sportvu import CANONICAL_COLUMNS, GameQuality, parse_game_json

TARGET_HZ = 10.0
SOURCE_HZ = 25.0
STEP_S = 1.0 / TARGET_HZ
CONTROL_DIST_FT = 2.5          # ball within this distance -> controlled
CONTROL_RELEASE_FT = 4.0       # hysteresis: lose control only beyond this
RIM_X = 94.0
RIM_Y = 25.0
COURT_LEN = 94.0

# columns added by canonicalization
DERIVED = [
    "vx", "vy", "ax", "ay", "speed", "heading_sin", "heading_cos",
    "possessor_id", "has_ball", "attack_x_flip",
    "x_norm", "y_norm",  # after attack-direction normalization, feet still
    "ball_rel_x", "ball_rel_y", "rim_dist",
]


def resample_10hz(df: pd.DataFrame) -> pd.DataFrame:
    """Resample 25Hz player-frame table to 10Hz on a per-game uniform grid.

    Nearest-moment selection (no interpolation across time), preserving the
    causal property: each output frame only uses the nearest raw moment at or
    before the target timestamp.
    """
    df = df.sort_values(["moment_idx", "player_id"]).reset_index(drop=True)
    moments = df[["moment_idx", "t"]].drop_duplicates("moment_idx").sort_values("moment_idx")
    t_vals = moments["t"].to_numpy()
    m_ids = moments["moment_idx"].to_numpy()
    t0, t1 = t_vals[0], t_vals[-1]
    grid_t = np.arange(t0, t1, STEP_S)
    # right-indexed searchsorted: latest raw moment with t <= grid_t
    idx = np.searchsorted(t_vals, grid_t, side="right") - 1
    idx = np.clip(idx, 0, len(t_vals) - 1)
    keep = set(m_ids[idx].tolist())
    out = df[df["moment_idx"].isin(keep)].copy()
    # de-duplicate if two grid points map to same moment (low-rate segments)
    out["_grid"] = np.searchsorted(grid_t, out["t"].to_numpy(), side="right") - 1
    out = (out[out["_grid"] >= 0]
           .drop_duplicates(["_grid", "player_id"])
           .drop(columns="_grid"))
    return out


def causal_kinematics(g: pd.DataFrame) -> pd.DataFrame:
    """Backward-difference velocity/acceleration/heading per player."""
    g = g.sort_values(["player_id", "t"]).copy()
    dt = g.groupby("player_id")["t"].diff()
    for c in ("x", "y"):
        d = g.groupby("player_id")[c].diff()
        g[f"v{c}"] = d / dt
    for c in ("x", "y"):
        g[f"a{c}"] = g.groupby("player_id")[f"v{c}"].diff() / dt
    # fix absurd spikes (tracking noise): clip to physically plausible bounds
    vmax, amax = 35.0, 80.0  # ft/s, ft/s^2 -- generous NBA upper bounds
    g[["vx", "vy"]] = g[["vx", "vy"]].clip(-vmax, vmax).fillna(0.0)
    g[["ax", "ay"]] = g[["ax", "ay"]].clip(-amax, amax).fillna(0.0)
    g["speed"] = np.hypot(g["vx"], g["vy"])
    # heading from velocity when moving, else from previous heading (ffill)
    moving = g["speed"] > 1.5
    ang = np.arctan2(g["vy"], g["vx"])
    g["heading"] = np.where(moving, ang, np.nan)
    g["heading"] = (g.groupby("player_id")["heading"]
                    .transform(lambda s: s.ffill()))
    g["heading"] = g["heading"].fillna(0.0)
    g["heading_sin"] = np.sin(g["heading"])
    g["heading_cos"] = np.cos(g["heading"])
    return g


def possession_chain(g: pd.DataFrame) -> pd.DataFrame:
    """Ball control per frame via nearest-player rule with hysteresis.

    Vectorized distance computation + single pass over frames for control
    state; possessor team resolved once from a player->team map.
    """
    frames = (g[["moment_idx", "t", "ball_x", "ball_y"]]
              .drop_duplicates("moment_idx")
              .sort_values("moment_idx")
              .reset_index(drop=True))
    players = (g[["moment_idx", "player_id", "team_id", "x", "y"]]
               .sort_values("moment_idx").reset_index(drop=True))

    # ball coordinates per player-row via moment-keyed map (fast, no join fan-out)
    bl = frames.set_index("moment_idx")[["ball_x", "ball_y"]]
    bx = bl["ball_x"].reindex(players["moment_idx"]).to_numpy()
    by = bl["ball_y"].reindex(players["moment_idx"]).to_numpy()
    players["d2ball"] = np.hypot(players["x"].to_numpy() - bx,
                                 players["y"].to_numpy() - by)

    # nearest player per moment (NaN-only groups -> dropped, later reindexed)
    idx = players.groupby("moment_idx")["d2ball"].idxmin().dropna().astype(int)
    nearest = players.loc[idx, ["moment_idx", "player_id", "team_id", "d2ball"]] \
        .set_index("moment_idx").reindex(frames["moment_idx"])

    holder: Optional[int] = None
    holders: List[float] = []
    for d, pid in zip(nearest["d2ball"].to_numpy(), nearest["player_id"].to_numpy()):
        if holder is None or d > CONTROL_RELEASE_FT:
            holder = int(pid) if (d <= CONTROL_DIST_FT and not np.isnan(pid)) else None
        holders.append(np.nan if holder is None else holder)

    p2team = players.drop_duplicates("player_id").set_index("player_id")["team_id"]
    frames["possessor_id"] = holders
    frames["possessor_team"] = frames["possessor_id"].map(p2team)

    g = g.drop(columns=[c for c in ("possessor_id", "possessor_team") if c in g.columns])
    g = g.merge(frames[["moment_idx", "possessor_id", "possessor_team"]],
                on="moment_idx", how="left")
    g["has_ball"] = (g["player_id"] == g["possessor_id"]).astype(np.int8)
    g["ball_rel_x"] = g["ball_x"] - g["x"]
    g["ball_rel_y"] = g["ball_y"] - g["y"]
    return g


def _segment_key(g: pd.DataFrame) -> pd.Series:
    """Change-of-segment id: (period, possessor_team) blocks."""
    team = g["possessor_team"]
    block = ((g["period"] != g["period"].shift())
             | (team != team.shift())).cumsum()
    return block


def normalize_attack_direction(g: pd.DataFrame) -> pd.DataFrame:
    """Flip coordinates per (period, possessor_team) so offense attacks x=94.

    Direction inference: the ball lives mostly in the offensive half, so a
    segment's ball-x mean decides which side is being attacked; dead-ball
    segments inherit the last known flip (forward-fill within period).
    """
    g = g.copy()
    g["_seg"] = _segment_key(g)
    ball_seg = g.drop_duplicates("_seg").set_index("_seg")
    seg_x = g.groupby("_seg")["ball_x"].mean()
    flip_map = {seg: (0 if (np.isnan(bx) or bx >= COURT_LEN / 2) else 1)
                for seg, bx in seg_x.items()}
    g["attack_x_flip"] = g["_seg"].map(flip_map)
    g = g.sort_values("moment_idx")
    g["attack_x_flip"] = (g.groupby("period")["attack_x_flip"]
                          .transform(lambda s: s.ffill()))
    g["attack_x_flip"] = g["attack_x_flip"].fillna(1).astype(np.int8)

    flip = g["attack_x_flip"].to_numpy(dtype=bool)
    for c in ("x", "ball_x"):
        g.loc[flip, c] = COURT_LEN - g.loc[flip, c]
    for c in ("ball_rel_x", "vx", "ax"):
        g.loc[flip, c] = -g.loc[flip, c]
    g.loc[flip, "heading"] = np.pi - g.loc[flip, "heading"]
    g["heading_sin"] = np.sin(g["heading"])
    g["heading_cos"] = np.cos(g["heading"])
    g["rim_dist"] = np.hypot(RIM_X - g["x"], RIM_Y - g["y"])
    g["x_norm"] = g["x"] / COURT_LEN
    g["y_norm"] = g["y"] / 50.0
    return g.drop(columns=["_seg"])


def canonicalize_game(df: pd.DataFrame) -> pd.DataFrame:
    """Full canonical pipeline for one parsed game (25Hz long table in)."""
    g = resample_10hz(df)
    g = causal_kinematics(g)
    g = possession_chain(g)
    g = normalize_attack_direction(g)
    # adjacent raw events share overlapping moments (duplicate t rows);
    # keep one row per (t, player) so t is strictly increasing per player
    g = (g.sort_values(["t", "player_id"], kind="stable")
         .drop_duplicates(["t", "player_id"], keep="first"))
    keep = (CANONICAL_COLUMNS
            + [c for c in DERIVED if c in g.columns]
            + ["possessor_team"])
    return g[[c for c in keep if c in g.columns]]


def build_canonical_dataset(raw_dir: Path, out_dir: Path,
                             max_games: Optional[int] = None,
                             workers: int = 8) -> pd.DataFrame:
    """Parse + canonicalize every game; write per-game parquet + quality report."""
    import concurrent.futures as cf
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = list(iter_game_files(raw_dir))
    if max_games:
        files = files[:max_games]
    qualities: List[GameQuality] = []
    metas = {}

    def one(p: Path):
        df, q, meta = parse_game_json(p)
        return p, df, q, meta

    with cf.ProcessPoolExecutor(max_workers=workers) as ex:
        for p, df, q, meta in ex.map(one, files):
            if df.empty:
                q.notes.append("EMPTY")
                qualities.append(q)
                continue
            g = canonicalize_game(df)
            g.to_parquet(out_dir / f"{q.game_id}.parquet", index=False)
            qualities.append(q)
            metas[q.game_id] = {"home_team": meta["home_team"],
                                "away_team": meta["away_team"]}
    rep = quality_report(qualities)
    rep.to_csv(out_dir / "quality_report.csv", index=False)
    import json as _json
    (out_dir / "game_meta.json").write_text(_json.dumps(metas))
    return rep
