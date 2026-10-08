# -*- coding: utf-8 -*-
"""Seed-variance summary for auto_night2 Stage B.

Reads evaln_v2_s*.json / evaln_v3b_s*.json, reports mean±std per arch
and a Welch t-test (v3B vs v2) on acc and macro_f1. Pure stdlib.
"""
import glob
import json
import math


def load(pat):
    out = []
    for p in sorted(glob.glob(pat)):
        try:
            d = json.load(open(p))
            out.append({"seed_file": p, "acc": d["acc"], "macro_f1": d["macro_f1"],
                        "ece": d.get("calibration", {}).get("ece_top1")})
        except Exception as e:
            out.append({"seed_file": p, "error": str(e)[:120]})
    return out


def stats(xs):
    if not xs:
        return None
    n = len(xs)
    m = sum(xs) / n
    v = sum((x - m) ** 2 for x in xs) / max(1, n - 1)
    return {"n": n, "mean": m, "std": math.sqrt(v), "min": min(xs), "max": max(xs)}


def welch_t(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1)
    vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se2 = va / len(a) + vb / len(b)
    if se2 == 0:
        return {"t": 0.0, "df": 0, "note": "zero_variance"}
    t = (mb - ma) / math.sqrt(se2)
    df = se2 ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
    return {"t": t, "df": df}


v2 = load("/root/autodl-tmp/reports/evaln_v2_s*.json")
v3 = load("/root/autodl-tmp/reports/evaln_v3b_s*.json")
a2 = [r["acc"] for r in v2 if "acc" in r]
a3 = [r["acc"] for r in v3 if "acc" in r]
f2 = [r["macro_f1"] for r in v2 if "macro_f1" in r]
f3 = [r["macro_f1"] for r in v3 if "macro_f1" in r]

print("== SEED VARIANCE REPORT (v2 vs V3-B, same split same budget) ==")
print(f"v2   runs={len(a2)} acc={stats(a2)}")
print(f"     macroF1={stats(f2)}")
print(f"v3B  runs={len(a3)} acc={stats(a3)}")
print(f"     macroF1={stats(f3)}")
print("Welch t (v3B - v2): acc =", welch_t(a2, a3))
print("Welch t (v3B - v2): macroF1 =", welch_t(f2, f3))
verdict = "INSUFFICIENT_RUNS" if len(a2) < 3 or len(a3) < 3 else (
    "V3B_SIGNIFICANT" if (welch_t(a2, a3) or {}).get("t", 0) > 2 else "V3B_NOT_SIGNIFICANT_SINGLE_SEED_KEEP_FOR_FREE")
print("VERDICT:", verdict)
for r in v2 + v3:
    print(" ", r.get("seed_file", "?").split("/")[-1], r.get("acc", r.get("error", "?")),
          r.get("macro_f1", ""))
