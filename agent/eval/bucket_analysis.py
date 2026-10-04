#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""eval 分桶分析(P0-5):按案例类型分桶出弱项表 → learning proposals 素材

桶定义(案例 id 前缀):
  make/miss/引力 → 动作描述桶 · 真实run → 时序覆盖桶 · 诚实边界 → 反编造桶
输入: agent/eval/results/latest.json(单文件汇总) + 可选 run-*.jsonl
输出: stdout 弱项表(桶×得分/失败标签聚合)
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
latest = json.loads((HERE / "results" / "latest.json").read_text(encoding="utf-8"))
cases = {}
cf = HERE / "cases.jsonl"
if cf.exists():
    for line in cf.read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            cases[c["id"]] = c

BUCKETS = [
    (r"c[123]", "基础动作桶(make/miss/区域)"),
    (r"c4", "时序覆盖桶(真实run全序列)"),
    (r"c5", "反编造桶(诚实边界)"),
]


def bucket_of(cid):
    for pat, name in BUCKETS:
        if re.search(pat, cid):
            return name
    return "其他"


rows = latest.get("results") or latest.get("cases") or []
if not rows and (HERE / "results").glob("run-*.jsonl"):
    f = sorted((HERE / "results").glob("run-*.jsonl"))[-1]
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]

agg = defaultdict(lambda: {"n": 0, "pass": 0, "score": [], "failed_tags": defaultdict(int)})
for r in rows:
    b = bucket_of(r.get("case_id", ""))
    a = agg[b]
    a["n"] += 1
    a["pass"] += 1 if r.get("pass") else 0
    a["score"].append(r.get("score", 0))
    for f_ in r.get("failed", []) or []:
        a["failed_tags"][str(f_)[:60]] += 1

print(f"评测时间戳: {latest.get('ts', '?')}  总均分: {latest.get('avg')}")
print(f"{'桶':<28}{'案例':>4}{'通过':>4}{'均分':>7}  失败标签TOP")
weak = []
for b, a in agg.items():
    avg_s = sum(a["score"]) / len(a["score"]) if a["score"] else 0
    top_fail = sorted(a["failed_tags"].items(), key=lambda x: -x[1])[:3]
    print(f"{b:<28}{a['n']:>4}{a['pass']:>4}{avg_s:>7.1f}  {top_fail if top_fail else '—'}")
    if avg_s < 10 or a["pass"] < a["n"]:
        weak.append((b, avg_s, top_fail))
if weak:
    print("\n弱项(入 learning proposals 素材):")
    for b, s, tf in weak:
        print(f"  - {b}: 均分{s:.1f} 失败{tf}")
else:
    print("\n全桶满分,暂无弱项——建议扩充案例数(当前 {} 条)提升区分度".format(len(rows)))
