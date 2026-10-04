# -*- coding: utf-8 -*-
"""court_kpt.pt 48 点球场模型预标注：先 --check 5 帧出可视化，--all 全量 137 帧。

输出: tools/pred_court/cvatabuild/ (预标注 CSV + 可视化)
模型索引 = Roboflow basketball-court-detection-2 的 48 点布局（与 keypoint_map.py 一致）。
"""
import sys, os, csv
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS")
FRAMES = ROOT / "tools" / "annot_frames"
OUT = ROOT / "tools" / "pred_court"
OUT.mkdir(exist_ok=True)

mode = sys.argv[1] if len(sys.argv) > 1 else "--check"
imgs = sorted(FRAMES.glob("t*.jpg"))
if mode == "--check":
    imgs = imgs[:5]
print(f"frames: {len(imgs)}")

import cv2
from ultralytics import YOLO

model = YOLO(str(ROOT / "_annot" / "spatial" / "court_kpt.pt"))
rows = []
for jpg in imgs:
    r = model(str(jpg), verbose=False)[0]
    H, W = r.orig_shape
    if r.keypoints is None or len(r.keypoints) == 0:
        print(f"{jpg.name}: NO DETECTION")
        continue
    kpts = r.keypoints.data[0].cpu().numpy()  # [48,3] x,y,conf (pixel)
    boxes = r.boxes.data[0].cpu().numpy() if r.boxes is not None and len(r.boxes) else None
    vis = cv2.imread(str(jpg))
    n_vis = 0
    for i, (x, y, c) in enumerate(kpts):
        if c > 0.3:
            cv2.circle(vis, (int(x), int(y)), 6, (0, 255, 0), -1)
            cv2.putText(vis, str(i), (int(x) + 7, int(y) - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
            n_vis += 1
        else:
            cv2.circle(vis, (int(x), int(y)), 4, (0, 0, 255), 1)
    cv2.imwrite(str(OUT / f"viz_{jpg.stem}.jpg"), vis)
    rows.append((jpg.name, W, H, n_vis, kpts))
    print(f"{jpg.name}: {n_vis}/48 pts conf>0.3")

if mode == "--all":
    with open(OUT / "pred_court.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["frame", "W", "H", "pt_idx", "x", "y", "conf"])
        for name, W, H, _, kpts in rows:
            for i, (x, y, c) in enumerate(kpts):
                w.writerow([name, W, H, i, round(float(x), 1), round(float(y), 1), round(float(c), 3)])
    print(f"saved {OUT / 'pred_court.csv'}")
