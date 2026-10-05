# -*- coding: utf-8 -*-
"""v4 退火集 = mm_pairs_v53 经 xcheck 提纯(剔 contradict)后转换
判决来源: xcheck_v53_r2(3542) + xcheck_v53_r3(487) ≈87% 覆盖; 未判保守保留
"""
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
CP = HERE / "cloud_pairs"

verd = {}
for f in ["xcheck_v53_r2.jsonl", "xcheck_v53_r3.jsonl"]:
    p = CP / f
    if p.exists():
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            v = (r.get("xcheck") or {}).get("verdict")
            verd[(round(r.get("t_start", 0), 2), round(r.get("t_end", 0), 2))] = v

rows = [json.loads(l) for l in (CP / "mm_pairs_v53.jsonl").open(encoding="utf-8")]
kept, dropped, unjudged = [], 0, 0
for r in rows:
    v = verd.get((round(r.get("t_start", 0), 2), round(r.get("t_end", 0), 2)))
    if v == "contradict":
        dropped += 1
        continue
    if v is None:
        unjudged += 1
    kept.append(r)
print(f"提纯: 保留{len(kept)} 剔除contradict {dropped} 未判保留{unjudged}")

keep_set = {(round(r["t_start"], 2), round(r["t_end"], 2)) for r in kept}
# 复用 v3 转换: 从 v3_train/val 里按 (audio_t0,t1) 过滤(它们由 mm_pairs 派生, 字段对齐)
def filt(src, dst):
    n = 0
    with open(dst, "w", encoding="utf-8") as w:
        for line in (CP / src).open(encoding="utf-8"):
            r = json.loads(line)
            key = (round(r.get("audio_t0", -1), 2), round(r.get("audio_t1", -1), 2))
            if key in keep_set:
                w.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
    print(f"{dst}: {n}")
    return n

filt("v3_train.jsonl", "v4_anneal_train.jsonl")
filt("v3_val.jsonl", "v4_anneal_val.jsonl")
