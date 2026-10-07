"""Final evaluation on the held-out test games + report generation.

Recomputes every metric from the checkpoint (nothing trusted from training
logs). Test set = decision mm samples whose game is in split.json's test
bucket — game-level isolation is structural in the shard layout.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, Subset

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.dataset import MmapDataset
from basketjev.eval.metrics import quick_eval, reliability_rows, calibration
from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import load_checkpoint


def game_sample_indices(mm_dir: Path, games_filter) -> np.ndarray:
    idx = json.loads((mm_dir / "index.json").read_text())
    counts, games = idx["counts"], idx["games"]
    want = set(games_filter)
    inds = []
    pos = 0
    for c, g in zip(counts, games):
        if g in want:
            inds.extend(range(pos, pos + c))
        pos += c
    return np.asarray(inds, dtype=np.int64)


@torch.no_grad()
def collect(model, ds, device, batch_size=512):
    dl = DataLoader(ds, batch_size=batch_size, num_workers=6)
    ys, ps, ts, tps, tiers = [], [], [], [], []
    model.eval()
    for b in dl:
        with torch.autocast("cuda", dtype=torch.bfloat16,
                            enabled=device.startswith("cuda")):
            out = model(b["X"].to(device), b["R"].to(device),
                        b["mask"].to(device), b["vis"].to(device))
        p = out["action_logits"].float().softmax(-1).cpu().numpy()
        ys.append(b["y_action"].numpy()); ps.append(p)
        tiers.append(b["tier"].numpy())
        keep = b["y_action"] == 1
        if keep.any():
            ts.append(b["y_target"][keep].numpy())
            tps.append(out["target_logits"][keep.to(device)].float()
                       .cpu().numpy())
    return (np.concatenate(ys), np.concatenate(ps),
            (np.concatenate(ts), np.concatenate(tps)) if ts else (None, None),
            np.concatenate(tiers))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--mmap-dir", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = BasketJEV(BasketJEVConfig()).to(device)
    run_step = load_checkpoint(args.ckpt, model, map_location=device)

    split = json.loads(Path(args.split).read_text())
    test_games = split["test"]
    inds = game_sample_indices(Path(args.mmap_dir), test_games)
    ds = MmapDataset(Path(args.mmap_dir))
    sub = Subset(ds, inds.tolist())
    print(f"test games={len(test_games)} samples={len(sub)}")

    y, p, (t, tp), tier = collect(model, sub, device)
    if args.temperature:
        # recompute probs from logits with temperature — approximate by
        # scaling the softmax probabilities' logit surrogate
        logits = np.log(np.clip(p, 1e-12, 1))
        p = torch.softmax(torch.from_numpy(logits / args.temperature), -1).numpy()

    pred = p.argmax(-1)
    from basketjev.eval.metrics import _macro_f1
    report = {
        "checkpoint": args.ckpt,
        "run_step": run_step,
        "n_test": int(len(y)),
        "acc": round(float((pred == y).mean()), 4),
        "macro_f1": round(_macro_f1(y, pred, 4), 4),
        "class_dist": {k: int((y == k).sum()) for k in range(4)},
        "pred_dist": {k: int((pred == k).sum()) for k in range(4)},
        "per_class_f1": {
            ["shoot", "pass", "drive", "hold"][k]:
                round(float(_macro_f1(y == k, pred == k, 2)), 4)
            for k in range(4)},
        "calibration": calibration(p, y),
        "temperature": args.temperature,
    }
    if t is not None and len(t):
        valid = t >= 0
        if valid.any():
            rank = (tp[valid].argsort(-1)[:, ::-1]
                    == np.expand_dims(t[valid], -1)).argmax(-1) + 1
            report["target_top1"] = round(float((rank == 1).mean()), 4)
            report["target_top2"] = round(float((rank <= 2).mean()), 4)
            report["target_mrr"] = round(float((1.0 / rank).mean()), 4)
            report["n_pass_eval"] = int(valid.sum())
    report["reliability"] = reliability_rows(p, y)

    out = Path(args.out or Path(args.ckpt).parent / "test_report.json")
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report[k] for k in
                      ("n_test", "acc", "macro_f1", "per_class_f1",
                       "calibration")}, indent=1))
    print("EVAL_DONE", out)


if __name__ == "__main__":
    main()
