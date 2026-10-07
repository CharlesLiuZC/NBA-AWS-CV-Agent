"""One-shot dataset builder for H800: .7z games -> canonical -> samples.

Stages (idempotent per game; skips existing outputs):
  1. extract .7z          -> staging/<gid>.json
  2. parse + canonicalize -> canonical/<gid>.parquet
  3. decision samples     -> decision_v1/{split}/game_<gid>.npz (decision mode)
  4. pretrain samples     -> decision_v1/pretrain/game_<gid>.npz

Usage (inside basketjev conda env):
  python -m basketjev.data.build_all --raw /root/autodl-tmp/datasets/raw \
      --out /root/autodl-tmp/datasets --workers 24 --max-games 0
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from .canonicalize import canonicalize_game
from .decision_samples import build_decision_samples, causal_integrity_check
from .splits import game_level_split, save_split
from .sportvu import parse_game_json


def extract_7z(path: Path, dest: Path) -> Path:
    """Extract one game .7z into its own staging subdir; return inner json.

    Archives are named MM.DD.YYYY.AWAY.at.HOME.7z but contain the real
    game id json (e.g. 0021500391.json), so we cannot reuse the stem.
    """
    import py7zr
    dest.mkdir(parents=True, exist_ok=True)
    cands = sorted(dest.rglob("*.json"))
    if cands:
        return cands[0]
    with py7zr.SevenZipFile(path) as z:
        z.extract(dest)
    cands = sorted(dest.rglob("*.json"))
    if not cands:
        raise FileNotFoundError(f"no json inside {path.name}")
    return cands[0]


def process_one(raw_file: Path, out_root: Path, max_hold: int, seed: int,
                shift_s: float = 0.0):
    gid_raw = raw_file.stem
    staging = out_root / "staging" / gid_raw
    suffix = f"_shift{int(shift_s*1000)}" if shift_s else ""
    dec_dir = out_root / ("decision_v1" + suffix) / "decision"
    pre_dir = out_root / "decision_v1" / "pretrain"
    try:
        if raw_file.suffix == ".7z":
            j = extract_7z(raw_file, staging)
        else:
            j = raw_file
        df, q, meta = parse_game_json(j)
        if df.empty:
            return {"gid": gid_raw, "status": "empty", "moments": 0}
        gid = q.game_id  # authoritative game id from inside the json
        canonical = out_root / "canonical" / f"{gid}.parquet"
        if not canonical.exists():
            g = canonicalize_game(df)
            g.to_parquet(canonical, index=False)
        else:
            g = pd.read_parquet(canonical)

        rng = np.random.default_rng(seed)
        dbatch = None
        if not (dec_dir / f"game_{gid}.npz").exists():
            dbatch = build_decision_samples(g, mode="decision",
                                            hold_per_game=max_hold,
                                            rng=rng, shift_s=shift_s)
            if dbatch is not None:
                dbatch.save(dec_dir / f"game_{gid}.npz")
        if shift_s == 0 and not (pre_dir / f"game_{gid}.npz").exists():
            pbatch = build_decision_samples(g, mode="pretrain", rng=rng)
            if pbatch is not None:
                pbatch.save(pre_dir / f"game_{gid}.npz")
        n_dec = len(dbatch.meta) if dbatch is not None else -1
        if dbatch is not None:
            chk = causal_integrity_check(dbatch, g)
            assert chk["label_min_t_gt_feature_max_t"], f"causality {gid}"
        return {"gid": gid, "status": "ok", "moments": q.n_moments,
                "n_decision": n_dec}
    except Exception as e:  # noqa: BLE001 — per-game isolation
        return {"gid": gid_raw, "status": "error", "error": str(e)[:200]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--max-games", type=int, default=0)
    ap.add_argument("--hold-per-game", type=int, default=200)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--shift-s", type=float, default=0.0,
                    help="T0 shift-back seconds (predict-ahead ablation)")
    args = ap.parse_args()

    raw = Path(args.raw)
    out = Path(args.out)
    suffix = f"_shift{int(args.shift_s*1000)}" if args.shift_s else ""
    for sub in ("canonical", "staging",
                f"decision_v1{suffix}/decision", "decision_v1/pretrain"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    files = sorted(raw.glob("*.7z")) + sorted(raw.glob("*.json*"))
    if args.max_games:
        files = files[:args.max_games]
    print(f"games found: {len(files)}")

    t0 = time.time()
    results = []
    with cf.ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(process_one, f, out, args.hold_per_game,
                          args.seed, args.shift_s): f for f in files}
        for i, fut in enumerate(cf.as_completed(futs)):
            r = fut.result()
            results.append(r)
            if (i + 1) % 5 == 0 or i + 1 == len(futs):
                ok = sum(1 for x in results if x["status"] == "ok")
                err = sum(1 for x in results if x["status"] == "error")
                print(f"[{i+1}/{len(futs)}] ok={ok} err={err} "
                      f"elapsed={time.time()-t0:.0f}s")

    ok_games = [r["gid"] for r in results if r["status"] == "ok"]
    split = game_level_split(ok_games, seed=args.seed)
    save_split(split, out / f"decision_v1{suffix}" / "split.json")
    (out / "build_report.json").write_text(json.dumps({
        "n_ok": len(ok_games),
        "n_error": len(results) - len(ok_games),
        "errors": [r for r in results if r["status"] == "error"][:20],
        "elapsed_s": round(time.time() - t0, 1),
    }, indent=1))
    print("split:", {k: len(v) for k, v in split.items()})
    print("BUILD_DONE")


if __name__ == "__main__":
    main()
