#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""space_control v0 — 空间控制场(世界模型日补课件)
输入: worldstate_ball.jsonl(每帧 players[].pose.hip_mid 像素坐标)
方法: 粗网格(24×13)上以 1/(1+d/d0) 核对两队分别计分 → 控制场;每球员 open_px=最近异队距离
输出: worldstate_space.jsonl(每帧 space.field=网格二维数组 + players[].open_px)
诚实边界: 像素单位(court_v2 落地后升英尺);不含球位置项(球检测阶段2后加)
"""
import argparse
import json
from pathlib import Path

GX, GY = 24, 13
D0 = 180.0  # 核特征长度(px)


def field_for(players, frame_w=1920, frame_h=1080):
    home = [p for p in players if p.get("team") in ("DAL", "HOU")]
    grid = [[0.0] * GX for _ in range(GY)]
    for gy in range(GY):
        for gx in range(GX):
            px = (gx + 0.5) * frame_w / GX
            py = (gy + 0.5) * frame_h / GY
            s_h = s_a = 1e-6
            for p in home:
                h = p.get("pose", {}).get("hip_mid", {}).get("xy")
                if not h:
                    continue
                d = max(20.0, ((h[0] - px) ** 2 + (h[1] - py) ** 2) ** 0.5)
                w = 1.0 / (1.0 + d / D0)
                if p.get("team") == "HOU":
                    s_h += w
                else:
                    s_a += w
            grid[gy][gx] = round((s_h - s_a) / (s_h + s_a), 3)  # -1~1, 正=HOU控
    return grid


def open_px(p, players):
    best = None
    for o in players:
        if o.get("team") == p.get("team") or o.get("team") == "unknown":
            continue
        h1 = p.get("pose", {}).get("hip_mid", {}).get("xy")
        h2 = o.get("pose", {}).get("hip_mid", {}).get("xy")
        if not (h1 and h2):
            continue
        d = ((h1[0] - h2[0]) ** 2 + (h1[1] - h2[1]) ** 2) ** 0.5
        if best is None or d < best:
            best = d
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate_ball.jsonl")
    a = ap.parse_args()
    src = Path(a.run_dir) / a.src
    dst = Path(a.run_dir) / "worldstate_space.jsonl"
    n = 0
    with src.open(encoding="utf-8") as f, dst.open("w", encoding="utf-8") as out:
        for line in f:
            fs = json.loads(line)
            ps = fs.get("players", [])
            if ps:
                fs.setdefault("space", {})["field"] = field_for(ps)
                fs["space"]["grid"] = f"{GY}x{GX}"
                fs["space"]["note"] = "unit=px; +HOU/-opp"
            for p in ps:
                op = open_px(p, ps)
                if op is not None:
                    p.setdefault("pressure", {})["open_px"] = round(op, 1)
            out.write(json.dumps(fs, ensure_ascii=False) + "\n")
            n += 1
    print(f"space_control v0: {n} 帧, 网格{GY}x{GX} → {dst}")


if __name__ == "__main__":
    main()
