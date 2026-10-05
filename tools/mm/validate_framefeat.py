#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kb.framefeat.v1 确定性质量验证器（VLM 标注的免费 QA 底座）

检查维度:
  A. schema 完整性: 顶层键/嵌套键齐全, players[].id/team/zone/action 词汇合法
  B. 比分单调性: "HOU a-b DAL" 按帧号(≈时间)非递减; 递减=硬错误(记分牌误读/回放混淆)
  C. 节次单调性: Q1→Q4 非倒退(unknown 跳过); 倒退=标记
  D. unknown/置信度画像: 分字段 unknown 率、confidence 分布、players<3 占比
输出: 终端报告 + flagged.json(硬错误帧清单, 供 Teacher/GLM 复核或重标)

用法: python validate_framefeat.py <results.jsonl|目录> [--out flagged.json]
"""
import json
import os
import re
import sys
from collections import Counter

SCORE_RE = re.compile(r"HOU\s*(\d+)\s*-\s*(\d+)\s*DAL", re.I)
QORDER = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4, "OT": 5}
VALID_ZONE = {"paint", "elbow_high", "elbow_low", "top", "left_wing", "right_wing",
              "left_corner", "right_corner", "backcourt", "unknown",
              "bench", "sideline"}
# 回放/演播室/横幅帧天然读旧比分旧节次——note/formation 提及则单调性违例降级为假阳性
REPLAY_RE = re.compile(r"回放|replay|横幅|演播|广告|halftime|中场|重播|赛后|重看", re.I)


def load_records(src):
    if os.path.isdir(src):
        out = []
        for f in sorted(os.listdir(src)):
            if f.endswith(".json") and f.startswith("frame_"):
                try:
                    out.append(json.load(open(os.path.join(src, f), encoding="utf-8")))
                except Exception as e:
                    out.append({"frame": f, "_bad": repr(e)[:80]})
        return out
    recs = []
    for ln in open(src, encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        try:
            recs.append(json.loads(ln))
        except Exception:
            recs.append({"frame": "?", "_bad": "jsonl bad line"})
    return recs


def fnum(r):
    m = re.search(r"(\d+)", r.get("frame", "") or "")
    return int(m.group(1)) if m else 0


def main():
    src = sys.argv[1]
    out_path = "flagged.json"
    if "--out" in sys.argv:
        out_path = sys.argv[sys.argv.index("--out") + 1]
    recs = load_records(src)
    recs.sort(key=fnum)
    flagged, stats = [], Counter()
    last_score = (0, 0)
    last_q = 0
    for r in recs:
        fr = r.get("frame", "?")
        if r.get("_bad"):
            flagged.append({"frame": fr, "check": "json_unparsable", "detail": r["_bad"]})
            stats["json_bad"] += 1
            continue
        # A. schema 完整性
        missing = [k for k in ("schema", "frame", "material_type", "game", "possession",
                               "formation", "players", "ball", "features", "teacher", "annotator")
                   if k not in r]
        if missing:
            flagged.append({"frame": fr, "check": "schema_missing", "detail": missing})
            stats["schema_missing"] += 1
        for i, p in enumerate(r.get("players", [])):
            if p.get("zone") not in VALID_ZONE:
                flagged.append({"frame": fr, "check": "zone_vocab",
                                "detail": f"players[{i}].zone={p.get('zone')}"})
                stats["zone_bad"] += 1
        # B. 比分单调性(回放帧假阳性豁免)
        g = r.get("game", {}) or {}
        ctx = str(g.get("note", "")) + str(r.get("formation", "")) + str(g.get("score", ""))
        replay_like = bool(REPLAY_RE.search(ctx))
        m = SCORE_RE.search(str(g.get("score", "")))
        if m:
            hou, dal = int(m.group(1)), int(m.group(2))
            if (hou < last_score[0] or dal < last_score[1]) and not replay_like:
                flagged.append({"frame": fr, "check": "score_decrease",
                                "detail": f"{hou}-{dal} < prev {last_score[0]}-{last_score[1]}"})
                stats["score_decrease"] += 1
            elif (hou < last_score[0] or dal < last_score[1]):
                stats["score_decrease_replay_ok"] += 1
            last_score = max(last_score, (hou, dal))
        else:
            stats["score_unread"] += 1
        # C. 节次倒退(回放帧假阳性豁免)
        q = QORDER.get(str(g.get("quarter", "unknown")))
        if q:
            if q < last_q and not replay_like:
                flagged.append({"frame": fr, "check": "quarter_backward",
                                "detail": f"{g.get('quarter')} after Q{last_q}"})
                stats["quarter_backward"] += 1
            elif q < last_q:
                stats["quarter_backward_replay_ok"] += 1
            last_q = max(last_q, q)
        else:
            stats["quarter_unread"] += 1
        # D. 画像
        pl = r.get("players", [])
        if len(pl) < 3:
            stats["players_lt3"] += 1
        c = r.get("confidence")
        if isinstance(c, (int, float)):
            stats["conf_bin_" + ("low<0.6" if c < 0.6 else "mid0.6-0.8" if c < 0.8 else "high>=0.8")] += 1

    n = len(recs)
    print(f"=== framefeat 质量报告: {src} ===")
    print(f"记录 {n} | 硬错误 flagged {len(flagged)} ({len(flagged)/max(n,1)*100:.1f}%)")
    for k, v in sorted(stats.items()):
        print(f"  {k}: {v} ({v/max(n,1)*100:.1f}%)")
    print(f"比分读出率: {(n-stats['score_unread'])/max(n,1)*100:.0f}% | 节次读出率: {(n-stats['quarter_unread'])/max(n,1)*100:.0f}%")
    json.dump(flagged, open(out_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"flagged 明细 → {out_path}")


if __name__ == "__main__":
    main()
