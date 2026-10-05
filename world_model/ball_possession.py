#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ball_possession v0.1 — 阶段1骨架持球近似(docs/BALL_STATE_PLAN.md)
v0.1 修复:①OpenCV msec seek 对 HEVC 失效→改 ffmpeg -ss 逐帧抽(与 fastprep 同路) ②wrist(kpt9/10)直读 tracks.jsonl
逻辑:每帧各球员 wrist/hip 邻域 HSV 橙 blob → 最大面积者=possessor;3 帧投票平滑;无命中保持上届(conf 降级)"""
import argparse
import json
import subprocess
import tempfile
from collections import deque
from pathlib import Path

import cv2
import numpy as np

ORANGE_LO = np.array([3, 60, 60])
ORANGE_HI = np.array([28, 255, 255])
R_WRIST, R_HIP = 100, 80


def load_tracks_wrist(run_dir):
    """t → {pid: [wrist_l_xy, wrist_r_xy, hip_mid_xy]}(kpts17: 9/10, hip 11/12 中点)"""
    tw = {}
    with open(run_dir / "tracks.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            m = {}
            for p in d.get("players", []):
                k = p.get("kpts17") or []
                pts = []
                if len(k) > 10:
                    for i in (9, 10):
                        if k[i][:2] != [0, 0]:
                            pts.append((k[i][0], k[i][1]))
                if len(k) > 12 and k[11][:2] != [0, 0] and k[12][:2] != [0, 0]:
                    pts.append(((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2))
                if pts and p["id"] >= 0:  # id<0=占位/无效 track 过滤
                    m[p["id"]] = pts
            tw.setdefault(d["t"], m)
    return tw


def frame_hsv_ffmpeg(video, t):
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
        out = tf.name
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "quiet", "-ss", str(t), "-i", video,
                        "-frames:v", "1", "-q:v", "4", out], timeout=30)
    if r.returncode != 0:
        Path(out).unlink(missing_ok=True)
        return None
    img = cv2.imread(out)
    Path(out).unlink(missing_ok=True)
    return cv2.cvtColor(img, cv2.COLOR_BGR2HSV) if img is not None else None


def orange_blob(hsv, center, r):
    h, w = hsv.shape[:2]
    x, y = int(center[0]), int(center[1])
    x0, y0, x1, y1 = max(0, x - r), max(0, y - r), min(w, x + r), min(h, y + r)
    if x1 <= x0 or y1 <= y0:
        return None
    mask = cv2.inRange(hsv[y0:y1, x0:x1], ORANGE_LO, ORANGE_HI)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    best = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(best) < 30:
        return None
    m = cv2.moments(best)
    if not m["m00"]:
        return None
    return {"area": cv2.contourArea(best), "cx": x0 + m["m10"] / m["m00"], "cy": y0 + m["m01"] / m["m00"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--in", dest="src", default="worldstate_graph.jsonl")
    a = ap.parse_args()
    rd = Path(a.run_dir)
    meta = json.loads((rd / "meta.json").read_text(encoding="utf-8"))
    video = a.video if hasattr(a, "video") else meta["video_path"]
    tw = load_tracks_wrist(rd)
    ts_sorted = sorted(tw)
    dst = rd / "worldstate_ball.jsonl"
    votes = deque(maxlen=3)
    last_holder = None
    n = n_hit = 0
    with (rd / a.src).open(encoding="utf-8") as f, dst.open("w", encoding="utf-8") as out:
        for line in f:
            fs = json.loads(line)
            t = fs["timestamp"]
            i = min(range(len(ts_sorted)), key=lambda k: abs(ts_sorted[k] - t)) if ts_sorted else -1
            wrists = tw[ts_sorted[i]] if i >= 0 and abs(ts_sorted[i] - t) <= 0.2 else {}
            hsv = frame_hsv_ffmpeg(video, t)
            hit = None
            if hsv is not None and wrists:
                best = 0
                for pid, pts in wrists.items():
                    for j, xy in enumerate(pts):
                        b = orange_blob(hsv, xy, R_WRIST if j < 2 else R_HIP)
                        if b and b["area"] > best:
                            best = b["area"]
                            hit = {"pid": f"track_{pid}", "xy": [b["cx"], b["cy"]]}
                if hit:
                    votes.append(hit["pid"])
                    last_holder = hit["pid"]
                else:
                    votes.append(None)
            cand = [v for v in votes if v]
            possessor = max(set(cand), key=cand.count) if len(cand) >= 2 else None
            conf = round(cand.count(possessor) / 3, 2) if possessor else 0.0
            fs["ball"].update({"xy": [round(v, 1) for v in hit["xy"]] if hit else None,
                               "possessor": possessor or last_holder,
                               "source": "orange_blob",
                               "confidence": conf if possessor else (0.3 if last_holder else 0.0)})
            for p in fs.get("players", []):
                p["possession"] = bool(possessor and p["player_id"] == possessor)
            n += 1
            n_hit += bool(hit)
            out.write(json.dumps(fs, ensure_ascii=False) + "\n")
            if n % 100 == 0:
                print(f"{n} 帧 blob命中{n_hit}", flush=True)
    print(f"ball_possession v0.1: {n} 帧, blob 命中 {n_hit}({n_hit/max(n,1):.0%}) → {dst}")


if __name__ == "__main__":
    main()
