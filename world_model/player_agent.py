#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""player_agent v0 — PlayerObservation(严格可见性裁剪)+ Rule Policy(CHAMPION_ROADMAP 10/7 前置)
纪律:Agent 只读局部可观测信息,严禁喂全局真值(手册 §4.1);高级模型必有 Rule fallback(纪律#8)。

PlayerObservation: 从 FrameState 裁剪出第 i 人的可见世界
  Self/Ball(近邻近似)/VisibleTeammates+Opponents(attention_cone 夹角≤90°=peripheral 内)/
  LocalSpace(半径 R 内空间)/LocalPressure/PassingWindows(视线内队友+距离)/GameContext
RulePolicy: 持球动作概率(规则版): open_shot→shoot / corner_open→pass_corner / pressure>θ→pass_best ...
输出: {"observation": {...}, "policy": {action: prob}, "top3": [...]}"""
import json
from pathlib import Path
import math

from value import value_action, decision_value  # noqa: E402


def _dist(a, b):
    pa = a.get("pose", {}).get("hip_mid", {}).get("xy")
    pb = b.get("pose", {}).get("hip_mid", {}).get("xy")
    if not (pa and pb):
        return None
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def _deg(p_from, p_to):
    a = p_from.get("pose", {}).get("hip_mid", {}).get("xy")
    b = p_to.get("pose", {}).get("hip_mid", {}).get("xy")
    if not (a and b):
        return None
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 360


def observation(fs, pid, R_px=600):
    """从 FrameState 构造第 pid 名球员的局部可观测(严格裁剪)"""
    players = fs.get("players", [])
    me = next((p for p in players if p["player_id"] == pid), None)
    if me is None:
        return None
    cone = me.get("attention_cone") or {}
    center = cone.get("center_deg")
    others = [p for p in players if p["player_id"] != pid]
    vis_t, vis_o = [], []
    for o in others:
        d = _dist(me, o)
        if d is None or d > R_px:
            continue
        if center is not None:
            ang = _deg(me, o)
            if ang is not None:
                rel = abs((ang - center + 180) % 360 - 180)
                if rel > cone.get("peripheral", 90):
                    continue  # 视锥外=不可观测(纪律:不喂全局真值)
        item = {"player_id": o["player_id"], "team": o.get("team"), "dist_px": round(d, 1),
                "open_px": (o.get("pressure") or {}).get("open_px")}
        if o.get("team") == me.get("team"):
            vis_t.append(item)
        else:
            item["pressure_toward_me"] = round(o.get("pressure", {}).get("pressure_score") or 0, 3)
            vis_o.append(item)
    nearest = min(vis_o, key=lambda x: x["dist_px"]) if vis_o else None
    return {
        "self": {"player_id": pid, "team": me.get("team"),
                 "speed_px_s": me.get("speed"),
                 "head_heading": me.get("orientation", {}).get("head_heading"),
                 "possession": me.get("possession", False)},
        "ball_nearby": None,  # ball tracking v0 未接,N/A 不编造
        "visible_teammates": sorted(vis_t, key=lambda x: x["dist_px"]),
        "visible_opponents": sorted(vis_o, key=lambda x: x["dist_px"]),
        "nearest_defender": nearest,
        "local_pressure": round(nearest["pressure_toward_me"], 3) if nearest else 0.0,
        "game": fs.get("game", {}),
        "attention_center": center,
    }


def rule_policy(obs):
    """规则版持球决策概率(v0,可解释,是 learned/JEV 的 fallback 地基)"""
    if not obs["self"]["possession"]:
        return {"hold": 1.0}
    press = obs["local_pressure"]
    mates = obs["visible_teammates"]
    opps = obs["visible_opponents"]
    open_mates = [m for m in mates if m["dist_px"] > 250]
    p = {}
    if press < 0.25:
        p["shoot"] = 0.45
        p["drive"] = 0.35
    elif press < 0.55:
        p["drive"] = 0.30
        p["pass_best"] = 0.40
        p["shoot"] = 0.20
    else:
        p["pass_best"] = 0.65
        p["reset"] = 0.25
    if open_mates and press >= 0.25:
        p["pass_open"] = 0.30
    tot = sum(p.values())
    p = {k: round(v / tot, 3) for k, v in p.items()}
    top3 = sorted(p.items(), key=lambda x: -x[1])[:3]
    return {"policy": p, "top3": top3,
            "rationale": f"pressure={press} open_mates={len(open_mates)} defenders={len(opps)}"}


def value_block(obs):
    """传球价值评估(手册 §8.3): V(best pass) − E[V(alternatives)];gravity/xfg 诚实 N/A"""
    mates = obs["visible_teammates"]
    if not mates:
        return {"best_pass": None, "dv": None, "reason": "no_visible_teammates"}
    nd = obs["nearest_defender"]
    scored = []
    for m in mates:
        v, comp = value_action(m, nd, 0.0)  # 引力边不在局部观测,按 0 计并显式声明
        scored.append({"target": m["player_id"], "dist_px": m["dist_px"], "v": v,
                       "components": comp})
    scored.sort(key=lambda x: -x["v"])
    best, alts = scored[0], scored[1:]
    dv = decision_value(best["v"], [a["v"] for a in alts]) if alts else None
    return {"best_pass": best, "pass_candidates": len(scored), "dv": dv,
            "gravity": "N/A", "xfg": "N/A(I-2 禁猜)"}


def decide(fs, pid):
    """v0.2: phase 门控——仅当"当帧看见球且置信≥0.5"才决策(花絮/暂停帧 skip)"""
    ball = fs.get("ball", {})
    fresh = (ball.get("source") == "orange_blob" and ball.get("xy")
             and (ball.get("confidence") or 0) >= 0.5)
    if not fresh:
        return {"skip": f"ball_not_fresh(conf={ball.get('confidence')},src={ball.get('source')})",
                "phase_hint": "dead_ball_or_transition"}
    obs = observation(fs, pid)
    if obs is None:
        return None
    if not obs["self"]["possession"]:
        return {"skip": "not_possessor", "observation": obs}
    return {"observation": obs, **rule_policy(obs), "value": value_block(obs)}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--graph", default="worldstate_graph.jsonl")
    ap.add_argument("--frame", type=int, default=100, help="第 N 帧(序号)")
    ap.add_argument("--pid", default=None)
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(Path(a.run_dir) / a.graph, encoding="utf-8")]
    fs = rows[min(a.frame, len(rows) - 1)]
    pid = a.pid or (fs["players"][0]["player_id"] if fs["players"] else None)
    out = decide(fs, pid)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:900])
