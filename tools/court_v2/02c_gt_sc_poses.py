# -*- coding: utf-8 -*-
"""02c · SportCenter GT 精简版（依据数据集官方 example.py）。

pkg2 结构（流式解压于 /root/autodl-tmp/sportcenter/sportcenter_camerapose_dataset/）：
  seq_XXXXXX/poses.json            {IMG_XXXXXX_frame_XXXXXX.JPG: {Hr: world→image 3x3, ...}}
  seq_XXXXXX/images_orig_blurred/  IMG_*.JPG
  homography_rectified_template.json M=world→template（本脚本不需要）
世界系=球场中心（x∈[-7.5,7.5], y∈[-14,14]），与 kpt_spec.world_centered 一致。

  python 02c_gt_sc_poses.py check   # 抽 3 帧叠图目检（必看）
  python 02c_gt_sc_poses.py make-gt # 全量 YOLO-pose GT
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from kpt_spec import NAMES, world_centered, write_yolo_pose_txt

HERE = Path(__file__).resolve().parent
ROOT_DATA = Path("/root/autodl-tmp/sportcenter/sportcenter_camerapose_dataset")
OUT = HERE / "datasets" / "sportcenter"


def seqs():
    return sorted(p for p in ROOT_DATA.glob("seq_*")
                  if (p / "poses.json").exists())


def project(Hr, wc):
    p = (Hr @ wc.T).T
    return (p[:, :2] / p[:, 2:3])


def wc27():
    return np.hstack([world_centered(), np.ones((27, 1))])


def check():
    import cv2
    viz = OUT / "viz_check"
    viz.mkdir(parents=True, exist_ok=True)
    n = 0
    for sd in seqs():
        poses = json.load(open(sd / "poses.json", encoding="utf-8"))
        for i, (fn, ent) in enumerate(poses.items()):
            if i % max(1, len(poses) // 2) or i > 0:
                continue
            img_p = sd / "images_orig_blurred" / fn
            if not img_p.exists():
                continue
            img = cv2.imread(str(img_p))
            if img is None:
                continue
            px = project(np.array(ent["Hr"], float), wc27())
            for j in (0, 1, 2, 3, 24, 25, 26):
                x, y = int(px[j, 0]), int(px[j, 1])
                cv2.circle(img, (x, y), 7, (0, 255, 255), -1)
                cv2.putText(img, NAMES[j], (x + 6, y - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
            cv2.imwrite(str(viz / f"chk_{sd.name}_{fn}"), img)
            n += 1
            if n >= 6:
                break
        if n >= 6:
            break
    print(f"叠图 {n} 张 → {viz}（黄点=corners+mid，应落球场四角/中线）")


def make_gt(margin=32):
    import cv2
    n_ok = n_skip = 0
    for sd in seqs():
        poses = json.load(open(sd / "poses.json", encoding="utf-8"))
        for fn, ent in poses.items():
            Hr = ent.get("Hr")
            if not Hr:
                n_skip += 1
                continue
            img_p = sd / "images_orig_blurred" / fn
            if not img_p.exists():
                n_skip += 1
                continue
            img = cv2.imread(str(img_p))
            if img is None:
                n_skip += 1
                continue
            ih, iw = img.shape[:2]
            px = project(np.array(Hr, float), wc27())
            if not np.isfinite(px).all():
                n_skip += 1
                continue
            vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
                   (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
            rel = f"sc{sd.name[4:]}_{Path(fn).stem}"
            if write_yolo_pose_txt(OUT / "labels" / (rel + ".txt"),
                                   iw, ih, px, vis):
                dst = OUT / "images" / (rel + ".JPG")
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    dst.symlink_to(img_p.resolve())
                except OSError:
                    import shutil
                    shutil.copy(img_p, dst)
                n_ok += 1
            else:
                n_skip += 1
        print(f"{sd.name}: 累计 {n_ok}（跳 {n_skip}）", flush=True)
    print(f"GT 完成: {n_ok} 帧 → {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "make-gt"])
    a = ap.parse_args()
    (check if a.cmd == "check" else make_gt)()
