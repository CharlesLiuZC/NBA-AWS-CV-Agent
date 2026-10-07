"""Traditional baselines: RulePolicy + MLP on the same split / test set
(v2 §62/§104 benchmark rows). Both consume the exact same mm tensors the
BasketJEV benchmark used — no separate feature path.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.dataset import MmapDataset
from basketjev.eval.metrics import _macro_f1, calibration
from basketjev.eval.evaluate import game_sample_indices

ACTIONS = ["shoot", "pass", "drive", "hold"]


# ---------------- Rule baseline: interpretable thresholds on actor state ----

def rule_predict_batch(X, R):
    """Deterministic rules from actor features (slot 0) at the final frame.

    X[..., 4]=speed, [.., 11]=rim_dist, [.., 12]=shot_clock (raw units).
    R[..., 4]=dist to others (slot order = teammates first at build time),
    R[..., 5]=same_team.
    """
    B = X.shape[0]
    last = X[:, 0, -1, :]                       # [B, F] actor at T0
    rim = last[:, 11] * 100.0                    # un-normalize (ft)
    spd = last[:, 4] * 35.0                      # ft/s
    sc = last[:, 12] * 24.0
    # nearest defender distance from R (min over opponent slots)
    same = R[:, :, -1, 5]
    dist = R[:, :, -1, 4] * 94.0
    opp = torch.where(same < 0.5, dist, torch.full_like(dist, 1e9))
    near_def = opp.min(dim=1).values

    out = torch.zeros(B, 4)
    for b in range(B):
        if sc[b] < 4.0 and rim[b] < 28.0:
            out[b, 0] = 1.0                      # shoot: clock pressure near rim
        elif near_def[b] > 8.0 and spd[b] > 12.0 and rim[b] > 12.0:
            out[b, 2] = 1.0                      # drive: open lane + moving
        elif near_def[b] < 5.0 and rim[b] > 15.0:
            out[b, 1] = 1.0                      # pass: pressured, far from rim
        else:
            out[b, 3] = 1.0                      # hold
    # soft-ish probabilities for calibration metrics
    P = torch.zeros_like(out)
    P.scatter_(1, out.argmax(1, keepdim=True), 0.999)
    P += 0.001 / 4
    return P


# ---------------- MLP baseline ----------------

class MLPPolicy(nn.Module):
    def __init__(self, in_dim: int, hidden: int = 512):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(in_dim, hidden), nn.GELU(), nn.Dropout(0.2),
            nn.Linear(hidden, hidden), nn.GELU(),
            nn.Linear(hidden, 4))

    def forward(self, x):
        return self.net(x)


def flatten_batch(b, device):
    """Actor-centric flatten: actor features + other-relation concat.
    Uses the same fixed-constant normalization as the main model (raw
    game_clock spans 0-720 and would otherwise blow up an MLP)."""
    from basketjev.model import BasketJEV
    X = BasketJEV.normalize_x(b["X"].to(device)).to(device)   # [B,10,21,F]
    R = torch.nan_to_num(b["R"].to(device))       # rel feats may carry NaN
    actor = X[:, 0].reshape(X.shape[0], -1)      # [B, 21*14]
    rel = R[:, :, -1, :].reshape(X.shape[0], -1)  # [B, 9*7] last-frame rel
    return torch.cat([actor, rel], dim=1)


def train_mlp(train_ds, device, steps=6000, batch=512, lr=3e-4):
    dl = DataLoader(train_ds, batch_size=batch, shuffle=True,
                    num_workers=8, drop_last=True)
    b0 = next(iter(dl))
    in_dim = flatten_batch(b0, device).shape[1]
    model = MLPPolicy(in_dim).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, steps)
    step = 0
    done = False
    while not done:
        for b in dl:
            x = flatten_batch(b, device)
            y = b["y_action"].to(device)
            loss = nn.functional.cross_entropy(model(x), y)
            opt.zero_grad(); loss.backward(); opt.step(); sched.step()
            step += 1
            if step % 1000 == 0:
                print(f"mlp step {step} loss {float(loss):.4f}")
            if step >= steps:
                done = True; break
    return model


@torch.no_grad()
def eval_model(score_fn, ds, device, batch=512):
    dl = DataLoader(ds, batch_size=batch, num_workers=8)
    ys, ps = [], []
    for b in dl:
        P = score_fn(b)                          # [B,4] probabilities
        ys.append(b["y_action"].numpy())
        ps.append(P.detach().cpu().numpy())
    y = np.concatenate(ys); p = np.concatenate(ps)
    p = p / np.clip(p.sum(-1, keepdims=True), 1e-9, None)
    pred = p.argmax(-1)
    return {
        "acc": round(float((pred == y).mean()), 4),
        "macro_f1": round(_macro_f1(y, pred, 4), 4),
        **{f"f1_{ACTIONS[k]}": round(float(_macro_f1(y == k, pred == k, 2)), 4)
           for k in range(4)},
        **calibration(p, y),
        "n": int(len(y)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/root/autodl-tmp/datasets/decision_v1")
    ap.add_argument("--train-mm", required=True)
    ap.add_argument("--test-mm", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--out", default="/root/autodl-tmp/reports/baselines.json")
    ap.add_argument("--skip-mlp", action="store_true")
    args = ap.parse_args()
    device = "cuda"

    split = json.loads(Path(args.split).read_text())
    test_mm = Path(args.test_mm)
    test_ds = MmapDataset(test_mm)
    inds = game_sample_indices(test_mm, split["test"])
    from torch.utils.data import Subset
    test_sub = Subset(test_ds, inds.tolist())

    results = {}
    results["rule"] = eval_model(
        lambda b: rule_predict_batch(b["X"].cpu(), b["R"].cpu()),
        test_sub, device)
    print("rule:", results["rule"])

    if not args.skip_mlp:
        train_ds = MmapDataset(Path(args.train_mm))
        mlp = train_mlp(train_ds, device)
        results["mlp"] = eval_model(lambda b: mlp(flatten_batch(b, device)),
                                    test_sub, device)
        print("mlp:", results["mlp"])
        torch.save(mlp.state_dict(), "/root/autodl-tmp/mlp_baseline.pt")

    Path(args.out).write_text(json.dumps(results, indent=1))
    print("BASELINES_DONE", args.out)


if __name__ == "__main__":
    main()
