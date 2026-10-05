#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""attention_cone v0 — 世界模型日四件之首(CHAMPION_ROADMAP §4 10/6)
输入 worldstate.jsonl → 每球员 Probabilistic Attention Cone(纪律#6:严禁称 eye tracking)→ 回填 orientation/attention_cone
算法(2D 单目诚实边界):
  head_heading = nose - shoulder_mid 画面角(度,y 轴向下,输出球场可读方向)
  body 轴 = hip_mid→shoulder_mid(躯干倾斜参考)
  锥中心 = head_heading;置信 = 关键点齐备度(3点=0.6/2点=0.3/不足=null)
  ±35/60/90 三层(手册 §6.2;可后续按测试校准)
用法: python world_model/attention_cone.py --run-dir artifacts/runs/<id> [--in worldstate.jsonl]
输出: 同目录 worldstate_cone.jsonl"""
import argparse
import json
import math
from pathlib import Path


def deg(v):
    return math.degrees(math.atan2(v[1], v[0])) % 360


def heading_label(deg_val):
    """画面角(屏幕系 y 向下)→ 中文方位(以画面右=东):主播看台的直觉描述"""
    dirs = ["右", "右下", "下", "左下", "左", "左上", "上", "右上"]
    return dirs[int(((deg_val % 360) + 22.5) // 45) % 8]


def cone_for(player):
    p = player.get("pose", {})
    nose, sm, hip = p.get("nose", {}), p.get("shoulder_mid", {}), p.get("hip_mid", {})
    nx, ny = (nose.get("xy") or (None, None))
    sx, sy = (sm.get("xy") or (None, None))
    hx, hy = (hip.get("xy") or (None, None))
    if nx and sx:
        head = deg((nx - sx, ny - sy))
        conf = 0.6 if (hx and hy) else 0.3
        body_tilt = deg((sx - hx, sy - hy)) if (hx and hy) else None
        return {"center_deg": round(head, 1), "high": 35, "medium": 60, "peripheral": 90,
                "dir_label": heading_label(head), "body_tilt": round(body_tilt, 1) if body_tilt else None,
                "confidence": conf}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate.jsonl")
    a = ap.parse_args()
    src = Path(a.run_dir) / a.src
    dst = Path(a.run_dir) / "worldstate_cone.jsonl"
    n, n_cone = 0, 0
    with src.open(encoding="utf-8") as f, dst.open("w", encoding="utf-8") as out:
        for line in f:
            fs = json.loads(line)
            for p in fs.get("players", []):
                c = cone_for(p)
                if c:
                    p["attention_cone"] = {"center_deg": c["center_deg"], "high": c["high"],
                                           "medium": c["medium"], "peripheral": c["peripheral"],
                                           "dir_label": c["dir_label"]}
                    p["orientation"] = {"body_heading": c.get("body_tilt"),
                                        "head_heading": c["center_deg"],
                                        "confidence": c["confidence"]}
                    n_cone += 1
            out.write(json.dumps(fs, ensure_ascii=False) + "\n")
            n += 1
    print(f"attention_cone v0: {n} 帧, {n_cone} 个锥(平均 {n_cone/max(n,1):.1f}/帧) → {dst}")


if __name__ == "__main__":
    main()
