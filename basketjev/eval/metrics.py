"""Evaluation: action metrics, pass-target ranking, calibration, ADE/FDE.

All metrics recomputed from checkpoints + shards; nothing is trusted from
training logs. Brier/ECE computed on max-prob confidence (top-1) — the
calibration contract required before any 'probability' wording in UI.
"""

from __future__ import annotations

from typing import Dict

import numpy as np
import torch
from torch.utils.data import DataLoader

ACTION_NAMES = ["shoot", "pass", "drive", "hold"]


@torch.no_grad()
def quick_eval(model, ds, device, batch_size: int = 256) -> Dict:
    model.eval()
    dl = DataLoader(ds, batch_size=batch_size, num_workers=4)
    ys, ps, ts, tps = [], [], [], []
    ade_tot, ade_n = 0.0, 0
    with torch.autocast("cuda", dtype=torch.bfloat16):
        for b in dl:
            X = b["X"].to(device); R = b["R"].to(device)
            mask = b["mask"].to(device); vis = b["vis"].to(device)
            out = model(X, R, mask, vis)
            p = out["action_logits"].float().softmax(-1)
            ys.append(b["y_action"].numpy()); ps.append(p.cpu().numpy())
            keep = b["y_action"] == 1
            if keep.any():
                ts.append(b["y_target"][keep].numpy())
                tps.append(out["target_logits"][keep.to(device)].float()
                           .softmax(-1).cpu().numpy())
            tv = b["traj_valid"][:, 0]
            if tv.sum() > 0:
                pred = out["traj"].float().cpu()
                true = b["y_traj"][:, 0]
                ade_tot += float(((pred - true).norm(dim=-1) * tv).sum())
                ade_n += float(tv.sum())
    y = np.concatenate(ys); p = np.concatenate(ps)
    pred = p.argmax(-1)
    acc = float((pred == y).mean())
    f1 = _macro_f1(y, pred, len(ACTION_NAMES))
    res = {"acc": round(acc, 4), "macro_f1": round(f1, 4), "n": len(y)}
    if ts:
        t = np.concatenate(ts); tp = np.concatenate(tps)
        valid = t >= 0
        if valid.any():
            rank = (tp[valid].argsort(-1)[:, ::-1]
                    == np.expand_dims(t[valid], -1)).argmax(-1) + 1
            res["target_top1"] = round(float((rank == 1).mean()), 4)
            res["target_top2"] = round(float((rank <= 2).mean()), 4)
            res["target_mrr"] = round(float((1.0 / rank).mean()), 4)
    if ade_n:
        res["actor_ade_ft"] = round(ade_tot / ade_n, 3)
    res.update(calibration(p, y))
    model.train()
    return res


def _macro_f1(y, pred, k) -> float:
    f1s = []
    for c in range(k):
        tp = ((pred == c) & (y == c)).sum()
        fp = ((pred == c) & (y != c)).sum()
        fn = ((pred != c) & (y == c)).sum()
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1s.append(2 * prec * rec / max(1e-9, prec + rec))
    return float(np.mean(f1s))


def calibration(p: np.ndarray, y: np.ndarray, n_bins: int = 10) -> Dict:
    """Top-1 confidence calibration: ECE + Brier (multiclass, full-vector)."""

    conf = p.max(-1)
    corr = (p.argmax(-1) == y).astype(np.float64)
    ece = 0.0
    for i in range(n_bins):
        lo, hi = i / n_bins, (i + 1) / n_bins
        m = (conf > lo) & (conf <= hi)
        if m.sum() == 0:
            continue
        ece += m.mean() * abs(corr[m].mean() - conf[m].mean())
    onehot = np.eye(p.shape[-1])[y]
    brier = float(((p - onehot) ** 2).sum(-1).mean())
    return {"ece_top1": round(float(ece), 4), "brier": round(brier, 4)}


def reliability_rows(p: np.ndarray, y: np.ndarray, n_bins: int = 10):
    conf = p.max(-1)
    corr = (p.argmax(-1) == y).astype(np.float64)
    rows = []
    for i in range(n_bins):
        lo, hi = i / n_bins, (i + 1) / n_bins
        m = (conf > lo) & (conf <= hi)
        if m.sum():
            rows.append({"bin": f"{lo:.1f}-{hi:.1f}", "n": int(m.sum()),
                         "conf": round(float(conf[m].mean()), 3),
                         "acc": round(float(corr[m].mean()), 3)})
    return rows
