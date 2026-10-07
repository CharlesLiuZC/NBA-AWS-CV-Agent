"""Day-2 figures (user order: two ablation visualization images).

Fig 1  t0_shift_curves.png — macro-F1 / acc vs predict-ahead horizon
       for (a) models retrained at each horizon and (b) the onset-trained
       main model evaluated zero-shot on shifted windows.
Fig 2  ablation_summary.png — macro-F1 bars: Full / no-pretrain /
       no-visibility / no-graph / MLP / Rule / LAYA zero-shot.
Both are written to /root/autodl-tmp/reports/figures/.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REP = Path("/root/autodl-tmp/reports")
FIG = REP / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def load(path, key="macro_f1", default=None):
    p = REP / path
    if not p.exists():
        return default
    return json.loads(p.read_text()).get(key, default)


def main():
    # prefer the clean v3 main eval (rebuilt actor/target semantics);
    # fall back to the round-1 report when v3 is absent
    v3 = REP / "eval_main_v3.json"
    MAIN_TEST = (v3 if v3.exists() else
                 Path("/root/autodl-tmp/runs/basketjev-finetune-20261008-023828"
                      "/checkpoints/test_report.json"))
    base = json.loads(MAIN_TEST.read_text())

    # ---- Fig 1: T0 predict-ahead curves ----
    retrain_f1 = [base["macro_f1"]] + \
        [load(f"eval_shift{s}.json") for s in ("300", "500")]
    retrain_acc = [base["acc"]] + \
        [load(f"eval_shift{s}.json", "acc") for s in ("300", "500")]
    zs_f1 = [base["macro_f1"]] + \
        [load(f"eval_onset_model_on_shift{s}.json") for s in ("300", "500")]
    print("retrain_f1:", retrain_f1, "zs_f1:", zs_f1)

    fig, ax = plt.subplots(figsize=(8, 5.2), dpi=150)
    x = np.arange(3)
    w = 0.35
    b1 = ax.bar(x - w / 2, [v if v else 0 for v in retrain_f1], w,
                label="Retrained at horizon (true predict-ahead)", color="#2563eb")
    b2 = ax.bar(x + w / 2, [v if v else 0 for v in zs_f1], w,
                label="Onset-trained model, zero-shot transfer", color="#f59e0b")
    for bars in (b1, b2):
        for b in bars:
            if b.get_height() > 0:
                ax.annotate(f"{b.get_height():.3f}",
                            (b.get_x() + b.get_width() / 2, b.get_height()),
                            ha="center", va="bottom", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(["T0 = onset\n(identify)", "T0 - 0.3s", "T0 - 0.5s"])
    ax.set_ylabel("Test macro-F1 (111 held-out games)")
    ax.set_ylim(0, 1.0)
    ax.set_title("BasketJEV predict-ahead ablation: identification vs prediction\n"
                 "(labels stay the future action; features end at shifted T0)")
    ax.legend(loc="lower left", fontsize=9)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "t0_shift_curves.png")
    print("fig1 saved")

    # ---- Fig 2: ablation / baseline summary ----
    rows = [
        ("BasketJEV Full\n(pretrain+graph+vis)", base.get("macro_f1")),
        ("No pretrain\n(random init)", load("eval_nopretrain.json")),
        ("No visibility mask\n(all visible)", load("eval_novis.json")),
        ("No graph attention", load("eval_nograph.json")),
    ]
    try:
        bl = json.load(open(REP / "baselines.json"))
        rows.append(("MLP baseline", bl["mlp"]["macro_f1"]))
        rows.append(("Rule baseline", bl["rule"]["macro_f1"]))
    except Exception:
        pass
    try:
        lz = json.load(open(REP / "laya_zero_shot.json"))
        rows.append(("LAYA zero-shot", lz["macro_f1"]))
    except Exception:
        pass

    names = [r[0] for r in rows]
    vals = [r[1] if r[1] is not None else 0.0 for r in rows]
    colors = ["#2563eb" if "Full" in n else
              "#dc2626" if n.startswith("No") else "#6b7280" for n in names]

    fig2, ax2 = plt.subplots(figsize=(9.5, 5.4), dpi=150)
    bars = ax2.bar(range(len(names)), vals, color=colors)
    for b, v, raw in zip(bars, vals, [r[1] for r in rows]):
        txt = f"{v:.3f}" if raw is not None else "PENDING"
        ax2.annotate(txt, (b.get_x() + b.get_width() / 2, max(v, 0.02)),
                     ha="center", va="bottom", fontsize=9)
    ax2.axhline(0.25, color="#9ca3af", ls="--", lw=1)
    ax2.text(len(names) - 0.4, 0.255, "random (4-class)", fontsize=8,
             color="#6b7280", ha="right")
    ax2.set_xticks(range(len(names)))
    ax2.set_xticklabels(names, fontsize=8.5)
    ax2.set_ylabel("Test macro-F1")
    ax2.set_ylim(0, 1.0)
    ax2.set_title("BasketJEV module ablation + baseline ladder "
                  "(same game-level test split)")
    ax2.grid(axis="y", alpha=0.3)
    fig2.tight_layout()
    fig2.savefig(FIG / "ablation_summary.png")
    print("fig2 saved")


if __name__ == "__main__":
    main()
