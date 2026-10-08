"""Export 50 pass-target audit samples (memory-lean, no-GPU friendly).

Streams decision npz shards one at a time, runs the model only on pass
rows until ~pool candidates are collected, then stratifies to N. Builds
the model from the checkpoint's saved config (V3-B / ablation flags
round-trip), so both v2 and V3-B checkpoints load correctly.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.decision_samples import SampleBatch
from basketjev.data.splits import load_split
from basketjev.train.common import model_from_ckpt


@torch.no_grad()
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--shard-dir", required=True,
                    help="decision npz shard dir (game_*.npz)")
    ap.add_argument("--split", required=True)
    ap.add_argument("--subset", default="test")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--pool", type=int, default=200)
    ap.add_argument("--max-shards", type=int, default=200)
    ap.add_argument("--out",
                    default="/root/autodl-tmp/reports/audit_samples.json")
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch.set_num_threads(4)
    model, _ = model_from_ckpt(args.ckpt, device)
    model.eval()

    split = load_split(Path(args.split))
    want = set(split[args.subset])
    rng = np.random.default_rng(7)

    cands = []
    per_game = {}
    shards = [p for p in sorted(Path(args.shard_dir).glob("game_*.npz"))
              if p.stem.replace("game_", "") in want]
    rng.shuffle(shards)
    PER_GAME_CAP = 2   # audit pack must span many games, not one bad night
    for p in shards[:args.max_shards]:
        if per_game.get(p.stem, 0) >= PER_GAME_CAP:
            continue
        b = SampleBatch.load(p)
        idx = [i for i in range(len(b.meta))
               if int(b.y_action[i]) == 1 and int(b.y_target[i]) >= 0]
        # cap candidates per game too, or one busy shard fills the whole
        # pool and the pack collapses to a single (possibly glitchy) game
        idx = idx[:PER_GAME_CAP * 3]
        for start in range(0, len(idx), 32):
            chunk = idx[start:start + 32]
            X = torch.from_numpy(np.stack([b.X[i] for i in chunk])).to(device)
            R = torch.from_numpy(np.stack([b.R[i] for i in chunk])).to(device)
            mask = torch.from_numpy(
                np.stack([b.mask[i] for i in chunk])).to(device)
            vis = torch.from_numpy(
                np.stack([b.vis[i] for i in chunk])).to(device)
            out = model(X, R, mask, vis)
            probs = out["target_logits"].float().softmax(-1).cpu().numpy()
            for k, i in enumerate(chunk):
                cands.append({
                    "probs": probs[k].tolist(),
                    "y_target": int(b.y_target[i]),
                    "X": b.X[i], "R": b.R[i],
                    "mask": b.mask[i], "vis": b.vis[i],
                    "game_id": p.stem.replace("game_", ""),
                    "moment_idx": int(b.meta[i]["moment_idx"]),
                    "actor_id": int(b.meta[i]["actor_id"]),
                })
        del b
        per_game[p.stem] = per_game.get(p.stem, 0) + len(idx)
        if len(cands) >= args.pool:
            break
    print(f"pool={len(cands)}")

    for r in cands:
        r["pred"] = int(np.argmax(r["probs"]))
        r["correct"] = r["pred"] == r["y_target"]
    rng.shuffle(cands)
    n_c = args.n // 2
    corr = [r for r in cands if r["correct"]]
    wrong = [r for r in cands if not r["correct"]]
    picked = corr[:n_c] + wrong[:args.n - n_c]
    if len(picked) < args.n:            # all-correct pool: take more correct
        picked = corr[:args.n]
    rng.shuffle(picked)

    rows = []
    for i, r in enumerate(picked):
        X, R, mask, vis = r["X"], r["R"], r["mask"], r["vis"]
        last = X[:, -1, :]
        rows.append({
            "sample_id": f"audit_{i:03d}",
            "game_id": r.get("game_id"), "moment_idx": r.get("moment_idx"),
            "actor_id": r.get("actor_id"),
            "model_pred_slot": r["pred"],
            "model_probs": [round(float(p), 4) for p in r["probs"]],
            "gold_slot": r["y_target"],
            "correct": bool(r["correct"]),
            "slots": [{
                "present": bool(mask[s] > 0),
                "traj_xy": np.round(X[s, :, 0:2], 2).tolist(),
                "t0_xy": [round(float(last[s, 0]), 2),
                          round(float(last[s, 1]), 2)],
                "t0_speed": round(float(last[s, 4]), 2),
                "is_actor": s == 0,
                "same_team": bool(R[s - 1, -1, 5] > 0) if s > 0 else True,
                "visible": bool(vis[s - 1] > 0) if s > 0 else True,
                "ball_dist_t0": round(float(abs(X[s, -1, 7])), 2),
            } for s in range(10)],
            "ball_traj_xy": np.round(np.array([
                # absolute ball pos per frame = actor pos AT THAT FRAME +
                # ball_rel at that frame (using the actor's T0 pos as a
                # constant base shifts the whole path by the actor's own
                # window movement — user-caught bug, fixed 2026-10-08)
                [X[0, t, 0] + X[0, t, 7], X[0, t, 1] + X[0, t, 8]]
                for t in range(X.shape[1])]), 2).tolist(),
            "ball_z_t0": round(float(X[0, -1, 9]), 2),
            "shot_clock_t0": (None if np.isnan(X[0, -1, 12])
                              else round(float(X[0, -1, 12]), 1)),
            "note": "features end at T0 inclusive (structural)",
        })

    Path(args.out).write_text(json.dumps({
        "n": len(rows), "model": args.ckpt, "subset": args.subset,
        "how_to_read": "slot 0 = actor(passer); gold/pred index slots 1..9",
        "samples": rows,
    }, ensure_ascii=False))
    print(f"exported {len(rows)} -> {args.out}")
    print("AUDIT_EXPORT_DONE")


if __name__ == "__main__":
    main()
