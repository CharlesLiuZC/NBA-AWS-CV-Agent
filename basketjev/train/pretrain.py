"""Self-supervised pretraining: masked motion reconstruction + future
trajectory prediction on pretrain-mode SampleBatch shards.

Losses (H800 方案 §21):
  L_mask = mean |recon - X| over randomly-masked (slot, frame) tokens
  L_traj = sum ||traj_hat - traj_true||_2 over actor slot future 1s
  L_pretrain = lambda_mask * L_mask + lambda_traj * L_traj
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.dataset import ShardDataset, list_shards
from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import (RunLogger, build_optimizer,
                                    build_scheduler, disk_guard,
                                    new_run_id, save_checkpoint,
                                    set_seed, write_manifest)


def trivial_cv_baseline(ds) -> float:
    """Constant-velocity ADE on the actor slot (sanity lower bound)."""
    tot, n = 0.0, 0
    for i in range(0, min(len(ds), 500)):
        s = ds[i]
        x = s["X"][:, -1, :4]                       # [10, x,y,vx,vy]
        fut = s["y_traj"][0]                        # [10,2] per future frame
        valid = s["traj_valid"][0]
        for k in range(fut.shape[0]):
            if valid[k] <= 0:
                continue
            pred = x[0, :2] + x[0, 2:4] * 0.1 * (k + 1)
            tot += float(torch.norm(pred - fut[k]))
            n += 1
    return tot / max(1, n)


def evaluate(model, loader, device, mask_frac):
    model.eval()
    m_loss = t_loss = 0.0
    n = 0
    with torch.no_grad(), torch.autocast("cuda", dtype=torch.bfloat16):
        for batch in loader:
            X = batch["X"].to(device, non_blocking=True)
            R = batch["R"].to(device, non_blocking=True)
            mask = batch["mask"].to(device, non_blocking=True)
            vis = batch["vis"].to(device, non_blocking=True)
            traj = batch["y_traj"].to(device, non_blocking=True)
            tval = batch["traj_valid"].to(device, non_blocking=True)
            out = model(X, R, mask, vis, mask_frac=mask_frac)
            keep = out["keep_token"]
            diff = (out["recon"].float() - model.normalize_x(X)).abs()
            sel = (keep == 0) & (mask.unsqueeze(-1) > 0)
            if sel.any():
                m_loss += float(diff[sel[..., None].expand_as(diff)].sum()
                                / sel.sum() / X.shape[-1])
            tv = tval[:, 0]                          # actor-slot validity
            if tv.sum() > 0:
                t_loss += float(((out["traj"].float() - traj[:, 0])
                                 .norm(dim=-1) * tv).sum() / tv.sum())
            n += 1
    return m_loss / max(1, n), t_loss / max(1, n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="/root/autodl-tmp/datasets/decision_v1/pretrain")
    ap.add_argument("--val-root", default=None)
    ap.add_argument("--mmap-dir", default=None,
                    help="memmap dataset dir (from mmap_convert.py), overrides --data-root")
    ap.add_argument("--mmap-val-dir", default=None)
    ap.add_argument("--out", default="/root/autodl-tmp/runs")
    ap.add_argument("--repo", default="/root/basketjev_repo")
    ap.add_argument("--steps", type=int, default=20000)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--mask-frac", type=float, default=0.25)
    ap.add_argument("--lambda-mask", type=float, default=1.0)
    ap.add_argument("--lambda-traj", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0, help="cap on shards (pilot)")
    ap.add_argument("--pilot-frac", type=float, default=0.0,
                    help="use only this fraction of shards (0=all)")
    ap.add_argument("--resume", default=None)
    ap.add_argument("--overfit", action="store_true",
                    help="tiny-set overfit gate (Phase 0)")
    args = ap.parse_args()

    disk_guard()
    set_seed(args.seed)
    device = "cuda"
    if args.mmap_dir:
        from basketjev.data.dataset import MmapDataset
        ds = MmapDataset(Path(args.mmap_dir))
        vds = MmapDataset(Path(args.mmap_val_dir)) if args.mmap_val_dir else None
    else:
        shards = list_shards(Path(args.data_root), "")
        val_shards = list_shards(Path(args.val_root), "") if args.val_root else []
        if args.pilot_frac and args.pilot_frac < 1:
            k = max(1, int(len(shards) * args.pilot_frac))
            shards = shards[:k]
        if args.limit:
            shards = shards[:args.limit]
        ds = ShardDataset(shards)
        vds = ShardDataset(val_shards[:4]) if val_shards else None
    print(f"samples={len(ds)} val={len(vds) if vds else 0}")

    cfg = {k: v for k, v in vars(args).items()}
    run_id = new_run_id("pretrain")
    run_dir = Path(args.out) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    write_manifest(run_dir, run_id, cfg, Path(args.repo), Path(args.data_root),
                   args.seed, {"n_train_samples": len(ds),
                               "n_val_samples": len(vds) if vds else 0})
    logger = RunLogger(run_dir)

    model = BasketJEV(BasketJEVConfig()).to(device)
    print(f"params={model.param_count()/1e6:.1f}M")
    opt = build_optimizer(model, {"optimizer": {"lr": args.lr,
                                                "weight_decay": 0.05}})
    sched = build_scheduler(opt, {"scheduler": {"warmup_ratio": 0.05}},
                            args.steps)
    step0 = 0
    if args.resume:
        from basketjev.train.common import load_checkpoint
        step0 = load_checkpoint(args.resume, model, opt)

    dl = DataLoader(ds, batch_size=args.batch, shuffle=True,
                    num_workers=args.workers, pin_memory=True,
                    persistent_workers=args.workers > 0, prefetch_factor=4
                    if args.workers > 0 else None, drop_last=True)
    vdl = DataLoader(vds, batch_size=args.batch, num_workers=4) if vds else None

    if vds:
        cv = trivial_cv_baseline(vds)
        print(f"trivial CV ADE baseline (val): {cv:.3f} ft")
        logger.log(0, trivial_cv_ade=cv)

    model.train()
    step = step0
    t0 = time.time()
    ema = {"mask": None, "traj": None}
    done = False
    while not done:
        for batch in dl:
            X = batch["X"].to(device, non_blocking=True)
            R = batch["R"].to(device, non_blocking=True)
            mask = batch["mask"].to(device, non_blocking=True)
            vis = batch["vis"].to(device, non_blocking=True)
            traj = batch["y_traj"].to(device, non_blocking=True)
            tval = batch["traj_valid"].to(device, non_blocking=True)

            with torch.autocast("cuda", dtype=torch.bfloat16):
                out = model(X, R, mask, vis, mask_frac=args.mask_frac)
                keep = out["keep_token"]
                tgt = model.normalize_x(X)
                sel = (keep == 0) & (mask.unsqueeze(-1) > 0)
                if sel.any():
                    diff = (out["recon"].float() - tgt).abs()
                    l_mask = diff[sel.unsqueeze(-1).expand_as(diff)].sum() \
                        / sel.sum() / X.shape[-1]
                else:
                    l_mask = torch.zeros((), device=device)
                tv = tval[:, 0]
                if tv.sum() > 0:
                    l_traj = ((out["traj"].float() - traj[:, 0]).norm(dim=-1)
                              * tv).sum() / tv.sum() / 10.0  # mean per frame
                else:
                    l_traj = torch.zeros((), device=device)
                loss = args.lambda_mask * l_mask + args.lambda_traj * l_traj

            opt.zero_grad(set_to_none=True)
            loss.backward()
            gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1

            for k, v in (("mask", float(l_mask)), ("traj", float(l_traj))):
                ema[k] = v if ema[k] is None else 0.98 * ema[k] + 0.02 * v
            if step % 50 == 0:
                sps = step / max(1e-9, time.time() - t0)
                logger.log(step, loss=float(loss), mask=ema["mask"],
                           traj_ema=ema["traj"], lr=sched.get_last_lr()[0],
                           grad_norm=float(gn), samples_per_s=sps * args.batch)
                if step % 500 == 0:
                    print(f"step {step} loss {float(loss):.4f} "
                          f"mask {ema['mask']:.4f} traj {ema['traj']:.4f} "
                          f"({sps*args.batch:.0f} samp/s)")
            if step % 2000 == 0:
                save_checkpoint(model, opt, step,
                                run_dir / "checkpoints" / "last.pt", cfg)
                if vdl:
                    m, t = evaluate(model, vdl, device, args.mask_frac)
                    print(f"  val mask {m:.4f} val trajADE {t:.4f}")
                    logger.log(step, val_mask=m, val_traj_ade=t)
                    model.train()
            if args.overfit and step >= 300:
                done = True
                break
            if step >= args.steps + step0:
                done = True
                break

    save_checkpoint(model, opt, step, run_dir / "checkpoints" / "last.pt", cfg)
    if vdl:
        m, t = evaluate(model, vdl, device, args.mask_frac)
        logger.log(step, final_val_mask=m, final_val_traj_ade=t)
        print(f"FINAL val mask {m:.4f} trajADE {t:.4f}")
    print("RUN_DONE", run_id)


if __name__ == "__main__":
    main()
