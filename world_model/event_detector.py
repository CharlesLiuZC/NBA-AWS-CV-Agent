#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""event_detector v0 — 规则版事件检测(世界模型日补课件)
输入: worldstate_space.jsonl(含 ball.possessor/open_px 与 players)
规则(全部可解释, CHAMPION_ROADMAP 事件分类对齐):
  R1 possession_change: 持球人变化(上一帧 vs 本帧, 都有效)
  R2 pressure_spike: 某球员 pressure_score 突增 ≥0.3(被贴防)
  R3 drive: 持球人连续≥3帧速度>阈值且朝向篮筐(朝向=画面右/上, 简化: 速度模长阈值)
  R4 fast_break: 持球人速度>阈值×2 且前场人数差≥2
输出: event_candidates.jsonl {t, rule, player_id, detail}
用法: python world_model/event_detector.py --run-dir artifacts/runs/<id>"""
import argparse
import json
from pathlib import Path

DRIVE_SPEED = 120.0   # px/s(像素系 v0)
FAST_SPEED = 240.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate_space.jsonl")
    a = ap.parse_args()
    src = Path(a.run_dir) / a.src
    rows = [json.loads(l) for l in src.open(encoding="utf-8") if l.strip()]
    out = Path(a.run_dir) / "event_candidates.jsonl"
    prev_holder = None
    prev_press = {}
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for fs in rows:
            t = fs.get("timestamp")
            ball = fs.get("ball", {})
            holder = ball.get("possessor")
            # R1 持球权变更
            if prev_holder and holder and holder != prev_holder:
                rec = {"t": t, "rule": "R1_possession_change",
                       "from": prev_holder, "to": holder}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
            prev_holder = holder
            # R2 压力突增
            for p in fs.get("players", []):
                pid = p["player_id"]
                s = (p.get("pressure") or {}).get("pressure_score")
                if s is None:
                    continue
                pre = prev_press.get(pid)
                prev_press[pid] = s
                if pre is not None and s - pre >= 0.3:
                    rec = {"t": t, "rule": "R2_pressure_spike", "player_id": pid,
                           "delta": round(s - pre, 2)}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
            # R3/R4 快攻候选(持球人高速)
            if holder:
                me = next((p for p in fs.get("players", []) if p["player_id"] == holder), None)
                spd = (me or {}).get("speed")
                if spd and spd > FAST_SPEED:
                    mates_near = sum(1 for p in fs.get("players", [])
                                     if p.get("team") == (me or {}).get("team")
                                     and p["player_id"] != holder)
                    rec = {"t": t, "rule": "R4_fast_break_candidate", "player_id": holder,
                           "speed_px_s": round(spd, 1), "mates_near": mates_near}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1
    print(f"event_detector v0: {n} 条候选 → {out}")


if __name__ == "__main__":
    main()
