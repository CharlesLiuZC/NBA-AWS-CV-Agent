# -*- coding: utf-8 -*-
"""漏检补全：FTv3 域内微调 pose 二次检测 + rtmlib 结果 IoU 去重合并。

背景（2026-10-03 用户反馈）：t003437 两名快速移动模糊球员 rtmlib 漏检——
域内微调权重（_annot/runs/pose_finetune，val pose mAP 0.837，域内 6.7人/帧）
召回更好。合并后再走 cvat_boundary_apply（用户手定边界过滤）。
"""
import json
import shutil
from pathlib import Path

import numpy as np
import cv2

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
POSE = TOOLS / "pred_pose17" / "pose17.json"
FTV3 = ROOT / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
FRAMES = TOOLS / "annot_frames"


def bbox_of(person):
    k, s = person["kpts"], person["scores"]
    vis = [k[i] for i in range(17) if s[i] >= 0.3]
    if len(vis) < 2:
        return None
    xs = [p[0] for p in vis]; ys = [p[1] for p in vis]
    return min(xs), min(ys), max(xs), max(ys)


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / max(ua, 1e-9)


def main(conf=0.25, imgsz=1280):
    from ultralytics import YOLO
    pose = json.load(open(POSE, encoding="utf-8"))
    shutil.copy(POSE, POSE.with_suffix(".rtmlib_only.json"))
    model = YOLO(str(FTV3))
    added_total = 0
    for name in sorted(pose):
        persons = pose[name]
        boxes = [bbox_of(p) for p in persons]
        r = model(str(FRAMES / name), conf=conf, imgsz=imgsz, device="cpu",
                  verbose=False)[0]
        if r.keypoints is None:
            continue
        kk = r.keypoints.data.cpu().numpy()  # [N,17,3]
        added = 0
        for kp in kk:
            scores = kp[:, 2].tolist()
            kpts = kp[:, :2].tolist()
            nb = bbox_of({"kpts": kpts, "scores": scores})
            if nb is None:
                continue
            h = nb[3] - nb[1]
            if h < 110 or h > 340:  # 同身高门（省得白加）
                continue
            if any(b and iou(nb, b) > 0.45 for b in boxes):
                continue
            persons.append({"kpts": [[float(x), float(y)] for x, y in kpts],
                            "scores": [float(s) for s in scores]})
            boxes.append(nb)
            added += 1
        added_total += added
        if added:
            print(f"{name}: +{added}", flush=True)
    json.dump(pose, open(POSE, "w"))
    print(f"done, total added {added_total} persons")


if __name__ == "__main__":
    main()
