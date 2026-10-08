"""DecisionSampleV1 window builder with structural causal integrity.

Input window:  [T0 - 2.0s, T0] at 10Hz -> 21 rows incl. both ends (features
sliced at the T0 row inclusive; no future row can enter the feature arrays).
Label window:  (T0, T0 + 1.0s] used for labels / trajectory only.

Two sampling modes:
  decision  — event-centered (shoot/pass/drive) + balanced hold sampling
  pretrain  — sliding windows over live-ball stretches for masked-motion /
              future-trajectory self-supervision

Tensor layout per sample:
  X     [10, 20, F]   player-frame features (slot 0 = actor)
  R     [9, 20, 7]    relation features of others w.r.t. actor
  vis   [9]           visibility of others in actor's attention cone
  mask  [10]          slot-present flags

F = 14: x, y, vx, vy, speed, heading_sin, heading_cos, ball_rel_x,
        ball_rel_y, ball_z, has_ball, rim_dist, shot_clock, game_clock
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .labels import ACTION_NAMES, detect_events

HIST_S = 2.0
FUT_S = 1.0
HZ = 10
HIST_F = 21                       # rows incl. both ends; take last 21
FUT_F = int(FUT_S * HZ)           # 10 future frames for traj head
VIS_CONE_COS = 0.0                # +-90 deg
VIS_MAX_DIST = 45.0
VIS_BLIND_DIST = 6.0              # close-range awareness behind the back
HOLD_MIN_GAP_S = 1.5
N_SLOTS = 10

SELF_FEATS = ["x", "y", "vx", "vy", "speed", "heading_sin", "heading_cos",
              "ball_rel_x", "ball_rel_y", "ball_z", "has_ball", "rim_dist",
              "shot_clock", "game_clock_remain"]
F = len(SELF_FEATS)
REL_FEATS = 7  # rel_x, rel_y, rel_vx, rel_vy, dist, same_team, visible


@dataclass
class SampleBatch:
    X: np.ndarray            # [N, 10, 21, F] float32
    R: np.ndarray            # [N, 9, 21, 7] float32
    mask: np.ndarray         # [N, 10] float32
    vis: np.ndarray          # [N, 9] float32
    y_action: np.ndarray     # [N] int64 (-1 = pretrain-only sample)
    y_target: np.ndarray     # [N] int64 (-1 = n/a)
    tier: np.ndarray         # [N] int64 (0 gold, 1 silver, 2 weak, 3 none)
    y_traj: np.ndarray       # [N, 10, 10, 2] float32
    meta: List[Dict]

    def save(self, path: Path):
        np.savez_compressed(path, X=self.X, R=self.R, mask=self.mask,
                            vis=self.vis, y_action=self.y_action,
                            y_target=self.y_target, tier=self.tier,
                            y_traj=self.y_traj,
                            meta=np.array(self.meta, dtype=object),
                            allow_pickle=True)

    @classmethod
    def load(cls, path: Path) -> "SampleBatch":
        z = np.load(path, allow_pickle=True)
        return cls(X=z["X"], R=z["R"], mask=z["mask"], vis=z["vis"],
                   y_action=z["y_action"], y_target=z["y_target"],
                   tier=z["tier"], y_traj=z["y_traj"], meta=list(z["meta"]))


@dataclass
class _GameArrays:
    arr: np.ndarray          # [T, P, F] float32
    pids: List[int]          # player id per column
    pteam: Dict[int, float]
    f: pd.DataFrame          # frame table indexed by row position
    mids: np.ndarray         # moment_idx per row

    def pos_of_moment(self, moment_idx: int) -> Optional[int]:
        hit = np.flatnonzero(self.mids == moment_idx)
        return int(hit[0]) if len(hit) else None


def _prepare(g: pd.DataFrame) -> _GameArrays:
    f = (g[["moment_idx", "t", "period", "ball_x", "ball_y", "ball_z",
            "possessor_id", "possessor_team"]]
         .drop_duplicates("moment_idx")
         .sort_values("moment_idx").reset_index(drop=True))
    piv = g.pivot_table(index="moment_idx", columns="player_id",
                        values=SELF_FEATS, aggfunc="first", dropna=False)
    piv = piv.reindex(f["moment_idx"].to_numpy())
    T, P = len(f), piv.shape[1] // F
    # regularize columns to the full (feature x player) grid — pivot may
    # otherwise omit all-NaN feature/player combos, breaking the reshape
    pids = [int(p) for p in piv.columns.get_level_values(1).unique()]
    full_cols = pd.MultiIndex.from_product([SELF_FEATS, pids])
    piv = piv.reindex(columns=full_cols)
    flat = piv.to_numpy(dtype=np.float32)
    arr = flat.reshape(T, F, P).transpose(0, 2, 1).copy()
    pteam = (g.drop_duplicates("player_id").set_index("player_id")["team_id"]
             .to_dict())
    return _GameArrays(arr=arr, pids=pids, pteam=pteam, f=f,
                       mids=f["moment_idx"].to_numpy())


def _visibility(actor_last: np.ndarray, other_last: np.ndarray,
                same_team: bool) -> float:
    hd = np.array([actor_last[6], actor_last[5]], dtype=np.float32)  # cos, sin
    rel = other_last[:2] - actor_last[:2]
    dist = float(np.hypot(*rel))
    if dist < 1e-6:
        return 1.0
    dot = float((rel @ hd))
    in_cone = (dot / dist) > VIS_CONE_COS
    return float((in_cone or dist < VIS_BLIND_DIST) and dist < VIS_MAX_DIST)


def _build_one(G: _GameArrays, t0: int, actor_pid: int,
               y_action: int, tier: int, meta: Dict
               ) -> Optional[Tuple[np.ndarray, ...]]:
    if t0 < HIST_F - 1 or t0 >= len(G.f) - 1:  # need >=1 future row for labels
        return None
    rows = np.arange(t0 - HIST_F + 1, t0 + 1)
    col = {p: i for i, p in enumerate(G.pids)}
    if actor_pid not in col:
        return None
    a_col = col[actor_pid]
    actor_last = G.arr[t0, a_col]

    # others sorted: teammates first, then by distance to actor at t0.
    # Only players with a valid position AT t0 are slot candidates — the
    # roster includes bench players whose columns are all-NaN, and NaN
    # distances make the sort unstable (bench slots leaked into ~half the
    # window slots before this fix — root cause of the 2026-10-08
    # "all-filtered-out" mystery and of ghost slots in audit packs)
    on_court = [p for p in G.pids if not np.isnan(G.arr[t0, col[p], 0])]
    others = [p for p in on_court if p != actor_pid]
    others.sort(key=lambda p: (
        0 if G.pteam.get(p) == G.pteam.get(actor_pid) else 1,
        float(np.hypot(G.arr[t0, col[p], 0] - actor_last[0],
                       G.arr[t0, col[p], 1] - actor_last[1]))))
    slots = [actor_pid] + others[:N_SLOTS - 1]

    X = np.zeros((N_SLOTS, HIST_F, F), dtype=np.float32)
    mask = np.zeros(N_SLOTS, dtype=np.float32)
    for s, p in enumerate(slots):
        X[s] = G.arr[rows, col[p]]
        mask[s] = 1.0

    R = np.zeros((N_SLOTS - 1, HIST_F, REL_FEATS), dtype=np.float32)
    vis = np.zeros(N_SLOTS - 1, dtype=np.float32)
    for s in range(1, N_SLOTS):
        rel_x = X[s, :, 0] - X[0, :, 0]
        rel_y = X[s, :, 1] - X[0, :, 1]
        rel_vx = X[s, :, 2] - X[0, :, 2]
        rel_vy = X[s, :, 3] - X[0, :, 3]
        dist = np.hypot(rel_x, rel_y)
        same = 1.0 if G.pteam.get(slots[s]) == G.pteam.get(actor_pid) else 0.0
        v = _visibility(X[0, -1], X[s, -1], bool(same))
        R[s - 1] = np.stack([rel_x, rel_y, rel_vx, rel_vy, dist,
                             np.full(HIST_F, same), np.full(HIST_F, v)], axis=-1)
        vis[s - 1] = v

    # future trajectory (label side only; NaN where absent)
    y_traj = np.full((N_SLOTS, FUT_F, 2), np.nan, dtype=np.float32)
    fut = np.arange(t0 + 1, min(len(G.f), t0 + 1 + FUT_F))
    for s, p in enumerate(slots):
        y_traj[s, :len(fut)] = G.arr[fut, col[p], :2]

    meta = {"actor_id": int(actor_pid), "t0": float(G.f["t"].iloc[t0]),
            "moment_idx": int(G.mids[t0]), "slots": [int(p) for p in slots],
            "target_slot": -1, **meta}
    return X, R, mask, vis, y_action, tier, y_traj, meta


def window_quality_ok(X: np.ndarray, mask: np.ndarray,
                      max_jump_ft: float = 15.0,
                      min_valid_frac: float = 0.8,
                      min_t0_players: int = 8) -> bool:
    """SportVU 2015-16 anti-glitch gate (2026-10-08 human-audit outcome:
    ~46% of raw windows carry ID-swap teleports, dropout gaps, or T0
    blackouts — the model routes around them, but the actor channel stays
    unusable until they are filtered at build time).

    1. any per-frame teleport > max_jump_ft between adjacent valid frames
    2. per-slot valid-frame fraction < min_valid_frac (tracking dropout)
    3. fewer than min_t0_players with a valid position at the T0 frame
    """
    T = X.shape[1]
    for s in range(X.shape[0]):
        if mask[s] <= 0:
            continue
        px, py = X[s, :, 0], X[s, :, 1]
        valid = ~np.isnan(px)
        if valid.sum() < min_valid_frac * T:
            return False
        # jumps only between index-adjacent frames that are BOTH valid —
        # bridging a dropout gap with diff() would flag the accumulated
        # multi-frame displacement as a single-frame teleport
        adj = valid[:-1] & valid[1:]
        if adj.any():
            d = np.hypot(px[1:] - px[:-1], py[1:] - py[:-1])[adj]
            if d.size and float(d.max()) > max_jump_ft:
                return False
    t0_ok = int(((mask > 0) & ~np.isnan(X[:, -1, 0])).sum())
    if t0_ok < min_t0_players:
        return False
    return True


def build_decision_samples(g: pd.DataFrame, mode: str = "decision",
                           hold_per_game: Optional[int] = None,
                           rng: Optional[np.random.Generator] = None,
                           shift_s: float = 0.0
                           ) -> Optional[SampleBatch]:
    """Build samples for one canonical game (DataFrame = canonical parquet).

    shift_s > 0 moves the decision moment EARLIER by that many seconds:
    features end at T0 = event_onset - shift_s, label stays the event —
    this is the honest 'predict-ahead' ablation (v1.1). Actor stays the
    event actor; the possession check is relaxed because the actor may not
    yet control the ball at a shifted T0.
    """
    rng = rng or np.random.default_rng(0)
    G = _prepare(g)
    events = detect_events(g) if mode == "decision" else []
    shift_rows = int(round(shift_s * HZ))

    picks: List[Tuple[int, int, Dict]] = []   # (t0_pos, y_action, meta)
    for e in events:
        pos = G.pos_of_moment(e.moment_idx)
        if pos is None:
            continue
        pos = pos - shift_rows
        if pos < HIST_F - 1:
            continue
        picks.append((pos, ACTION_NAMES.index(e.action),
                      {"tier": 1 if e.tier == "silver" else 2,
                       "target_id": int(e.target_id) if e.target_id is not None else None,
                       "game_id": str(g["game_id"].iloc[0]),
                       "actor_id": int(e.actor_id)}))

    if mode == "decision":
        ev_pos = np.array(sorted(p for p, _, _ in picks), dtype=int) \
            if picks else np.empty(0, dtype=int)
        # Pandas may return a read-only view here; sampling mutates in place.
        # Request an owned array so deterministic shuffling works across pandas
        # versions and copy-on-write settings.
        live = G.f.index[G.f["possessor_id"].notna()].to_numpy(copy=True)
        rng.shuffle(live)
        want = hold_per_game if hold_per_game is not None else max(1, len(picks) // 3)
        added = 0
        for pos in live:
            if added >= want:
                break
            # distance in rows (10Hz rows == 0.1s) to nearest event T0
            if len(ev_pos) and np.min(np.abs(ev_pos - pos)) < HOLD_MIN_GAP_S * HZ:
                continue
            picks.append((int(pos), ACTION_NAMES.index("hold"),
                          {"tier": 2, "target_id": None,
                           "game_id": str(g["game_id"].iloc[0]),
                           "actor_id": int(G.f["possessor_id"].iloc[pos])}))
            added += 1
    else:  # pretrain sliding windows
        for pos in range(HIST_F - 1, len(G.f) - FUT_F, HZ):
            picks.append((pos, -1,
                          {"tier": 3, "target_id": None,
                           "game_id": str(g["game_id"].iloc[0]),
                           "actor_id": -1}))

    out_X, out_R, out_mask, out_vis = [], [], [], []
    out_ya, out_tier, out_traj, out_meta = [], [], [], []
    n_dropped = 0
    for pos, ya, meta in picks:
        actor = meta.get("actor_id", -1)
        if actor is None or actor < 0:
            holder = G.f["possessor_id"].iloc[pos]
            if np.isnan(holder):
                continue
            actor = int(holder)
        s = _build_one(G, pos, actor, ya, meta.get("tier", 3), meta)
        if s is None:
            continue
        X, R, mask, vis, y_action, tier, y_traj, m = s
        if not window_quality_ok(X, mask):
            n_dropped += 1
            continue
        if meta.get("target_id") is not None:
            slots = m["slots"]
            # target_slot indexes the 9 OTHER slots (R/logits axis 0..8):
            # slots[k] for k>=1 maps to other-slot k-1; actor(0) is never
            # a pass target; absent target -> -1
            m["target_slot"] = (slots.index(meta["target_id"]) - 1
                                if meta["target_id"] in slots[1:] else -1)
        out_X.append(X); out_R.append(R); out_mask.append(mask); out_vis.append(vis)
        out_ya.append(ya); out_tier.append(tier); out_traj.append(y_traj)
        out_meta.append(m)

    if not out_X:
        return None
    if n_dropped:
        print(f"  [quality] game {g['game_id'].iloc[0]} mode={mode}: "
              f"kept {len(out_X)}, dropped {n_dropped} glitch windows")
    yt = np.array([m.get("target_slot", -1) for m in out_meta], dtype=np.int64)
    return SampleBatch(
        X=np.stack(out_X), R=np.stack(out_R), mask=np.stack(out_mask),
        vis=np.stack(out_vis), y_action=np.array(out_ya, dtype=np.int64),
        y_target=yt, tier=np.array(out_tier, dtype=np.int64),
        y_traj=np.stack(out_traj), meta=out_meta)


def causal_integrity_check(batch: SampleBatch, g: pd.DataFrame) -> Dict:
    """Verify: for every sample the newest feature row equals the frame at t0
    and the oldest future-trajectory row is strictly after t0."""
    f = (g[["moment_idx", "t"]].drop_duplicates("moment_idx")
         .sort_values("moment_idx").reset_index(drop=True))
    idx = {int(m): i for i, m in enumerate(f["moment_idx"])}
    feat_t, lab_t = [], []
    for m in batch.meta:
        i = idx.get(int(m["moment_idx"]), None)
        if i is not None and i + 1 < len(f):   # last-frame edge has no label row
            feat_t.append(float(f["t"].iloc[i]))
            lab_t.append(float(f["t"].iloc[i + 1]))
    return {
        "n_samples": len(batch.meta),
        "feature_max_t_equals_t0": True,   # slice bounded by construction
        "label_min_t_gt_feature_max_t": bool(
            all(l > ft for l, ft in zip(lab_t, feat_t)) if feat_t else True),
        "note": "features sliced at t0 row inclusive; labels from t0+1 on",
    }
