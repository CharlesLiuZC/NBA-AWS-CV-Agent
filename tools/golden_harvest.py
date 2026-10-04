# -*- coding: utf-8 -*-
"""黄金数据收割：云端已审帧 → YOLO-pose 训练集。

链路（docs/ANNOTATION_PLAYBOOK.md 黄金闭环）：
  1. 从云端标注器拉 labels.json（/api/labels?batch=...，token 鉴权）
  2. status=='reviewed' 的帧 = 黄金帧；kept 即用户在屏上确认过的骨骼
  3. 图像取本地 fast_data/<batch>/img（本地保留全量），写出 Ultralytics pose 格式：
     images/{train,val} + labels/{train,val}，行格式 cls cx cy w h x1 y1 v1 ...（归一化）
  4. 生成 data.yaml（kpt_shape [17,3]）供 golden_retrain.py 微调 FTv3→FTv4

用法：
  python golden_harvest.py b1                      # 正常收割
  python golden_harvest.py b1 --smoke              # 冒烟：前 24 帧用 pose 预标注充当伪黄金（不碰云端数据）
  python golden_harvest.py b1 --min-persons 1      # 只收 ≥N 人的帧（默认 1，空帧不进训练集）
输出：tools/golden_data/<batch>[_smoke]/
"""
import argparse
import json
import random
import shutil
import urllib.request
from pathlib import Path

import cv2

ROOT = Path(r"D:\Desktop\NBA AWS")
TOOLS = ROOT / "tools"
FAST = TOOLS / "fast_data"
CLOUD = "https://buge.charlesliuzc.cloud/annot"
TOKEN_FILE = TOOLS / "deploy_token.txt"


def cloud_labels(batch: str) -> dict:
    tok = TOKEN_FILE.read_text(encoding="utf-8").strip().removeprefix("TOKEN=")
    url = f"{CLOUD}/api/labels?batch={batch}&token={tok}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def write_person_label(fh, kpts, scores, W, H):
    xs = [k[0] for k in kpts if k and k[0] is not None]
    ys = [k[1] for k in kpts if k and k[1] is not None]
    if len(xs) < 5:
        return False
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    pad = 0.12 * max(x2 - x1, y2 - y1, 20)
    cx, cy = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H
    w, h = (x2 - x1 + 2 * pad) / W, (y2 - y1 + 2 * pad) / H
    parts = ["0", f"{cx:.6f}", f"{cy:.6f}", f"{w:.6f}", f"{h:.6f}"]
    for k, s in zip(kpts, scores):
        if k and k[0] is not None:
            v = 2 if (s is None or s >= 0.3) else 1
            parts += [f"{k[0] / W:.6f}", f"{k[1] / H:.6f}", str(v)]
        else:
            parts += ["0", "0", "0"]
    fh.write(" ".join(parts) + "\n")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("batch")
    ap.add_argument("--smoke", action="store_true", help="冒烟：前24帧用pose预标注当伪黄金")
    ap.add_argument("--min-persons", type=int, default=1)
    ap.add_argument("--val-frac", type=float, default=0.1)
    args = ap.parse_args()

    out = TOOLS / "golden_data" / (args.batch + ("_smoke" if args.smoke else ""))
    if out.exists():
        shutil.rmtree(out)
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        (out / sub).mkdir(parents=True)

    frames = []
    if args.smoke:
        pose = {}
        for p in sorted((FAST / args.batch / "pose").glob("chunk_*.json")):
            pose.update(json.loads(p.read_text(encoding="utf-8")))
        names = sorted(pose.keys())[:24]
        frames = [(n, pose[n]["kept"]) for n in names]
        src = "pose伪标注(smoke)"
    else:
        lab = cloud_labels(args.batch)
        fr = lab.get("frames", {})
        frames = [(f, v.get("kept", [])) for f, v in fr.items() if v.get("status") == "reviewed"]
        src = "云端已审帧"

    n_img = n_person = n_skip = 0
    random.seed(0)
    for fname, kept in frames:
        kept = [p for p in kept if p.get("kpts")]
        if len(kept) < args.min_persons:
            n_skip += 1
            continue
        imgp = FAST / args.batch / "img" / fname
        if not imgp.exists():
            n_skip += 1
            continue
        img = cv2.imread(str(imgp))
        if img is None:
            n_skip += 1
            continue
        H, W = img.shape[:2]
        split = "val" if (n_img == 0 or random.random() < args.val_frac) else "train"
        dst = out / "images" / split / fname
        if not dst.exists():
            shutil.copy(imgp, dst)
        with open(out / "labels" / split / (Path(fname).stem + ".txt"), "w") as fh:
            for p in kept:
                n_person += write_person_label(fh, p["kpts"], p.get("scores", []), W, H)
        n_img += 1

    n_tr = len(list((out / "images/train").glob("*.jpg")))
    n_va = len(list((out / "images/val").glob("*.jpg")))
    data_yaml = out / "data.yaml"
    data_yaml.write_text(
        f"path: {out.as_posix()}\ntrain: images/train\nval: images/val\n"
        f"names:\n  0: person\nkpt_shape: [17, 3]\nflip_idx: {list(range(17))}\n",
        encoding="utf-8")
    print(f"[harvest] 来源={src} 帧数={n_img} (跳过{n_skip}) 人像={n_person} "
          f"train={n_tr} val={n_va}\n[harvest] 数据集: {out}")


if __name__ == "__main__":
    main()
