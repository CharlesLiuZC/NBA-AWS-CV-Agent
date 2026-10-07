"""Torch datasets over saved SampleBatch npz shards.

Shard layout on disk: <root>/<split>/game_<game_id>.npz
A concatenating dataset with optional in-memory caching of hot shards.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import numpy as np

import torch
from torch.utils.data import Dataset

from .decision_samples import SampleBatch


class ShardDataset(Dataset):
    """Concatenated SampleBatch shards; each item is one sample window.

    Memory guard: workers are separate processes and each would otherwise
    cache every shard it touches (container cgroup caps RAM well below host
    size — an uncapped cache OOM-killed a 16-worker run on day one). Shards
    are therefore kept under a small LRU budget per process.
    """

    def __init__(self, shards: List[Path], max_cached_shards: int = 24):
        self.shards = [Path(p) for p in shards]
        self.max_cached = max(1, max_cached_shards)
        self._batches: dict = {}   # idx -> SampleBatch (LRU by insertion)
        self._offsets: List[int] = []
        n = 0
        for p in self.shards:
            with np.load(p, allow_pickle=False) as z:
                cnt = int(z["X"].shape[0])
            self._offsets.append(cnt)
            n += cnt
        self._cum = np.cumsum([0] + self._offsets)
        self.n = n

    def __len__(self) -> int:
        return int(self._cum[-1])

    def _load(self, i: int) -> SampleBatch:
        b = self._batches.get(i)
        if b is None:
            b = SampleBatch.load(self.shards[i])
            self._batches[i] = b
            if len(self._batches) > self.max_cached:
                # drop the oldest inserted entry (approximate LRU)
                self._batches.pop(next(iter(self._batches)))
        return b

    def __getitem__(self, idx: int) -> dict:
        s = int(np.searchsorted(self._cum, idx, side="right") - 1)
        local = idx - int(self._cum[s])
        b = self._load(s)
        return {
            "X": torch.from_numpy(b.X[local]),              # [10,21,F]
            "R": torch.from_numpy(b.R[local]),              # [9,21,7]
            "mask": torch.from_numpy(b.mask[local]),        # [10]
            "vis": torch.from_numpy(b.vis[local]),          # [9]
            "y_action": torch.tensor(int(b.y_action[local]), dtype=torch.long),
            "y_target": torch.tensor(int(b.y_target[local]), dtype=torch.long),
            "tier": torch.tensor(int(b.tier[local]), dtype=torch.long),
            "y_traj": torch.from_numpy(np.nan_to_num(b.y_traj[local]).astype(np.float32)),
            "traj_valid": torch.from_numpy(
                (~np.isnan(b.y_traj[local][..., 0])).astype(np.float32)),
            "game_id": str(b.meta[local].get("game_id", "")),
        }


def list_shards(root: Path, split: str) -> List[Path]:
    return sorted((Path(root) / split).glob("game_*.npz"))


class MmapDataset(Dataset):
    """Memmap-backed dataset (see mmap_convert.py); workers share pages."""

    def __init__(self, mmap_dir: Path):
        d = Path(mmap_dir)
        import json as _json
        self.index = _json.loads((d / "index.json").read_text())
        self.X = np.load(d / "X.npy", mmap_mode="r")
        self.R = np.load(d / "R.npy", mmap_mode="r")
        self.mask = np.load(d / "mask.npy", mmap_mode="r")
        self.vis = np.load(d / "vis.npy", mmap_mode="r")
        self.y_action = np.load(d / "y_action.npy", mmap_mode="r")
        self.y_target = np.load(d / "y_target.npy", mmap_mode="r")
        self.tier = np.load(d / "tier.npy", mmap_mode="r")
        self.y_traj = np.load(d / "y_traj.npy", mmap_mode="r")

    def __len__(self) -> int:
        return self.index["n"]

    def __getitem__(self, idx: int) -> dict:
        traj = self.y_traj[idx].astype(np.float32)
        valid = (~np.isnan(traj[..., 0])).astype(np.float32)
        traj = np.nan_to_num(traj)   # NaN * weight would still poison sums
        return {
            "X": torch.from_numpy(np.ascontiguousarray(self.X[idx])).float(),
            "R": torch.from_numpy(np.ascontiguousarray(self.R[idx])).float(),
            "mask": torch.from_numpy(np.ascontiguousarray(self.mask[idx])).float(),
            "vis": torch.from_numpy(np.ascontiguousarray(self.vis[idx])).float(),
            "y_action": torch.tensor(int(self.y_action[idx]), dtype=torch.long),
            "y_target": torch.tensor(int(self.y_target[idx]), dtype=torch.long),
            "tier": torch.tensor(int(self.tier[idx]), dtype=torch.long),
            "y_traj": torch.from_numpy(traj),
            "traj_valid": torch.from_numpy(valid),
            "game_id": "",
        }
