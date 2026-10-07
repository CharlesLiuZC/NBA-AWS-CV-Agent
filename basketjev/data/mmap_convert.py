"""Merge npz shards into memmap arrays for fast random access.

np.savez_compressed shards are cheap to build but terrible under shuffled
DataLoader access (every worker re-decompresses whole shards). This
converter concatenates a shard directory into flat .npy files that torch
memmaps; workers then share OS page cache (fixes the OOM + starvation we
hit on the first full run).

Layout written to <out>/:
  X.npy [N,10,21,14] f32    R.npy [N,9,21,7] f32
  mask.npy [N,10] f32       vis.npy [N,9] f32
  y_action.npy [N] i64      y_target.npy [N] i64   tier.npy [N] i64
  y_traj.npy [N,10,10,2] f16
  index.json  (per-shard sample counts + game ids)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from basketjev.data.decision_samples import SampleBatch


def convert(shard_dir: Path, out_dir: Path, split_json: Path = None,
            subset: str = None):
    shards = sorted(Path(shard_dir).glob("game_*.npz"))
    assert shards, f"no shards in {shard_dir}"
    if split_json and subset:
        import json as _json
        split = _json.loads(Path(split_json).read_text())
        keep = set(split[subset])
        shards = [p for p in shards
                  if p.stem.replace("game_", "") in keep]
        assert shards, f"no shards for subset {subset}"
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    counts, gids = [], []
    tmp = [SampleBatch.load(p) for p in shards[:1]]  # shape probe
    n_total = 0
    for p in shards:
        with np.load(p, allow_pickle=False) as z:
            n_total += int(z["X"].shape[0])
            counts.append(int(z["X"].shape[0]))
            gids.append(p.stem.replace("game_", ""))
    print(f"shards={len(shards)} total={n_total}")

    shapes = {
        "X": ((n_total, 10, 21, 14), np.float32),
        "R": ((n_total, 9, 21, 7), np.float32),
        "mask": ((n_total, 10), np.float32),
        "vis": ((n_total, 9), np.float32),
        "y_action": ((n_total,), np.int64),
        "y_target": ((n_total,), np.int64),
        "tier": ((n_total,), np.int64),
        "y_traj": ((n_total, 10, 10, 2), np.float16),
    }
    mm = {k: np.lib.format.open_memmap(out_dir / f"{k}.npy", mode="w+",
                                       dtype=dt, shape=sh)
          for k, (sh, dt) in shapes.items()}
    pos = 0
    for i, p in enumerate(shards):
        b = SampleBatch.load(p)
        n = b.X.shape[0]
        mm["X"][pos:pos + n] = b.X
        mm["R"][pos:pos + n] = b.R
        mm["mask"][pos:pos + n] = b.mask
        mm["vis"][pos:pos + n] = b.vis
        mm["y_action"][pos:pos + n] = b.y_action
        mm["y_target"][pos:pos + n] = b.y_target
        mm["tier"][pos:pos + n] = b.tier
        mm["y_traj"][pos:pos + n] = b.y_traj.astype(np.float16)
        pos += n
        if (i + 1) % 25 == 0:
            print(f"  merged {i+1}/{len(shards)} ({pos} samples)")
    for m in mm.values():
        m.flush()
    (out_dir / "index.json").write_text(json.dumps({
        "n": n_total, "counts": counts, "games": gids}, indent=1))
    print("CONVERT_DONE", out_dir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--split-json", default=None)
    ap.add_argument("--subset", default=None,
                    choices=["train", "val", "test"])
    a = ap.parse_args()
    convert(Path(a.shard_dir), Path(a.out),
            Path(a.split_json) if a.split_json else None, a.subset)
