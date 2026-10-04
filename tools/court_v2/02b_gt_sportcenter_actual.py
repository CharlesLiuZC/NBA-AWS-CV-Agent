# -*- coding: utf-8 -*-
"""02b · SportCenter 真实格式适配（pkg1 标注 + pkg2 图片 → YOLO-pose GT）。

实测格式：
  pkg1_x/final_version/{1..28}/
    calibration.json                 {frame_XX_YYYYY.jpg: {K, distCoeffs, image_w/h}}
    homography_rectified_template.json {M(3x3), template_w/h, image_w/h}
    model.png                        模板图（含球场线）
M 语义未知（世界米→模板px / 图像px→模板px 的仿射），empiric 模式对首帧枚举
候选组合 warp 叠图，人工目检选定 --mode 后全量合成。

  python 02b_gt_sportcenter_actual.py empiric [seq]   # 生成 6 张叠图供选
  python 02b_gt_sportcenter_actual.py make-gt --mode A|B|C... [--seqs 1,2]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from kpt_spec import FIBA_W, NAMES, write_yolo_pose_txt, world_table

HERE = Path(__file__).resolve().parent
SC = HERE / "court_v2_data" / "sportcenter"
ANN = SC / "pkg1_x" / "final_version"
IMG = SC / "pkg2_x"          # 解压后的图片根（含 final_version/{seq}/... 或平铺）
OUT = HERE / "datasets" / "sportcenter"


def find_image(frame_name):
    for p in IMG.rglob(frame_name):
        return p
    return None


def W2T():
    """世界米(中心系, x∈[-7.5,7.5] y∈[-14,14]) → 模板px（与 M 的标度一致假设）。"""
    return np.array([[66.6667, 0, 500.0], [0, -66.6667, 1000.0], [0, 0, 1]], float)


def world_centered():
    """FIBA 27 点 → 中心系世界米（表是 x∈[0,15],y∈[0,28] 左上原点，转中心系）。"""
    w = np.array(world_table("fiba"), float)
    return np.stack([w[:, 0] - 7.5, w[:, 1] - 14.0], 1)


def load_seq(seq):
    d = ANN / str(seq)
    calib = json.load(open(d / "calibration.json", encoding="utf-8"))
    ht = json.load(open(d / "homography_rectified_template.json", encoding="utf-8"))
    return calib, np.array(ht["M"], float)


def candidates(M, K):
    """世界(中心系米)→图像 候选组合。"""
    inv = np.linalg.inv
    T = W2T()
    K3 = np.asarray(K, float)
    return {
        "A:M_img2tpl": inv(M) @ T,          # M=图像→模板
        "B:M_tpl2img": M @ T,               # M=模板→图像
        "C:K@invM":     K3 @ inv(M) @ T,    # M=图像→模板, 前乘 K（度量平面假设）
        "D:K@M":        K3 @ M @ T,         # M=模板→图像, 前乘 K
        "E:invK@invM":  inv(K3) @ inv(M) @ T,
        "F:invK@M":     inv(K3) @ M @ T,
    }


def empiric(seq=1):
    import cv2
    calib, M = load_seq(seq)
    fname = next(iter(calib))
    ent = calib[fname]
    img_p = find_image(fname)
    if img_p is None:
        # 图片未到位：仅打印等待提示
        print(f"图片未找到 {fname}（pkg2 是否已解压到 {IMG}?）")
        return
    img = cv2.imread(str(img_p))
    tpl = cv2.imread(str(ANN / str(seq) / "model.png"))
    vis = OUT / "viz_empiric"
    vis.mkdir(parents=True, exist_ok=True)
    for name, H in candidates(M, ent["K"]).items():
        try:
            warp = cv2.warpPerspective(tpl, H, (img.shape[1], img.shape[0]),
                                       flags=cv2.INTER_LINEAR,
                                       borderValue=(0, 0, 0))
        except cv2.error:
            continue
        blend = cv2.addWeighted(img, 0.55, warp, 0.45, 0)
        # 27 点投影
        wc = np.hstack([world_centered(), np.ones((27, 1))]).T
        px = (H @ wc)
        px = (px[:2] / px[2]).T
        for i in (0, 1, 2, 3, 24, 25, 26):  # 角+中线点
            x, y = int(px[i, 0]), int(px[i, 1])
            cv2.circle(blend, (x, y), 6, (0, 255, 255), -1)
            cv2.putText(blend, NAMES[i], (x + 5, y - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
        cv2.imwrite(str(vis / f"seq{seq}_{name}.jpg"), blend)
    print(f"叠图 → {vis}（七点应落球场四角+中线；选定后 --mode 用同名）")


def make_gt(mode, seqs=None, margin=32):
    import cv2
    seqs = seqs or sorted(int(p.name) for p in ANN.iterdir() if p.name.isdigit())
    inv = np.linalg.inv
    T = W2T()
    n_ok = n_skip = 0
    for s in seqs:
        calib, M = load_seq(s)
        for fname, ent in calib.items():
            img_p = find_image(fname)
            if img_p is None:
                n_skip += 1
                continue
            img = cv2.imread(str(img_p))
            if img is None:
                n_skip += 1
                continue
            ih, iw = img.shape[:2]
            H = candidates(M, ent["K"])[mode]
            wc = np.hstack([world_centered(), np.ones((27, 1))]).T
            px = (H @ wc)
            px = (px[:2] / px[2]).T.astype(float)
            if not np.isfinite(px).all():
                n_skip += 1
                continue
            vis = ((px[:, 0] > -margin) & (px[:, 0] < iw + margin) &
                   (px[:, 1] > -margin) & (px[:, 1] < ih + margin))
            rel = f"sc{s}_{Path(fname).stem}"
            if write_yolo_pose_txt(OUT / "labels" / (rel + ".txt"), iw, ih, px, vis):
                dst = OUT / "images" / (rel + ".jpg")
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    dst.symlink_to(img_p.resolve())
                except OSError:
                    import shutil
                    shutil.copy(img_p, dst)
                n_ok += 1
            else:
                n_skip += 1
    print(f"GT: {n_ok} 帧（跳过 {n_skip}）→ {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["empiric", "make-gt"])
    ap.add_argument("--mode", default="A:M_img2tpl")
    ap.add_argument("--seq", type=int, default=1)
    ap.add_argument("--seqs", default=None)
    a = ap.parse_args()
    if a.cmd == "empiric":
        empiric(a.seq)
    else:
        make_gt(a.mode, [int(x) for x in a.seqs.split(",")] if a.seqs else None)
