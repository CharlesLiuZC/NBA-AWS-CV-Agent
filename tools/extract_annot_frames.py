# -*- coding: utf-8 -*-
"""从源视频按秒清单抽帧（1080P 全分辨率，JPEG q2），供 CVAT 标注导入。

输入: tools/annot_frame_secs.json (采样秒列表, 源视频时间轴)
输出: tools/annot_frames/<sec>.jpg  + manifest.csv (t_sec, frame_file, window 标记)
"""
import csv, json, subprocess, os, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = r"D:\Desktop\NBA AWS"
VIDEO = os.path.join(ROOT, "videos", "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4")
OUT = os.path.join(ROOT, "tools", "annot_frames")
os.makedirs(OUT, exist_ok=True)

secs = json.load(open(os.path.join(ROOT, "tools", "annot_frame_secs.json")))

TB = set(range(3400, 3501))
manifest = []

def grab(t):
    outp = os.path.join(OUT, f"t{t:06d}.jpg")
    if os.path.exists(outp) and os.path.getsize(outp) > 30000:
        return t, True
    r = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(t), "-i", VIDEO,
         "-frames:v", "1", "-q:v", "2", outp],
        capture_output=True, text=True)
    return t, r.returncode == 0 and os.path.exists(outp)

with ThreadPoolExecutor(max_workers=4) as ex:
    for t, ok in ex.map(grab, secs):
        manifest.append((t, ok))
        if not ok:
            print(f"FAIL t={t}", flush=True)

manifest.sort()
with open(os.path.join(OUT, "manifest.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["t_sec", "file", "window"])
    for t, _ in manifest:
        win = "TRAIN-B" if t in TB else "FULL-GAME"
        w.writerow([t, f"t{t:06d}.jpg", win])

ok_n = sum(1 for _, ok in manifest if ok)
print(f"done: {ok_n}/{len(manifest)} frames -> {OUT}")
