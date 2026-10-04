# -*- coding: utf-8 -*-
"""03 · DeepSportradar basketball-instants（728 帧+完整标定）→ YOLO-pose GT。

数据：Kaggle `deepsportradar/basketball-instants-dataset`（Apache-2.0，FIBA 中心相机）。
前置：export KAGGLE_USERNAME/KAGGLE_KEY；或手动下载数据包后 --data 指向解压目录。
标定：pickle 里每帧 Calib 对象（K/T/R/kc）→ 投影 FIBA 27 点（模板=1ft 分析表）。

  python 03_gt_deepsportradar.py download     # kaggle API 下载解压
  python 03_gt_deepsportradar.py make-gt [--data DIR] [--margin 48]
"""
import argparse
import pickle
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from kpt_spec import NAMES, world_table, write_yolo_pose_txt

DATA = Path(__file__).resolve().parent / "court_v2_data" / "deepsportradar"
OUT = Path(__file__).resolve().parent / "datasets" / "deepsportradar"
KAGGLE = "deepsportradar/basketball-instants-dataset"


def download():
    DATA.mkdir(parents=True, exist_ok=True)
    subprocess.run(["kaggle", "datasets", "download", KAGGLE,
                    "-p", str(DATA), "--unzip"], check=True)
    print("→", DATA)


def _calib_H(calib, img_wh):
    """Calib 对象（K,R,T/kc，球场世界系=场地平面）→ world(m)→pixel H。
    兼容 calib3d 的常见属性名；失败返回 None 由调用方跳过。"""
    import cv2
    K = getattr(calib, "K", None)
    R = getattr(calib, "R", None)
    T = getattr(calib, "T", None) or getattr(calib, "t", None)
    if K is None or R is None or T is None:
        return None
    K, R, T = np.asarray(K, float), np.asarray(R, float), np.asarray(T, float).ravel()
    T = T.reshape(3, 1)
    P = K @ np.hstack([R, T])           # world(3D) → pixel（球场平面 z=0）
    H = P[:, [0, 1, 3]]                  # 取 x,y,1 列 → 平面单应
    return H


def make_gt(data_dir=None, margin=48):
    import cv2
    root = Path(data_dir) if data_dir else DATA
    picks = sorted(root.rglob("*.pkl")) + sorted(root.rglob("*.pickle"))
    print("pickle 标定文件:", len(picks))
    n_ok = n_drop = 0
    for pf in picks:
        try:
            d = pickle.loads(pf.read_bytes())
        except Exception:
            continue
        items = d if isinstance(d, dict) else {}
        for name, entry in (items.items() if isinstance(items, dict) else []):
            img_p = next((root / f for f in (name, f"{name}.jpg", f"{name}.png")
                          if (root / f).exists()), None)
            if img_p is None and isinstance(entry, dict):
                img_p = root / entry["image"] if entry.get("image") else None
            calib = entry.get("calib") if isinstance(entry, dict) else entry
            if img_p is None or calib is None:
                continue
            img = cv2.imread(str(img_p))
            if img is None:
                continue
            ih, iw = img.shape[:2]
            H = _calib_H(calib, (iw, ih))
            if H is None:
                continue
            w3 = np.hstack([world_table("fiba"), np.zeros((27, 1)),
                            np.ones((27, 1))]).T   # (4,27) 齐次
            proj = (H @ w3[:3])
            px = (proj[:2] / proj[2]).T.astype(float)
            vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
                   (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
            rel = img_p.relative_to(root)
            if write_yolo_pose_txt(OUT / "labels" / rel.with_suffix(".txt"),
                                   iw, ih, px, vis):
                (OUT / "images" / rel).parent.mkdir(parents=True, exist_ok=True)
                try:
                    (OUT / "images" / rel).symlink_to(img_p)
                except OSError:
                    import shutil
                    shutil.copy(img_p, OUT / "images" / rel)
                n_ok += 1
            else:
                n_drop += 1
    print(f"GT: {n_ok} 帧（弃 {n_drop}）→ {OUT}；同样务必目检 viz（03 不出 viz，"
          f"可临时加 cv2 画点自验）")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["download", "make-gt"])
    ap.add_argument("--data", default=None)
    a = ap.parse_args()
    (download if a.cmd == "download" else
     lambda: make_gt(a.data))( )
