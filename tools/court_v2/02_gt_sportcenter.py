# -*- coding: utf-8 -*-
"""02 · SportCenter → YOLO-pose GT 合成（H 已知 → 27 点投影）。

两步走（数据格式下载前未知，先探后转）：
  python 02_gt_sportcenter.py probe      # 盘点目录结构+标定文件样例，输出解析建议
  python 02_gt_sportcenter.py make-gt --template fiba --margin 32
      --calib-glob '...' --img-glob '...'   # probe 后按建议填
产物：datasets/sportcenter/{images,labels}/**.txt + viz 抽检图（必看！）
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from kpt_spec import (NAMES, project_kpts, write_yolo_pose_txt, world_table,
                      norm_world)

DATA = Path(__file__).resolve().parent / "court_v2_data" / "sportcenter"
OUT = Path(__file__).resolve().parent / "datasets" / "sportcenter"


def _maybe_json(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def _load_H(path):
    """从标定文件抽取 world→pixel 单应（或 K,R,t 组合）。自适应常见格式。"""
    import cv2
    if path.suffix == ".npz":
        z = np.load(path, allow_pickle=True)
        for k in ("H", "homography", "h"):
            if k in z:
                return np.asarray(z[k], float)
        return None
    if path.suffix == ".json":
        d = _maybe_json(path)
        if isinstance(d, dict):
            for k in ("H", "homography", "h"):
                if k in d:
                    return np.asarray(d[k], float)
        return None
    if path.suffix == ".mat":
        from scipy.io import loadmat
        m = loadmat(str(path))
        for k in ("H", "homography", "h"):
            if k in m:
                return np.asarray(m[k], float)
        return None
    return None


def probe():
    print("== SportCenter 结构盘点 ==")
    exts = {}
    for p in DATA.rglob("*"):
        if p.is_file():
            exts[p.suffix.lower()] = exts.get(p.suffix.lower(), 0) + 1
    print("类型统计:", dict(sorted(exts.items(), key=lambda x: -x[1])[:15]))
    for pat in ("*.json", "*.npz", "*.mat", "*.txt", "*.csv", "*.yaml", "*.pkl"):
        seen = 0
        for f in DATA.rglob(pat):
            print(f"样例 {pat}:", f.relative_to(DATA))
            if pat == ".json":
                d = _maybe_json(f)
                if isinstance(d, dict):
                    print("  顶层键:", list(d.keys())[:15])
                    v = next(iter(d.values()), None)
                    if isinstance(v, dict):
                        print("  值键:", list(v.keys())[:15])
            seen += 1
            if seen >= 3:
                break


def make_gt(calib_glob, img_glob, template="fiba", margin=32, viz_n=12):
    import cv2
    img_by_stem = {p.stem: p for p in DATA.glob(img_glob)}
    calibs = sorted(DATA.glob(calib_glob))
    print(f"标定文件 {len(calibs)} 个 / 图像 {len(img_by_stem)} 张")
    n_ok = n_drop = 0
    viz_paths = calibs[::max(1, len(calibs) // viz_n)][:viz_n]
    for ci, cf in enumerate(calibs):
        H = _load_H(cf)
        if H is None or H.shape != (3, 3) or abs(np.linalg.det(H)) < 1e-9:
            continue
        # 标定文件与图像的对应：同名 stem 或 json 内 image 字段
        cands = [img_by_stem.get(cf.stem)]
        d = _maybe_json(cf) if cf.suffix == ".json" else None
        if isinstance(d, dict):
            for k in ("image", "img", "frame", "file"):
                if d.get(k):
                    cands.append(img_by_stem.get(Path(str(d[k])).stem))
        img_p = next((c for c in cands if c), None)
        if img_p is None:
            continue
        img = cv2.imread(str(img_p))
        if img is None:
            continue
        ih, iw = img.shape[:2]
        px = project_kpts(H, template)
        vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
               (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
        # 方向校验：世界 y=0（近端）在画面下方（像素 y 较大）才合理，反了则翻转 H 的 y 轴
        near_y = np.nanmean([px[i, 1] for i in (0, 1) if vis[i]] or [np.nan])
        far_y = np.nanmean([px[i, 1] for i in (2, 3) if vis[i]] or [np.nan])
        if np.isfinite(near_y) and np.isfinite(far_y) and near_y < far_y:
            flip = np.array([[1, 0, 0], [0, -1, ih], [0, 0, 1]], float)
            H = flip @ H
            px = project_kpts(H, template)
            vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
                   (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
        rel = img_p.relative_to(DATA)
        if write_yolo_pose_txt(OUT / "labels" / rel.with_suffix(".txt"), iw, ih,
                               px, vis):
            (OUT / "images" / rel).parent.mkdir(parents=True, exist_ok=True)
            try:
                (OUT / "images" / rel).symlink_to(img_p)
            except OSError:
                import shutil
                shutil.copy(img_p, OUT / "images" / rel)
            n_ok += 1
        else:
            n_drop += 1
        if cf in viz_paths:
            im = img.copy()
            for i in range(len(px)):
                if vis[i]:
                    cv2.circle(im, (int(px[i, 0]), int(px[i, 1])), 5, (0, 255, 0), -1)
                    cv2.putText(im, NAMES[i], (int(px[i, 0]) + 4, int(px[i, 1]) - 4),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
            vp = OUT / "viz" / f"probe_{img_p.stem}.jpg"
            vp.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(vp), im)
    print(f"GT 合成完成: {n_ok} 帧（丢弃无可见点 {n_drop}）→ {OUT}")
    print("⚠ 务必目检 viz/ 目录：点位应贴场线；系统性偏移=模板假设错(nba/fiba)或 H 方向反")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "make-gt"])
    ap.add_argument("--calib-glob", default="**/*H*.json")
    ap.add_argument("--img-glob", default="**/*.jpg")
    ap.add_argument("--template", default="fiba", choices=["nba", "fiba"])
    ap.add_argument("--margin", type=int, default=32)
    a = ap.parse_args()
    if a.cmd == "probe":
        probe()
    else:
        make_gt(a.calib_glob, a.img_glob, a.template, a.margin)
