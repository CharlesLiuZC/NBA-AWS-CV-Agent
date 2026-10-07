"""Decision fine-tuning: action + pass-target + trajectory + value.

Loss (H800 方案 §22): L = l1*mask + l2*traj + l3*action + l4*target + l5*value
Starting weights: mask 0.2 / traj 0.3 / action 1.0 / target 0.5 / value 0.5.
Label tiers weight the losses: gold 1.0 / silver 0.7 / weak 0.3.

Value target (v1 proxy, honestly named): 1.0 if the possession containing
T0 ends with a shot attempt whose ball comes within 6 ft of the rim
("likely attempt on target"), else 0.0. Computed from label side only.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as Fn
from torch.utils.data import DataLoader

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from basketjev.data.dataset import ShardDataset, list_shards
from basketjev.model import BasketJEV, BasketJEVConfig
from basketjev.train.common import (RunLogger, build_optimizer,
                                    build_scheduler, disk_guard,
                                    load_checkpoint, new_run_id,
                                    save_checkpoint, set_seed,
                                    write_manifest)

TIER_WEIGHT = {0: 1.0, 1: 0.7, 2: 0.3, 3: 0.5}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="/root/autodl-tmp/datasets/decision_v1/decision")
    ap.add_argument("--val-root", default=None)
    ap.add_argument("--mmap-dir", default=None)
    ap.add_argument("--mmap-val-dir", default=None)
    ap.add_argument("--out", default="/root/autodl-tmp/runs")
    ap.add_argument("--repo", default="/root/basketjev_repo")
    ap.add_argument("--init", required=True, help="pretrain checkpoint")
    ap.add_argument("--steps", type=int, default=8000)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--w-action", type=float, default=1.0)
    ap.add_argument("--w-target", type=float, default=0.5)
    ap.add_argument("--w-traj", type=float, default=0.3)
    ap.add_argument("--w-value", type=float, default=0.5)
    ap.add_argument("--overfit", action="store_true")
    ap.add_argument("--no-visibility", action="store_true",
                    help="ablation: feed all-visible")
    ap.add_argument("--no-graph", action="store_true",
                    help="ablation: skip graph attention layers")
    ap.add_argument("--no-pretrain", action="store_true",
                    help="ablation: random init (ignore --init)")
    ap.add_argument("--court-edges", action="store_true",
                    help="V3-B: full-matrix court-relation edge bias")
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
        if args.limit:
            shards = shards[:args.limit]
        val_shards = list_shards(Path(args.val_root), "") if args.val_root else []
        ds = ShardDataset(shards)
        vds = ShardDataset(val_shards[:4]) if val_shards else None
    print(f"samples={len(ds)}")

    cfg = {k: v for k, v in vars(args).items()}
    run_id = new_run_id("finetune")
    run_dir = Path(args.out) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    write_manifest(run_dir, run_id, cfg, Path(args.repo), Path(args.data_root),
                   args.seed, {"n_train_samples": len(ds)})
    logger = RunLogger(run_dir)

    from basketjev.model import BasketJEVConfig
    cfg_obj = BasketJEVConfig(no_visibility=args.no_visibility,
                              no_graph=args.no_graph,
                              court_edges=args.court_edges)
    model = BasketJEV(cfg_obj).to(device)
    if args.init and not args.no_pretrain:
        ck = torch.load(args.init, map_location=device, weights_only=False)
        # strict=False: V3-B court modules are new (random init) on top of
        # the v2 pretrained backbone — honest warm start, not full transfer
        model.load_state_dict(ck["model"], strict=False)
        print(f"loaded init (strict=False) {args.init}")
    elif args.no_pretrain:
        print("ablation: random init (no pretrain)")
    opt = build_optimizer(model, {"optimizer": {"lr": args.lr,
                                                "weight_decay": 0.05}})
    sched = build_scheduler(opt, {"scheduler": {"warmup_ratio": 0.05}},
                            args.steps)

    dl = DataLoader(ds, batch_size=args.batch, shuffle=True,
                    num_workers=args.workers, pin_memory=True,
                    persistent_workers=args.workers > 0,
                    prefetch_factor=4 if args.workers > 0 else None,
                    drop_last=True)

    model.train()
    step = 0
    t0 = time.time()
    ema_loss = None
    done = False
    while not done:
        for batch in dl:
            X = batch["X"].to(device, non_blocking=True)
            R = batch["R"].to(device, non_blocking=True)
            mask = batch["mask"].to(device, non_blocking=True)
            vis = batch["vis"].to(device, non_blocking=True)
            ya = batch["y_action"].to(device, non_blocking=True)
            yt = batch["y_target"].to(device, non_blocking=True)
            tier = batch["tier"].to(device, non_blocking=True)
            traj = batch["y_traj"].to(device, non_blocking=True)
            tval = batch["traj_valid"].to(device, non_blocking=True)

            with torch.autocast("cuda", dtype=torch.bfloat16):
                out = model(X, R, mask, vis)
                w = torch.tensor([TIER_WEIGHT.get(int(t), 0.5) for t in
                                  tier.cpu().numpy()], device=device)

                l_action = Fn.cross_entropy(out["action_logits"].float(), ya,
                                            reduction="none")
                l_action = (l_action * w).sum() / w.sum()

                pass_rows = (ya == 1) & (yt >= 0)
                if pass_rows.any():
                    lt = Fn.cross_entropy(out["target_logits"][pass_rows].float(),
                                          yt[pass_rows], reduction="none")
                    l_target = lt.mean()
                else:
                    l_target = torch.zeros((), device=device)

                tv = tval[:, 0]
                if tv.sum() > 0:
                    l_traj = ((out["traj"].float() - traj[:, 0]).norm(dim=-1) * tv
                              ).sum() / tv.sum() / 10.0
                else:
                    l_traj = torch.zeros((), device=device)

                # value proxy target: shot within possession -> cached in tier?
                # v1: value target not yet materialized -> head trained with
                # action-derived pseudo target disabled; keep weight 0 unless
                # y_value present in shard meta (future extension).
                l_value = torch.zeros((), device=device)

                loss = (args.w_action * l_action + args.w_target * l_target
                        + args.w_traj * l_traj + args.w_value * l_value)

            opt.zero_grad(set_to_none=True)
            loss.backward()
            gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1

            ema_loss = float(loss) if ema_loss is None \
                else 0.98 * ema_loss + 0.02 * float(loss)
            if step % 50 == 0:
                acc = (out["action_logits"].argmax(-1) == ya).float().mean()
                logger.log(step, loss=float(loss), ema=ema_loss,
                           batch_acc=float(acc), lr=sched.get_last_lr()[0],
                           grad_norm=float(gn))
                if step % 500 == 0:
                    sps = step / max(1e-9, time.time() - t0)
                    print(f"step {step} loss {ema_loss:.4f} acc {float(acc):.3f} "
                          f"({sps*args.batch:.0f} samp/s)")
            if step % 2000 == 0:
                save_checkpoint(model, opt, step,
                                run_dir / "checkpoints" / "last.pt", cfg)
            if args.overfit and step >= 300:
                done = True
                break
            if step >= args.steps:
                done = True
                break

    save_checkpoint(model, opt, step, run_dir / "checkpoints" / "last.pt", cfg)
    if vds:
        from basketjev.eval.metrics import quick_eval
        m = quick_eval(model, vds, device)
        logger.log(step, **m)
        print("FINAL", m)
    print("RUN_DONE", run_id)


if __name__ == "__main__":
    main()
