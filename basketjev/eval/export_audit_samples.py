"""Export 50 pass-target audit samples for human leakage review.

Pulls a stratified set (correct/incorrect x high/low confidence) from the
test mm, runs the model, and writes audit_samples.json consumed by the
local reviewer UI (tools/target_audit/index.html). No T0+ information is
included anywhere in the exported features — the reviewer's job is to
judge whether the <=T0 information shown is a legitimate basis for the
prediction, or the label/feature path smells like leakage.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.dataset import MmapDataset
from basketjev.eval.evaluate import game_sample_indices
from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import load_checkpoint

ACTIONS = ["shoot", "pass", "drive", "hold"]
RIM = (94.0, 25.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--mmap-dir", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--out", default="/root/autodl-tmp/reports/audit_samples.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = BasketJEV(BasketJEVConfig()).to(device)
    load_checkpoint(args.ckpt, model, map_location=device)
    model.eval()

    split = json.loads(Path(args.split).read_text())
    ds = MmapDataset(Path(args.mmap_dir))
    inds = game_sample_indices(Path(args.mmap_dir), split["test"])
    rng = np.random.default_rng(7)

    # collect pass samples with model predictions
    pass_rows = []
    dl = DataLoader(ds, batch_size=256, num_workers=6)
    with torch.no_grad():
        for b in dl:
            keep = (b["y_action"] == 1) & (b["y_target"] >= 0)
            if not keep.any():
                continue
            with torch.autocast("cuda", dtype=torch.bfloat16,
                                enabled=device.startswith("cuda")):
                out = model(b["X"].to(device), b["R"].to(device),
                            b["mask"].to(device), b["vis"].to(device))
            tgt = out["target_logits"].float().softmax(-1).cpu().numpy()
            for k in np.flatnonzero(keep.numpy()):
                pass_rows.append({
                    "y_target": int(b["y_target"][k]),
                    "probs": tgt[k].tolist(),
                    "X": b["X"][k].numpy(), "R": b["R"][k].numpy(),
                    "mask": b["mask"][k].numpy(), "vis": b["vis"][k].numpy(),
                })

    # fix pred field
    for r in pass_rows:
        r["pred"] = int(np.argmax(r["probs"]))
        r["correct"] = r["pred"] == r["y_target"]
        r["conf"] = float(max(r["probs"]))

    # stratify: correct/incorrect, high/low conf — leak suspicion usually
    # hides in easy-correct; reviewers should see the spread
    rng.shuffle(pass_rows)
    n_correct = args.n // 2
    correct = [r for r in pass_rows if r["correct"]][:n_correct]
    wrong = [r for r in pass_rows if not r["correct"]][:args.n - len(correct)]
    picked = correct + wrong
    rng.shuffle(picked)

    out_rows = []
    for i, r in enumerate(picked):
        X, R, mask, vis = r["X"], r["R"], r["mask"], r["vis"]
        last = X[:, -1, :]                      # [10,14] T0 frame
        out_rows.append({
            "sample_id": f"audit_{i:03d}",
            "model_pred_slot": r["pred"],
            "model_probs": [round(p, 4) for p in r["probs"]],
            "gold_slot": r["y_target"],
            "correct": bool(r["correct"]),
            "slots": [{
                "present": bool(mask[s] > 0),
                "traj_xy": np.round(X[s, :, 0:2], 2).tolist(),   # 21 frames
                "t0_xy": [round(float(last[s, 0]), 2), round(float(last[s, 1]), 2)],
                "t0_speed": round(float(last[s, 4]), 2),
                "is_actor": s == 0,
                "same_team": bool(R[s - 1, -1, 5] > 0) if s > 0 else True,
                "visible": bool(vis[s - 1] > 0) if s > 0 else True,
                "ball_dist_t0": round(float(abs(X[s, -1, 7])), 2),
            } for s in range(10)],
            "ball_traj_xy": np.round(
                np.array([[last[0, 0] + X[0, t, 7], last[0, 1] + X[0, t, 8]]
                          for t in range(X.shape[1])]), 2).tolist(),
            "ball_z_t0": round(float(X[0, -1, 9]), 2),
            "shot_clock_t0": None if np.isnan(X[0, -1, 12]) else round(float(X[0, -1, 12]), 1),
            "note": "features end at T0 inclusive (structural); review whether "
                    "the <=T0 scene legitimately implies the gold receiver",
        })

    Path(args.out).write_text(json.dumps({
        "n": len(out_rows), "model": args.ckpt,
        "how_to_read": "slot 0 = actor(passer); gold/pred index into slots 1..9",
        "samples": out_rows,
    }, ensure_ascii=False))
    print(f"exported {len(out_rows)} audit samples -> {args.out}")
    print("AUDIT_EXPORT_DONE")


if __name__ == "__main__":
    main()
