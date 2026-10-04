# -*- coding: utf-8 -*-
"""L3 身份层 v1：球衣颜色分队（trackId → HOU/DAL/REF）。

方法（docs/TECH_STACK §3 最小版）：
  · 躯干 ROI：优先 kpts17 肩(5,6)-髋(11,12) 四点内缩框，缺关键点回退 bbox 上身带
  · 逐 trackId 跨帧采样（≤40 帧），HSV 中位聚合——压掉光照抖动与瞬时装载遮挡
  · 3 簇聚类（两队+裁判灰）：亮度+饱和度特征，白队=高V低S / 深色队=低V / 灰=中低S中V
  · 命名映射可配置（--flip 交换两队），默认按本场实际：白=HOU(客队白) 深=DAL(主队蓝)
    ——命名错了不影响下游颜色区分，跑 --flip 一次即可纠正
输出：<run_dir>/team_map.json {"tracks": {id: {"team": "HOU|DAL|REF|null", "white": bool}},
       "meta": {...}}, 供 overlay/事件层/解说共用。
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SH, HP = (5, 6), (11, 12)  # COCO 肩/髋索引


def torso_roi(img, p, w2=0.9):
    h_img, w_img = img.shape[:2]
    k = p.get("kpts17") or []
    if len(k) > 12 and all(k[i][2] > 0.3 for i in (5, 6, 11, 12)):
        xs = [k[i][0] for i in (5, 6, 11, 12)]
        ys = [k[i][1] for i in (5, 6)]
        x1, x2 = max(0, int(min(xs))), min(w_img, int(max(xs)))
        y1, y2 = max(0, int(min(ys))), min(h_img, int(max(ys) + 4))
    else:
        x1, y1, x2, y2 = [int(v) for v in p["bbox"]]
        bh = y2 - y1
        y2 = y1 + int(bh * 0.55)
        x1 += int((x2 - x1) * 0.2)
        x2 -= int((x2 - x1) * 0.2)
    if x2 - x1 < 6 or y2 - y1 < 6:
        return None
    return img[y1:y2, x1:x2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--flip", action="store_true", help="交换两队命名")
    ap.add_argument("--max-frames", type=int, default=40, help="每 track 采样帧数")
    a = ap.parse_args()
    run = Path(a.run_dir)

    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    rows = []
    with open(run / "tracks.jsonl", encoding="utf-8") as f:
        for line in f:
            rows.append(json.loads(line))
    # 每个出现在≥5帧的 track 采样
    by_track = defaultdict(list)
    step = max(1, len(rows) // 400)
    for r in rows[::step]:
        for p in r.get("players", []):
            by_track[p["id"]].append(r["t"])

    cap = cv2.VideoCapture(meta["video_path"])
    feats = {}
    if by_track:
        # 顺序解码：一次 seek 到段首，之后按行序只进不退（HEVC 长视频逐帧 seek 不可承受）
        need = {tid: a.max_frames for tid in by_track}
        got: dict[int, list] = defaultdict(list)
        t_start = rows[0]["t"]
        cap.set(cv2.CAP_PROP_POS_MSEC, t_start * 1000)
        for r in rows:
            if all(v <= 0 for v in need.values()):
                break
            # 视频推进到该行时间（顺序 grab）
            target_ms = r["t"] * 1000
            while True:
                ok, fr = cap.read()
                if not ok:
                    break
                if cap.get(cv2.CAP_PROP_POS_MSEC) >= target_ms - 60:
                    break
            if not ok:
                break
            for p in r.get("players", []):
                tid = p["id"]
                if need.get(tid, 0) <= 0:
                    continue
                roi = torso_roi(fr, p)
                if roi is None or roi.size < 200:
                    continue
                hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV).reshape(-1, 3)
                got[tid].append(np.median(hsv, axis=0))
                need[tid] -= 1
        for tid, hs in got.items():
            if len(hs) >= 4:
                feats[tid] = np.median(np.stack(hs), axis=0)
    cap.release()
    if not feats:
        raise SystemExit("无可用轨迹（采样全失败）")

    arr = np.stack(list(feats.values()))
    tids = list(feats)
    # 特征：V/255, S/255（亮度主导分白/深，S 辅助分灰）
    X = np.stack([arr[:, 2] / 255.0, arr[:, 1] / 255.0], axis=1)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.02)
    _, labels, _ = cv2.kmeans(X.astype(np.float32), 3, None, crit, 8, cv2.KMEANS_PP_CENTERS)
    labels = np.ravel(labels)
    cents = np.array([X[labels == i].mean(axis=0) for i in range(3)])
    # 簇命名：最亮=白队，最暗=深色队，中间=裁判灰
    order = np.argsort(-cents[:, 0])
    white_c, grey_c, dark_c = order[0], order[1], order[2]
    name_of = {white_c: "HOU", dark_c: "DAL", grey_c: "REF"}
    if a.flip:
        name_of[white_c], name_of[dark_c] = "DAL", "HOU"

    out = {"meta": {"flip": a.flip, "samples": {str(t): [round(float(v), 1) for v in feats[t]] for t in tids},
                    "cluster_centers": [[round(float(c), 3) for c in cents[i]] + [name_of[i]] for i in range(3)]},
           "tracks": {}}
    for tid, lab in zip(tids, labels):
        out["tracks"][str(tid)] = {"team": name_of[int(lab)],
                                   "hsv": [round(float(v), 1) for v in feats[tid]]}
    (run / "team_map.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    cnt = Counter(v["team"] for v in out["tracks"].values())
    print(f"[L3] 轨迹 {len(tids)} 条 → {dict(cnt)} ｜ 中心(白/灰/深): "
          f"{[(round(float(c),2), round(float(s),2), name_of[i]) for i, (c, s) in enumerate(cents)]}")
    print(f"[L3] ✅ {run / 'team_map.json'}（命名不对跑 --flip）")


if __name__ == "__main__":
    main()
