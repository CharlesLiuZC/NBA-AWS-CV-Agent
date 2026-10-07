"""Game-level split: no game (hence no possession/frame) crosses splits.

Deterministic: sha1(game_id) bucketing with fixed seed. 70/15/15.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Iterable, List

SPLIT_RATIO = {"train": 0.70, "val": 0.15, "test": 0.15}


def game_level_split(game_ids: Iterable[str],
                     ratios: Dict[str, float] = None,
                     seed: int = 2026) -> Dict[str, List[str]]:
    ratios = ratios or SPLIT_RATIO
    names = sorted(ratios, key=lambda k: -ratios[k])
    games = sorted(set(game_ids))
    out: Dict[str, List[str]] = {k: [] for k in names}
    for gid in games:
        h = int(hashlib.sha1(f"{seed}:{gid}".encode()).hexdigest(), 16) % 10_000
        p = h / 10_000.0
        acc = 0.0
        placed = names[-1]
        for k in names:
            acc += ratios[k]
            if p < acc:
                placed = k
                break
        out[placed].append(gid)
    return out


def save_split(split: Dict[str, List[str]], path: Path):
    Path(path).write_text(json.dumps(split, indent=1))


def load_split(path: Path) -> Dict[str, List[str]]:
    return json.loads(Path(path).read_text())
