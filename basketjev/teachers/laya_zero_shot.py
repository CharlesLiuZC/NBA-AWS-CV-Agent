"""LAYA zero-shot benchmark (v2 Phase P3 / §50).

Same game-level split as BasketJEV; same Gold val/test games; compact
BasketballDecisionState from the same [T0-2s, T0] windows (compiler
template bds-v1). Choice primitive only per v2 §4.

Usage (laya conda env, inside /root/basketjev_repo):
  python -m basketjev.teachers.laya_zero_shot --n 800 --subset test
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from basketjev.data.decision_samples import SampleBatch
from basketjev.data.splits import load_split
from basketjev.teachers.laya_state_compiler import compile_window

QUESTIONS = {
    "next_action": {
        "type": "choice",
        "instructions": ("Choose the player's most likely immediate "
                         "basketball action."),
        "criteria": {
            "shoot": "attempt a shot",
            "pass": "pass the ball to a teammate",
            "drive": "attack the rim while keeping possession",
            "hold": "keep possession without an immediate shot, pass, or drive",
        },
    }
}
ACTIONS = ["shoot", "pass", "drive", "hold"]


def build_states(data_root: Path, games, n: int, seed: int = 0):
    """Stratified sample of decision windows -> (states, labels, refs)."""
    rng = np.random.default_rng(seed)
    by_class = {a: [] for a in range(4)}
    metas = {a: [] for a in range(4)}
    for gid in games:
        p = data_root / "decision_v1" / "decision" / f"game_{gid}.npz"
        cp = data_root / "canonical" / f"{gid}.parquet"
        if not p.exists() or not cp.exists():
            continue
        b = SampleBatch.load(p)
        g = pd.read_parquet(cp)
        for i, m in enumerate(b.meta):
            ya = int(b.y_action[i])
            if len(by_class[ya]) < 4000:
                by_class[ya].append((g, m))
                metas[ya].append((m, ya))
    per_class = max(1, n // 4)
    states, labels, refs = [], [], []
    for ya in range(4):
        pool = by_class[ya]
        if not pool:
            continue
        pick = rng.choice(len(pool), size=min(per_class, len(pool)),
                          replace=False)
        for j in pick:
            g, m = pool[j]
            st = compile_window(g, m["moment_idx"], m["actor_id"])
            if st is None:
                continue
            states.append(json.dumps(st, ensure_ascii=False))
            labels.append(ya)
            refs.append(f'{m.get("game_id")}-{m["moment_idx"]}')
    return states, np.array(labels), refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="/root/autodl-tmp/datasets")
    ap.add_argument("--subset", default="test", choices=["val", "test"])
    ap.add_argument("--n", type=int, default=800)
    ap.add_argument("--out", default="/root/autodl-tmp/reports/laya_zero_shot.json")
    ap.add_argument("--model-dir", default=None,
                    help="local checkpoint dir (fine-tuned); default = upstream typed-decisions")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    import laya

    split = load_split(Path(args.data_root) / "decision_v1" / "split.json")
    games = split[args.subset]
    states, y, refs = build_states(Path(args.data_root), games,
                                   20 if args.probe else args.n)
    print(f"states={len(states)} subset={args.subset}")

    t0 = time.time()
    if args.model_dir:
        runner = laya.load(args.model_dir, device="cuda")
    else:
        runner = laya.load("convaiinnovations/laya", subfolder="typed-decisions",
                           device="cuda")
    print(f"model loaded in {time.time()-t0:.1f}s")

    t1 = time.time()
    res = laya.decide_batch(runner, states, questions=QUESTIONS,
                            return_details=True)
    dt = time.time() - t1
    print(f"inference {dt:.1f}s ({len(states)/dt:.1f} samples/s)")

    # probe output structure first
    r0 = res[0]
    print("DecisionResult fields:", [a for a in dir(r0) if not a.startswith("_")])
    print("first result:", str(r0)[:400])
    if args.probe:
        return

    # answer extraction (probe-verified structure):
    #   r.values["next_action"]["choice"] / ["probabilities"]
    def answer_of(r):
        v = r.values.get("next_action", {})
        c = v.get("choice", "unknown") if isinstance(v, dict) else "unknown"
        c = str(c).strip().lower()
        for a in ACTIONS:
            if a in c:
                return a
        return "unknown"

    def probs_of(r):
        v = r.values.get("next_action", {})
        p = v.get("probabilities") if isinstance(v, dict) else None
        if isinstance(p, dict):
            return [float(p.get(a, 0.0)) for a in ACTIONS]
        return None

    from basketjev.eval.metrics import calibration, _macro_f1

    preds = [answer_of(r) for r in res]
    pred_idx = np.array([ACTIONS.index(p) if p in ACTIONS else -1
                         for p in preds])
    acc = float((pred_idx == y).mean())
    f1 = _macro_f1(y, pred_idx, 4)
    unknown_rate = float((pred_idx < 0).mean())

    rows_p = [probs_of(r) for r in res]
    cal = {}
    if all(p is not None for p in rows_p):
        P = np.array(rows_p)
        P = P / np.clip(P.sum(-1, keepdims=True), 1e-9, None)
        cal = calibration(P, y)

    report = {
        "model": (args.model_dir or
                  "convaiinnovations/laya typed-decisions (zero-shot)"),
        "subset": args.subset,
        "n": int(len(y)),
        "state_template": "bds-v1",
        "acc": round(acc, 4),
        "macro_f1": round(f1, 4),
        "unknown_rate": round(unknown_rate, 4),
        "calibration": cal,
        "inference_s": round(dt, 1),
        "samples_per_s": round(len(states) / dt, 1),
        "t0_semantics": "action-onset frame (same as BasketJEV benchmark)",
    }
    Path(args.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    print("LAYA_ZERO_SHOT_DONE", args.out)


if __name__ == "__main__":
    main()
