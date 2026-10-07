"""10-Agent runtime latency benchmark (task 6).

Loads the finetuned checkpoint, runs the all-actor rotated-batch inference
over real test windows, reports p50/p90/p99 + VRAM per possession (10
policies, one forward). Targets from the H800 spec: decision path < 50 ms
(excluding CV); report the honest measured number whatever it is.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

import sys


from ..data.dataset import MmapDataset
from ..runtime.batch_inference import BasketJEVRuntime


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--mmap-dir", required=True)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--out", default="/root/autodl-tmp/reports/runtime_latency.json")
    args = ap.parse_args()

    ds = MmapDataset(Path(args.mmap_dir))
    dl = DataLoader(ds, batch_size=1, shuffle=True)
    batches = []
    for i, b in enumerate(dl):
        if i >= args.n:
            break
        batches.append((b["X"][:1], b["R"][:1], b["mask"][:1], b["vis"][:1]))

    rt = BasketJEVRuntime(Path(args.ckpt), device="cuda")
    X, R, mask, vis = batches[0]
    stats = rt.latency_benchmark(X, R, mask, vis, n_warmup=20, n_iter=100)

    # sanity: one real decision output
    dec = rt.infer_all_actors(*batches[1])
    stats["n_agents_per_frame"] = len(dec[0])
    stats["sample_output"] = dec[0][0].to_dict()
    stats["target"] = {"spec": "<50ms decision path excl. CV",
                       "measured": f'{stats["p50_ms"]}ms (10 agents, 1 forward)'}
    Path(args.out).write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: stats[k] for k in
                      ("p50_ms", "p90_ms", "p99_ms", "vram_gb",
                       "n_agents_per_frame")}, indent=1))
    print("LATENCY_DONE", args.out)


if __name__ == "__main__":
    main()
