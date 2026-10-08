"""Export decision samples to LAYA fine-tune JSONL ({state, questions, gold}).

Silver + weak tiers only per v2 §11 (Gold eval never trains). Same
game-level split as BasketJEV so the comparison is fair.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from basketjev.data.decision_samples import SampleBatch
from basketjev.data.splits import load_split
from basketjev.teachers.laya_state_compiler import compile_window
from basketjev.teachers.laya_zero_shot import QUESTIONS, ACTIONS


def export(data_root: Path, subset: str, out: Path, per_game_cap: int = 700,
           seed: int = 0):
    rng = np.random.default_rng(seed)
    split = load_split(data_root / "decision_v1" / "split.json")
    n = 0
    with open(out, "w", encoding="utf-8") as f:
        for gid in split[subset]:
            p = data_root / "decision_v1" / "decision" / f"game_{gid}.npz"
            cp = data_root / "canonical" / f"{gid}.parquet"
            if not p.exists() or not cp.exists():
                continue
            b = SampleBatch.load(p)
            g = pd.read_parquet(cp)
            idx = list(range(len(b.meta)))
            rng.shuffle(idx)
            idx = idx[:per_game_cap]
            for i in idx:
                m = b.meta[i]
                ya = int(b.y_action[i])
                st = compile_window(g, m["moment_idx"], m["actor_id"])
                if st is None:
                    continue
                f.write(json.dumps({
                    "state": json.dumps(st, ensure_ascii=False),
                    "questions": QUESTIONS,
                    # laya/train.py target_from_gold expects
                    # {qid: {"probabilities": {label: prob}}} (docs/finetune.md)
                    "gold": {"next_action": {"probabilities": {
                        a: (1.0 if a == ACTIONS[ya] else 0.0)
                        for a in ACTIONS}}},
                }, ensure_ascii=False) + "\n")
                n += 1
    print(f"exported {n} rows -> {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default="/root/autodl-tmp/datasets")
    ap.add_argument("--subset", choices=["train", "val"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cap", type=int, default=700)
    a = ap.parse_args()
    export(Path(a.data_root), a.subset, Path(a.out), a.cap)
