# -*- coding: utf-8 -*-
"""07 · GOLD-200 验收：四角误差 + 可见点重投影误差，新旧模型对比。

  python 07_eval_gold.py runs/court_v2/B/weights/best.pt        # 新模型
  python 07_eval_gold.py --old                                   # 对照=旧court_kpt+ALS表
验收线：p50 ≤ 30px 且 p90 ≤ 80px（四角平均误差）。
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from kpt_spec import H_from_quad, N_KPT, NAMES, project_kpts, quad_from_H

ROOT = HERE.parents[1]
GOLD_DIR = HERE / "datasets" / "GOLD"
OLD_MODEL = ROOT / "_annot" / "spatial" / "court_kpt.pt"
OLD_MAP = ROOT / "tools" / "pred_court" / "kpt_world_map.json"
W48_OLD2NEW = {old: new for new, _, old, _ in
               [(i, n, o, f) for i, n, o, f in __import__("kpt_spec").SPEC]}


def load_gold():
    gold = json.load(open(GOLD_DIR / "gold.json", encoding="utf-8"))
    return {k: np.array(v, float) for k, v in gold.items()}


def eval_model(weight, gold):
    import cv2
    from ultralytics import YOLO
    m = YOLO(str(weight))
    rows = []
    for k, quad_true in gold.items():
        img_p = GOLD_DIR / "images" / k
        img_p = next((p for p in (img_p, img_p.with_suffix(".jpg"), img_p.with_suffix(".png"))
                      if p.exists()), None)
        if img_p is None:
            continue
        r = m(str(img_p), conf=0.25, imgsz=1280, device="cpu", verbose=False)[0]
        if r.keypoints is None or not len(r.keypoints):
            rows.append((k, np.nan, np.nan, 0))
            continue
        kk = r.keypoints.data[0].cpu().numpy()
        if len(kk) != N_KPT:  # 旧模型 48 点 → 按 old2new 换算 + ALS 世界表
            px_new = solve_old(kk)
        else:
            px_new = kk[:, :2]
            conf = kk[:, 2] > 0.3
            px_new = np.where(conf[:, None], px_new, np.nan)
        import kpt_spec
        H = kpt_spec.solve_H_from_kpts(px_new, "nba")
        if H is None:
            rows.append((k, np.nan, np.nan, int(np.isfinite(px_new).all(1).sum())))
            continue
        quad_pred = quad_from_H(H)
        corner_err = float(np.linalg.norm(quad_pred - quad_true, axis=1).mean())
        n_vis = int(np.isfinite(px_new).all(1).sum())
        # 重投影误差：解出的 H 反投可见点 vs 模型点（自洽度）
        reproj_px = project_kpts(H, "nba")
        mask = np.isfinite(px_new).all(1)
        reproj = float(np.linalg.norm(reproj_px[mask] - px_new[mask], axis=1).mean()) \
            if mask.any() else np.nan
        rows.append((k, corner_err, reproj, n_vis))
    return rows


def solve_old(kk):
    """旧 court_kpt(48) + ALS 经验表 → 27 新点像素（缺失=nan）。"""
    import kpt_spec
    tbl = json.loads(OLD_MAP.read_text(encoding="utf-8"))["world"]  # old_idx→[wx,wy]
    import cv2
    pairs_px, pairs_w = [], []
    for old, w in tbl.items():
        i = int(old)
        if i < len(kk) and kk[i, 2] > 0.3:
            pairs_px.append(kk[i, :2])
            pairs_w.append(w)
    if len(pairs_px) < 4:
        return np.full((N_KPT, 2), np.nan)
    src = np.array(pairs_px, np.float32).reshape(-1, 1, 2)
    dst = np.array(pairs_w, np.float32).reshape(-1, 1, 2) / np.array([50.0, 94.0], np.float32)
    H, _ = cv2.findHomography(dst.reshape(-1, 2), src.reshape(-1, 2), cv2.RANSAC, 4.0 / 94.0)
    if H is None:
        return np.full((N_KPT, 2), np.nan)
    # H: 归一化世界→像素；只有旧表覆盖的点有自洽解 → 全 27 点经 H 投影（几何外推）
    return project_kpts(H, "nba")


def report(rows, name):
    ce = np.array([r[1] for r in rows if np.isfinite(r[1])])
    covered = sum(1 for r in rows if np.isfinite(r[1]))
    print(f"\n== {name} == 帧 {covered}/{len(rows)}")
    if len(ce):
        print(f"四角误差: p50={np.percentile(ce,50):.1f}px p90={np.percentile(ce,90):.1f}px "
              f"mean={ce.mean():.1f}px")
        verdict = "✅ 达标" if (np.percentile(ce, 50) <= 30 and np.percentile(ce, 90) <= 80) else "❌ 未达标"
        print(f"验收: {verdict}（线: p50≤30 且 p90≤80）")
    worst = sorted((r for r in rows if np.isfinite(r[1])), key=lambda r: -r[1])[:10]
    print("最差 10 帧（回流 CVAT 人工队列）:")
    for k, e, rp, nv in worst:
        print(f"  {k}  corner={e:.0f}px reproj={rp if np.isfinite(rp) else -1:.1f} vis={nv}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("weight", nargs="?", default=None)
    ap.add_argument("--old", action="store_true")
    a = ap.parse_args()
    gold = load_gold()
    print(f"GOLD-200: {len(gold)} 帧")
    if a.old:
        report(eval_model(OLD_MODEL, gold), "旧模型 court_kpt+ALS表")
    if a.weight:
        report(eval_model(a.weight, gold), f"新模型 {Path(a.weight).name}")
