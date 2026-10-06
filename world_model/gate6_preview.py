#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gate6 预演 v2 — 真实持球权切换 → PlayerAgent 决策(top3+DV) + 跨度窗口 SCV
v1 病灶: SCV 用相邻帧 field[i-1] vs field[i] 对比,恒 0(网格几乎不动)。
v2 修复: SCV = 场均值(switch 后 2s±窗口末) − 场均值(switch 当帧)——量"接球后打开发空间"。
过滤: --live-from 起为真实比赛段(默认 3300s;3240-3300 热身 avg_players 仅 2-3)。
输入: worldstate_space.jsonl(需 space.field + ball.possessor)
输出: gate6_preview.jsonl(按 |SCV| 排序 top N: 决策 top3+DV+best_pass+SCV+叙事要点)"""
import json
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from player_agent import decide  # noqa: E402
from value import creation_value  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", default="artifacts/runs/20261002-164143-0362da728ad6")
    ap.add_argument("--in", dest="src", default="worldstate_space.jsonl")
    ap.add_argument("--top", type=int, default=5, help="输出 |SCV| 最大的 N 个切换")
    ap.add_argument("--live-from", type=float, default=3300.0,
                    help="真实比赛段起点秒(热身过滤);0=不过滤")
    ap.add_argument("--win-s", type=float, default=2.0,
                    help="SCV 发展窗口:switch→窗口末的最小间隔秒")
    a = ap.parse_args()
    rd = Path(a.run_dir)
    rows = [json.loads(l) for l in (rd / a.src).open(encoding="utf-8") if l.strip()]
    out = rd / "gate6_preview.jsonl"

    live = [k for k, r in enumerate(rows)
            if not a.live_from or r["timestamp"] >= a.live_from]
    print(f"帧总数 {len(rows)} | 真实段(t>={a.live_from}) {len(live)} 帧", flush=True)

    # 持球权切换(真实段内;裁判持有=死球/掷界外,不入决策素材)
    switches = []
    prev_holder = None
    for k in live:
        fs = rows[k]
        h = (fs.get("ball") or {}).get("possessor")
        if h and prev_holder and h != prev_holder:
            team = next((p.get("team") for p in fs.get("players", [])
                         if p["player_id"] == h), None)
            if team != "REF":
                switches.append((k, prev_holder, h))
        if h:
            prev_holder = h
    print(f"持球权切换(真实段,剔除裁判): {len(switches)} 个", flush=True)

    picked = []
    for si, (k, frm, to) in enumerate(switches):
        fs = rows[k]
        f_before = (fs.get("space") or {}).get("field")
        # 窗口末 = min(下一切换帧, 首个 t>=t_k+win_s 的帧);跨度<1s 的丢弃
        nxt = switches[si + 1][0] if si + 1 < len(switches) else live[-1]
        j = nxt
        for kk in live:
            if rows[kk]["timestamp"] >= fs["timestamp"] + a.win_s:
                j = min(nxt, kk)
                break
        span = rows[j]["timestamp"] - fs["timestamp"]
        f_after = (rows[j].get("space") or {}).get("field") if j > k else None
        scv = creation_value(f_before, f_after) if (f_before and f_after and span >= 1.0) else None

        d = decide(fs, to) or {}
        holder_team = next((p.get("team") for p in fs.get("players", [])
                            if p["player_id"] == to), None)
        picked.append({"t": round(fs["timestamp"], 2), "holder": to,
                       "holder_team": holder_team,
                       "policy": d.get("policy"), "top3": d.get("top3"),
                       "dv": (d.get("value") or {}).get("dv"),
                       "best_pass": (d.get("value") or {}).get("best_pass"),
                       "decision_skip": d.get("skip"),
                       "scv": scv, "scv_span_s": round(span, 2) if scv is not None else None})

    # Gate6=决策叙事素材:仅保留"活球且决策真正跑出"的切换(死球/低置信帧进不了 top)
    valid = [p for p in picked if p["scv"] is not None and p.get("policy")]
    valid.sort(key=lambda p: -abs(p["scv"]))
    tops = valid[: a.top]
    with out.open("w", encoding="utf-8") as f:
        for p in tops:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"Gate6 预演 v2: 切换 {len(switches)} | SCV 有效 {len(valid)} → top{a.top} 落盘 {out}",
          flush=True)
    for p in tops:
        print(json.dumps(p, ensure_ascii=False)[:240], flush=True)


if __name__ == "__main__":
    main()
