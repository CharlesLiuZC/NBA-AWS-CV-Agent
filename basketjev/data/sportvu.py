"""SportVU 2015-16 raw JSON parser -> long-format frame table.

Raw file layout (S2-verified 2026-10-07, cross-checked against linouk23
Moment.py/Ball.py, sealneaward json_to_csv.py, rajshah4 _functions.R):

    {
      "gameid": "...", "gamedate": "...",
      "events": [
        {"eventId": ..., "home": {...}, "visitor": {...},
         "moments": [moment, ...]},
        ...
      ]
    }

moment is a 6-element list:
  [0]=period  [1]=unused  [2]=game_clock seconds remaining (float)
  [3]=shot_clock seconds (-1 = off)  [4]=unused (likely unix ms)
  [5]=entities: [ball_row, player_row x10]
ball_row   = [-1, -1, x_ft, y_ft, z_ft]      # 5 fields; z in the radius slot
player_row = [team_id, player_id, x_ft, y_ft, radius_ft]

Coordinates: feet, half court 94 x 50. Sampling ~25Hz.
A clock-scale auto-detect guards against tenths-encoded variants (some
mirrors): if max game_clock > 800 we divide by 10.

Events are flattened in order; per-event home/visitor rosters are merged
(same teams within one game). Moment indices are renumbered globally.
"""

from __future__ import annotations

import json
import lzma
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

import numpy as np
import pandas as pd

BALL_TEAM_ID = -1
BALL_PLAYER_ID = -1

# Canonical long-table column order (single source of truth).
CANONICAL_COLUMNS = [
    "game_id", "period", "moment_idx", "t",  # t = seconds elapsed in game
    "game_clock_remain", "shot_clock", "ts_raw",
    "player_id", "team_id", "is_home", "x", "y",
    "ball_x", "ball_y", "ball_z",
]


@dataclass
class GameQuality:
    game_id: str
    n_moments: int = 0
    n_bad_moments: int = 0
    clock_scale: str = ""
    period_clock_ranges: Dict[int, Tuple[float, float]] = field(default_factory=dict)
    players_seen: int = 0
    ball_missing_rate: float = 0.0
    out_of_court_rate: float = 0.0
    notes: List[str] = field(default_factory=list)


def _decode_any(path: Path) -> str:
    if path.suffix == ".7z":
        raise ValueError("7z must be extracted externally (py7zr or 7z CLI); "
                         f"got {path}")
    if path.suffix == ".xz":
        return lzma.open(path, "rt").read()
    return path.read_text()


def parse_game_json(path: Path) -> Tuple[pd.DataFrame, GameQuality, dict]:
    """Parse one raw SportVU game JSON into a canonical long table.

    Returns (frames, quality, meta) where meta carries team ids and rosters.
    """
    data = json.loads(_decode_any(Path(path)))
    q = GameQuality(game_id=str(data.get("gameid", Path(path).stem)))

    home_team, away_team = None, None
    roster = {}
    raw_moments: List[list] = []

    events = data.get("events") or []
    if events:
        for ev in events:
            home = ev.get("home") or {}
            away = ev.get("visitor") or ev.get("away") or {}
            if home_team is None and home.get("teamid") is not None:
                home_team = home.get("teamid")
            if away_team is None and away.get("teamid") is not None:
                away_team = away.get("teamid")
            for side, team_id in (("home", home_team), ("away", away_team)):
                for p in ((home if side == "home" else away).get("players") or []):
                    roster.setdefault((team_id, p.get("playerid")), {
                        "lastname": p.get("lastname", ""),
                        "firstname": p.get("firstname", ""),
                        "position": p.get("position", ""),
                        "jersey": p.get("jersey", ""),
                        "side": side,
                    })
            raw_moments.extend(ev.get("moments") or [])
    else:  # flat variant (older mirrors): teams at top level
        home = data.get("home", {})
        away = data.get("visitor") or data.get("away", {})
        home_team, away_team = home.get("teamid"), away.get("teamid")
        for side, team_id in (("home", home_team), ("away", away_team)):
            for p in ((home if side == "home" else away).get("players") or []):
                roster[(team_id, p.get("playerid"))] = {
                    "lastname": p.get("lastname", ""),
                    "firstname": p.get("firstname", ""),
                    "position": p.get("jersey", ""),
                    "jersey": p.get("jersey", ""),
                    "side": side,
                }
        raw_moments = data.get("moments", [])

    q.n_moments = len(raw_moments)

    rows: List[list] = []
    n_bad = 0
    ball_missing = 0
    out_of_court = 0
    clock_max = 0.0

    for m_idx, m in enumerate(raw_moments):
        try:
            period, gclk, sclk, ts_raw, entities = m[0], m[2], m[3], m[4], m[5]
        except (IndexError, TypeError):
            n_bad += 1
            continue
        if gclk is None or entities is None:
            n_bad += 1
            continue
        if not entities:
            n_bad += 1
            continue

        ball = None
        players = []
        for ent in entities:
            if len(ent) < 5 or ent[2] is None or ent[3] is None or ent[4] is None:
                continue
            team_id, player_id, x, y, fifth = ent[0], ent[1], ent[2], ent[3], ent[4]
            if team_id == BALL_TEAM_ID and player_id == BALL_PLAYER_ID:
                ball = (float(x), float(y), float(fifth))
            else:
                players.append((team_id, player_id, float(x), float(y)))
        if ball is None:
            ball_missing += 1
            ball = (np.nan, np.nan, np.nan)
        for px, py in ((p[2], p[3]) for p in players):
            if not (0.0 <= px <= 94.0 and 0.0 <= py <= 50.0):
                out_of_court += 1

        # Clock scale detection: 12-min quarters -> game_clock (tenths) max 7200.
        clock_max = max(clock_max, float(gclk))
        rows.append((period, m_idx, gclk, sclk, ts_raw, ball, players))

    scale = 10.0 if clock_max > 800.0 else 1.0  # 800 = 7200 tenths guard band
    q.clock_scale = f"/{scale:g}"
    q.n_bad_moments = n_bad
    q.ball_missing_rate = ball_missing / max(1, len(raw_moments))
    q.out_of_court_rate = out_of_court / max(1, len(raw_moments) * 10)
    q.players_seen = len({(t, p) for _, _, _, _, _, _, pls in rows for t, p, _, _ in pls})

    out = []
    gclk_prev: Dict[int, float] = {}
    t_offset: Dict[int, float] = {}  # (period-1)*720 cumulative base
    for period, m_idx, gclk, sclk, ts_raw, ball, players in rows:
        gclk_s = float(gclk) / scale
        sclk_s = (float(sclk) / scale
                  if (sclk is not None and float(sclk) > 0) else np.nan)
        if period not in t_offset:
            t_offset[period] = (int(period) - 1) * 720.0
            gclk_prev[period] = gclk_s
            q.period_clock_ranges.setdefault(period, [gclk_s, gclk_s])
        gclk_prev[period] = gclk_s
        rng = q.period_clock_ranges[period]
        rng[0] = min(rng[0], gclk_s)
        rng[1] = max(rng[1], gclk_s)
        period_len = 720.0 if int(period) <= 4 else 300.0
        t = t_offset[period] + (period_len - gclk_s)
        for team_id, player_id, x, y in players:
            out.append((
                q.game_id, int(period), int(m_idx), t, gclk_s, sclk_s, ts_raw,
                int(player_id), int(team_id), int(team_id == home_team),
                x, y, ball[0], ball[1], ball[2],
            ))

    df = pd.DataFrame(out, columns=CANONICAL_COLUMNS)
    meta = {
        "game_id": q.game_id,
        "home_team": home_team,
        "away_team": away_team,
        "roster": roster,
        "n_periods": sorted(q.period_clock_ranges.keys()),
    }
    return df, q, meta


def iter_game_files(raw_dir: Path, pattern: str = "*.json*") -> Iterator[Path]:
    for p in sorted(Path(raw_dir).glob(pattern)):
        yield p


def quality_report(qualities: List[GameQuality]) -> pd.DataFrame:
    rows = []
    for q in qualities:
        rows.append({
            "game_id": q.game_id, "n_moments": q.n_moments,
            "n_bad": q.n_bad_moments, "clock_scale": q.clock_scale,
            "ball_missing": round(q.ball_missing_rate, 4),
            "out_of_court": round(q.out_of_court_rate, 4),
            "players_seen": q.players_seen,
        })
    return pd.DataFrame(rows)
