#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mm_pairs 质量抽查:对齐统计+分桶样例(AutoDL 上跑)"""
import json
import sys

rows = [json.loads(l) for l in open(sys.argv[1] if len(sys.argv) > 1 else
                                    "/root/autodl-tmp/datasets/pairs/mm_pairs.jsonl", encoding="utf-8")]
sc = [r for r in rows if r["scene"]]
n_ev = sum(1 for r in rows if r["cv_event"])
print(f"总{len(rows)} 挂画面{len(sc)}({len(sc)/len(rows):.0%}) 挂事件{n_ev}")

print("\n--- 高激烈度样例(excitement>=3, 文字-画面一致性人审) ---")
hi = [r for r in sc if str(r["scene"].get("excitement", "")).isdigit() and int(r["scene"]["excitement"]) >= 3]
for r in hi[:3]:
    print(f"t={r['t_start']:.1f}s | 文字: {r['text'][:40]}")
    print(f"  副语言: {' '.join(r['para_tags'])}")
    s = r["scene"]
    print(f"  画面: {s['shot_type']}/{s['court_zone']}/{s['action']}/exc={s['excitement']}/进攻方={s.get('offense')}")

print("\n--- 比赛画面段(wide/follow+明确球区) ---")
ct = [r for r in sc if r["scene"]["shot_type"] in ("wide", "follow", "wide全景")
      and r["scene"]["court_zone"] not in ("off-court", "unknown")]
for r in ct[:3]:
    print(f"t={r['t_start']:.1f}s | {r['text'][:36]} | {' '.join(r['para_tags'][:3])} | "
          f"{r['scene']['court_zone']}/{r['scene']['action']}")

print("\n--- CV事件挂载样例 ---")
ev = [r for r in rows if r["cv_event"]]
for r in ev[:3]:
    print(f"t={r['t_start']:.1f}s | {r['text'][:32]} | event={r['cv_event']}")

print("\n--- 演播室段 vs 比赛段分布(30s粒度画面标签聚合) ---")
import collections
seg = collections.Counter()
for r in sc:
    st = r["scene"]["shot_type"]
    seg["演播室/其他" if st in ("other", "closeup", "bench", "scoreboard") else "比赛画面"] += 1
print(dict(seg))
