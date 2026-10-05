#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""世界模型日三件 v0:pressure(压力场)/ gravity_proxy(官方范式)/ graph_builder(时空图)
输入: worldstate_cone.jsonl(已含 pose/velocity/attention_cone)
输出: worldstate_graph.jsonl(每帧 FrameState + edges + players[].pressure_score/gravity_proxy)

诚实边界(v0):
- 距离单位=像素(画面系),单应 court_v2 落地后升级英尺;pressure_score 归一化到 0-1
- GravityProxy = ActualPressure − ExpectedPressure(位置类中位数)——官方范式近似,非官方值(纪律#5)
- graph edges: distance_px/same_team/marking(最近异队)/visibility(attention cone 方向夹角)
"""
import argparse
import json
import math
import statistics
from pathlib import Path


def dist(a, b):
    pa, pb = a.get("pose", {}), b.get("pose", {})
    ha, hb = pa.get("hip_mid", {}).get("xy"), pb.get("hip_mid", {}).get("xy")
    if not (ha and hb):
        return None
    return math.hypot(ha[0] - hb[0], ha[1] - hb[1])


def heading_of(p):
    c = p.get("attention_cone")
    return c.get("center_deg") if c else None


def pressure_score(target, others):
    """ActualPressure: 最近防守者距离(越近越高)+朝向夹角(面向目标加分) 归一化"""
    best = None
    for o in others:
        if o.get("team") == target.get("team") or o.get("team") == "unknown":
            continue
        d = dist(target, o)
        if d is None:
            continue
        face = 1.0
        hd = heading_of(o)
        if hd is not None:
            import math as m
            dx = (target.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[0] - \
                 (o.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[0]
            dy = (target.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[1] - \
                 (o.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[1]
            if dx or dy:
                ang = abs((m.degrees(m.atan2(dy, dx)) % 360) - hd)
                ang = min(ang, 360 - ang)
                face = max(0.0, 1 - ang / 180)  # 0=背对 1=正对
        score = face / (1 + d / 150.0)  # 150px≈半场特征长度
        if best is None or score > best:
            best = score
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate_cone.jsonl")
    a = ap.parse_args()
    src = Path(a.run_dir) / a.src
    dst = Path(a.run_dir) / "worldstate_graph.jsonl"
    n = n_edge = n_grav = 0
    with src.open(encoding="utf-8") as f, dst.open("w", encoding="utf-8") as out:
        for line in f:
            fs = json.loads(line)
            ps = fs.get("players", [])
            # 1) pressure(每球员 ActualPressure)
            for p in ps:
                s = pressure_score(p, ps)
                if s is not None:
                    p.setdefault("pressure", {})["pressure_score"] = round(s, 3)
            # 2) gravity_proxy = Actual − Expected(同帧同队类中位数)
            by_team = {}
            for p in ps:
                s = p.get("pressure", {}).get("pressure_score")
                if s is not None:
                    by_team.setdefault(p.get("team", "unknown"), []).append(s)
            for p in ps:
                s = p.get("pressure", {}).get("pressure_score")
                peers = by_team.get(p.get("team", "unknown"), [])
                if s is not None and len(peers) >= 3:
                    exp = statistics.median([x for x in peers])
                    p["pressure"]["gravity_proxy"] = round(s - exp, 3)
                    n_grav += 1
            # 3) graph edges(球员对+球未接)
            edges = []
            for i in range(len(ps)):
                for j in range(i + 1, len(ps)):
                    a_, b_ = ps[i], ps[j]
                    d = dist(a_, b_)
                    if d is None:
                        continue
                    hd_a, hd_b = heading_of(a_), heading_of(b_)
                    edge = {"a": a_["player_id"], "b": b_["player_id"],
                            "dist_px": round(d, 1),
                            "same_team": a_.get("team") == b_.get("team")}
                    if not edge["same_team"]:
                        edge["marking"] = True  # v0: 最近异队即对位(未做匈牙利分配)
                    if hd_a is not None:
                        dx = (b_.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[0] - \
                             (a_.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[0]
                        dy = (b_.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[1] - \
                             (a_.get("pose", {}).get("hip_mid", {}).get("xy") or (0, 0))[1]
                        if dx or dy:
                            ang = abs((math.degrees(math.atan2(dy, dx)) % 360) - hd_a)
                            edge["a_looks_at_b"] = min(ang, 360 - ang) <= 60
                    edges.append(edge)
            fs["edges"] = edges
            n_edge += len(edges)
            out.write(json.dumps(fs, ensure_ascii=False) + "\n")
            n += 1
    print(f"graph v0: {n} 帧, {n_edge} 边({n_edge/max(n,1):.1f}/帧), gravity_proxy {n_grav} 个 → {dst}")


if __name__ == "__main__":
    main()
