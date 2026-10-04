# -*- coding: utf-8 -*-
"""边界标注用密集抽帧 + dhash 机位聚类。

输出:
  tools/boundary_frames/tXXXXXX.jpg   每 15s 一帧（3300-11800 正赛区间）
  tools/boundary_frames/manifest.csv
  tools/boundary_annot/representatives.json  聚类代表帧（用户点选对象）
"""
import csv, json, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
VIDEO = ROOT / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
OUT = ROOT / "tools" / "boundary_frames"
AN = ROOT / "tools" / "boundary_annot"
OUT.mkdir(exist_ok=True)
AN.mkdir(exist_ok=True)

STEP, T0, T1 = 15, 3300, 11800


def dhash(path, hash_size=8):
    img = cv2.imread(str(path))
    if img is None:
        return None, 0.0
    g = cv2.cvtColor(cv2.resize(img, (hash_size + 1, hash_size)), cv2.COLOR_BGR2GRAY)
    h = (g[:, 1:] > g[:, :-1]).flatten()
    v = sum(int(b) << i for i, b in enumerate(h))
    lap = cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
    return v, lap


def extract():
    secs = list(range(T0, T1, STEP))
    def grab(t):
        p = OUT / f"t{t:06d}.jpg"
        if p.exists() and p.stat().st_size > 30000:
            return t, True
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t),
                            "-i", str(VIDEO), "-frames:v", "1", "-q:v", "3", str(p)],
                           capture_output=True, text=True)
        return t, r.returncode == 0 and p.exists()
    ok = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for t, good in ex.map(grab, secs):
            ok += good
    with open(OUT / "manifest.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_sec", "file"])
        for t in secs:
            w.writerow([t, f"t{t:06d}.jpg"])
    print(f"extracted {ok}/{len(secs)}")


def cluster(threshold=13):
    files = sorted(OUT.glob("t*.jpg"))
    items = []
    for p in files:
        h, lap = dhash(p)
        if h is not None:
            items.append({"file": p.name, "t": int(p.name[1:7]), "hash": h,
                          "sharp": lap})
    clusters = []
    for it in items:  # 已按 t 排序
        hit = None
        for cl in clusters:
            if bin(it["hash"] ^ cl["hash"]).count("1") <= threshold:
                hit = cl
                break
        if hit:
            hit["members"].append(it)
        else:
            clusters.append({"hash": it["hash"], "members": [it]})
    reps = []
    for cl in clusters:
        best = max(cl["members"], key=lambda m: m["sharp"])
        reps.append({"file": best["file"], "t": best["t"],
                     "n_members": len(cl["members"]),
                     "member_ts": [m["t"] for m in cl["members"]]})
    reps.sort(key=lambda r: r["t"])
    json.dump(reps, open(AN / "representatives.json", "w"), indent=1)
    # 全帧哈希也存（传播用）
    json.dump({m["file"]: {"hash": m["hash"], "t": m["t"]} for cl in clusters
               for m in cl["members"]}, open(AN / "all_hashes.json", "w"))
    print(f"frames={len(items)} clusters={len(clusters)} reps saved -> {AN/'representatives.json'}")
    for r in reps[:40]:
        print(f"  rep t={r['t']} members={r['n_members']}")


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["cluster"]:
        cluster()
    else:
        extract()
        cluster()
