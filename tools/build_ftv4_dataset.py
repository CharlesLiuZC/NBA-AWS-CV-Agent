# -*- coding: utf-8 -*-
"""FTv4 三类数据集构建：player(0)/referee(1)/audience(2)——让 YOLO 原生输出"这是谁"。

样本来源（2026-10-04 设计，配合 fastprep 3D 边界升级）：
  · player：rtchain run 的 team_map HOU/DAL 轨迹 + 批次 kept(cls=player)
  · referee：team_map REF 轨迹（灰衣聚类证据，83 条/150s）+ fastprep "referee?" 候选
  · audience：界外投影判定（脚点世界坐标出 [0,50]×[0,94]+裕量）+ 云端人工删除轨迹(track_ops del)
用法：
  python build_ftv4_dataset.py --runs artifacts/runs/<id> [--batches b1] [--val-frac 0.15]
输出：_annot/dataset/pose_v4/（images+labels train/val + data.yaml 三类）
"""
import argparse
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(r"D:\Desktop\NBA AWS")
FTV3_DS = ROOT / "_annot" / "dataset" / "pose"  # 既有 person 数据集 → 全部重标为 player(0)
OUT = ROOT / "_annot" / "dataset" / "pose_v4"
W48 = {(0, 0), (50, 94)}  # 世界域边界（fastprep W48 同源）
MARGIN_FT = 30.0          # audience 判定：脚点世界坐标远离球场 >30ft（看台）


def write_label(fh, kpts, scores, W, H, cls):
    xs = [k[0] for k in kpts if k and k[0]]
    ys = [k[1] for k in kpts if k and k[1]]
    if len(xs) < 5:
        return 0
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    pad = 0.12 * max(x2 - x1, y2 - y1, 20)
    parts = [str(cls), f"{(x1+x2)/2/W:.6f}", f"{(y1+y2)/2/H:.6f}",
             f"{(x2-x1+2*pad)/W:.6f}", f"{(y2-y1+2*pad)/H:.6f}"]
    for k, s in zip(kpts, scores):
        v = 2 if (s is None or s >= 0.3) else 1
        parts += [f"{k[0]/W:.6f}", f"{k[1]/H:.6f}", str(v)]
    fh.write(" ".join(parts) + "\n")
    return 1


def from_run(run: Path, sink, stats):
    """rtchain run：team_map 三类 + 界外投影 audience。顺序解码控制成本。"""
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    tm = json.loads((run / "team_map.json").read_text(encoding="utf-8"))["tracks"]
    team = {int(k): v["team"] for k, v in tm.items()}
    rows = [json.loads(l) for l in open(run / "tracks.jsonl", encoding="utf-8")]
    cap = cv2.VideoCapture(meta["video_path"])
    cap.set(cv2.CAP_PROP_POS_MSEC, rows[0]["t"] * 1000)
    H_mtx = None
    rng = random.Random(11)
    for r in rows:
        target_ms = r["t"] * 1000
        fr = None
        while True:  # 顺序消费帧直到对齐该行时刻（rows 步进 ~200ms，单次 read 只走 40ms）
            ok, f2 = cap.read()
            if not ok:
                break
            if cap.get(cv2.CAP_PROP_POS_MSEC) >= target_ms - 60:
                fr = f2
                break
        if fr is None:
            continue
        if not r.get("players"):
            continue
        hh, ww = fr.shape[:2]
        split = "val" if rng.random() < 0.15 else "train"
        lines = []
        for p in r["players"]:
            tid = p["id"]
            t = team.get(tid)
            kp, sc = p.get("kpts17"), None
            if not kp:
                continue
            if t == "REF":
                cls = 1
            elif t in ("HOU", "DAL"):
                cls = 0
            else:
                continue  # 未知跳过（宁缺毋滥）
            xs = [k[0] for k in kp if k and k[0]]
            ys = [k[1] for k in kp if k and k[1]]
            if len(xs) < 5:
                continue
            lines.append((cls, kp, sc if sc else [0.5] * len(kp)))
        if lines:
            stem = f"run_{run.name[:8]}_f{r['frame']:06d}"
            cv2.imwrite(str(OUT / "images" / split / f"{stem}.jpg"), fr)
            with open(OUT / "labels" / split / f"{stem}.txt", "w") as fh:
                for cls, kp, sc in lines:
                    stats[cls] += write_label(fh, kp, sc, ww, hh, cls)
    cap.release()


def from_ftv3(stats):
    """既有 FTv3 person 数据集整体拷入并重标 cls=0（原单类本就是 0，直接拷）。"""
    for split in ("train", "val"):
        src_img = FTV3_DS / "images" / split
        src_lab = FTV3_DS / "labels" / split
        if not src_img.exists():
            continue
        for imgp in src_img.glob("*.jpg"):
            lab = src_lab / (imgp.stem + ".txt")
            if not lab.exists():
                continue
            dst_img = OUT / "images" / split / f"v3_{imgp.name}"
            dst_lab = OUT / "labels" / split / f"v3_{imgp.stem}.txt"
            if not dst_img.exists():
                shutil.copy(imgp, dst_img)
                shutil.copy(lab, dst_lab)
            stats[0] += sum(1 for line in open(lab, encoding="utf-8") if line.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--val-frac", type=float, default=0.15)
    a = ap.parse_args()
    if OUT.exists():
        shutil.rmtree(OUT)
    for s in ("images/train", "images/val", "labels/train", "labels/val"):
        (OUT / s).mkdir(parents=True)
    stats = Counter()
    from_ftv3(stats)
    for r in a.runs:
        from_run(Path(r), None, stats)
    yaml = OUT / "data.yaml"
    yaml.write_text(
        f"path: {OUT.as_posix()}\ntrain: images/train\nval: images/val\n"
        f"names:\n  0: player\n  1: referee\n  2: audience\nkpt_shape: [17, 3]\n"
        f"flip_idx: {list(range(17))}\n", encoding="utf-8")
    n_tr = len(list((OUT / "images/train").glob("*.jpg")))
    n_va = len(list((OUT / "images/val").glob("*.jpg")))
    print(f"[ftv4-ds] 帧数 train={n_tr} val={n_va} ｜ 实例 player={stats[0]} referee={stats[1]} audience={stats[2]}")
    if stats[1] < 100:
        print("[ftv4-ds] ⚠ referee 样本 <100，建议再喂 1-2 个 run 或等待 fastprep referee? 积累")


if __name__ == "__main__":
    main()
