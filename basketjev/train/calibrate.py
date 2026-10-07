"""Temperature scaling calibration on the validation split (v2 Phase K).

Fits a single temperature T on val NLL (closed-form via LBFGS on
logits), then reports pre/post Brier + ECE + NLL and writes
calibration.json next to the checkpoint. UI may only display
'probability' after this step succeeds (project话语纪律).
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
from basketjev.eval.metrics import calibration, reliability_rows
from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import load_checkpoint


@torch.no_grad()
def collect_logits(model, ds, device, batch_size=512):
    dl = DataLoader(ds, batch_size=batch_size, num_workers=6)
    ys, ls = [], []
    model.eval()
    for b in dl:
        with torch.autocast("cuda", dtype=torch.bfloat16,
                            enabled=device.startswith("cuda")):
            out = model(b["X"].to(device), b["R"].to(device),
                        b["mask"].to(device), b["vis"].to(device))
        ls.append(out["action_logits"].float().cpu())
        ys.append(b["y_action"])
    return torch.cat(ls), torch.cat(ys)


def fit_temperature(logits, labels, max_iter=200):
    T = torch.nn.Parameter(torch.ones(1) * 1.0)
    opt = torch.optim.LBFGS([T], lr=0.05, max_iter=max_iter)

    def closure():
        opt.zero_grad()
        loss = torch.nn.functional.cross_entropy(logits / T, labels)
        loss.backward()
        return loss

    opt.step(closure)
    return float(T.detach().exp().item()) if False else float(T.detach().item())


def nll(logits, labels):
    return float(torch.nn.functional.cross_entropy(logits, labels))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--mmap-val-dir", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = BasketJEV(BasketJEVConfig()).to(device)
    load_checkpoint(args.ckpt, model, map_location=device)
    ds = MmapDataset(Path(args.mmap_val_dir))

    logits, labels = collect_logits(model, ds, device)
    p_before = torch.softmax(logits, -1).numpy()
    before = calibration(p_before, labels.numpy())
    before_nll = nll(logits, labels)

    T = fit_temperature(logits, labels)
    p_after = torch.softmax(logits / T, -1).numpy()
    after = calibration(p_after, labels.numpy())
    after_nll = nll(logits / T, labels)

    report = {
        "checkpoint": args.ckpt,
        "n_val": int(len(labels)),
        "temperature": round(T, 4),
        "before": {"nll": round(before_nll, 4), **before},
        "after": {"nll": round(after_nll, 4), **after},
        "reliability_after": reliability_rows(p_after, labels.numpy()),
    }
    out = Path(args.out or Path(args.ckpt).parent / "calibration.json")
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report[k] for k in
                      ("temperature", "before", "after")}, indent=1))
    print("CALIB_DONE", out)


if __name__ == "__main__":
    main()
