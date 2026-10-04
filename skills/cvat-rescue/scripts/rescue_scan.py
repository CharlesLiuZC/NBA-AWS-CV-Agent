#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 CV 检测低置信/漏检帧 → cvat-rescue 候选清单 candidates.jsonl。

来源与规则:
1) pose chunks(默认 tools/fast_data/b1/pose/chunk_*.json):
   - person_low: 人员平均 kp 分 <0.35 或 ≥6 个点 <0.3
   - frame_miss: n_raw>0 但 kept==0(全丢)
   - drop_miss : kept 数比上一帧骤降 ≥2 且 <3(疑似漏跟,高速移动常见)
2) pred_court.csv(默认 tools/pred_court/pred_court.csv):
   - court_low: conf<0.3 的点 ≥1 或 该帧总点数 <6(D3 痛点阈值)

每行输出: {type, frame, frame_root, t?, reasons[], prior}
prior 会注入 vlm_rescue 的 prompt(邻帧/本帧检测先验,可能带错,仅供参考)。
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]          # 仓库根
sys.path.insert(0, str(Path(__file__).resolve().parent))
from court48 import COCO17                          # noqa: E402


def scan_pose(pose_dir: Path, pose_root_hint: Path):
    out = []
    prev_kept = None
    for chunk in sorted(pose_dir.glob("chunk_*.json")):
        try:
            data = json.loads(chunk.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            print(f"[skip] {chunk.name}: {e}")
            continue
        for fname, rec in data.items():
            kept = rec.get("kept") or []
            n_raw = rec.get("n_raw", 0)
            reasons, prior_persons = [], []

            if n_raw > 0 and not kept:
                reasons.append(f"frame_miss: n_raw={n_raw} 但 kept=0")
            if prev_kept is not None and kept and prev_kept - len(kept) >= 2 and len(kept) < 3:
                reasons.append(f"drop_miss: kept {prev_kept}→{len(kept)}")

            for p in kept:
                scores = p.get("scores") or []
                if not scores:
                    continue
                mean_s = sum(scores) / len(scores)
                low_n = sum(1 for s in scores if s < 0.3)
                if mean_s < 0.35 or low_n >= 6:
                    reasons.append(f"person_low: mean={mean_s:.2f} low_n={low_n}")
                # 先验:保留 conf≥0.5 的点(≤6 个)供 prompt(前 3 人,防 prompt 过长)
                good = [(COCO17[i] if i < len(COCO17) else str(i),
                         round(p["kpts"][i][0], 1), round(p["kpts"][i][1], 1),
                         round(scores[i], 2))
                        for i in range(min(len(scores), len(p.get("kpts") or [])))
                        if scores[i] >= 0.5][:6]
                if good:
                    prior_persons.append(good)

            if reasons:
                out.append({"type": "skeleton", "frame": fname,
                            "frame_root": str(pose_root_hint), "t": rec.get("t"),
                            "reasons": reasons[:6],
                            "prior": {"kept_n": len(kept), "n_raw": n_raw,
                                      "persons": prior_persons[:3]}})
            prev_kept = len(kept) if kept is not None else prev_kept
    return out


def scan_court(csv_path: Path, court_root_hint: Path):
    frames: dict[str, list] = {}
    for row in csv.DictReader(open(csv_path, encoding="utf-8")):
        frames.setdefault(row["frame"], []).append(
            (int(row["pt_idx"]), float(row["x"]), float(row["y"]), float(row["conf"])))
    out = []
    for fname, pts in sorted(frames.items()):
        low = [(i, round(x, 1), round(y, 1), round(c, 2))
               for i, x, y, c in pts if c < 0.3]
        if low or len(pts) < 6:
            reasons = [f"court_low: {len(low)} 点 conf<0.3" if low else "",
                       f"court_few: 仅 {len(pts)}/48 点" if len(pts) < 6 else ""]
            out.append({"type": "court", "frame": fname,
                        "frame_root": str(court_root_hint),
                        "reasons": [r for r in reasons if r],
                        "prior": {"n_pts": len(pts), "low_pts": low[:15]}})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pose-dir", default=str(ROOT / "tools/fast_data/b1/pose"))
    ap.add_argument("--pred-csv", default=str(ROOT / "tools/pred_court/pred_court.csv"))
    ap.add_argument("--pose-root", default=str(ROOT / "tools/fast_data/b1/img"))
    ap.add_argument("--court-root", default=str(ROOT / "tools/annot_frames"))
    ap.add_argument("--out", default="cvat_rescue/candidates.jsonl")
    a = ap.parse_args()

    cands = scan_pose(Path(a.pose_dir), Path(a.pose_root))
    n_pose = len(cands)
    cands += scan_court(Path(a.pred_csv), Path(a.court_root))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for c in cands:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"候选 {len(cands)} 条(skeleton {n_pose} + court {len(cands) - n_pose}) → {a.out}")
    from collections import Counter
    print(Counter(c["type"] for c in cands))


if __name__ == "__main__":
    main()
