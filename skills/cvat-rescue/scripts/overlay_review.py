#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 rescue.jsonl 渲染成人工复核图 review/*.jpg + review_index.md。

配色纪律: conf≥0.7 绿 / 0.3-0.7 黄 / <0.3 红(人工重点);球场连线青、边界洋红;
人员 bbox 黄框;motion_blur 加 "BLUR" 标记。cv2.putText 只写 ASCII(中文会乱码)。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from court48 import COURT_EDGES, COCO17, COCO17_EDGES           # noqa: E402

GREEN, YELLOW, RED = (60, 220, 60), (60, 220, 220), (60, 60, 240)
TEAL, MAGENTA, WHITE, BLACK = (230, 180, 60), (230, 60, 230), (255, 255, 255), (0, 0, 0)


def conf_color(c):
    return GREEN if c >= 0.7 else YELLOW if c >= 0.3 else RED


def to_px(v, size):
    return int(round(v / 1000.0 * size))


def draw_record(img, rec):
    H, W = img.shape[:2]
    pts_map = {}
    for p in rec.get("court_pts") or []:
        try:
            x, y = to_px(p["x"], W), to_px(p["y"], H)
            c = float(p.get("conf", 0.5))
            pts_map[int(p["idx"])] = (x, y)
            cv2.circle(img, (x, y), 6, conf_color(c), -1)
            cv2.putText(img, f"p{p['idx']}", (x + 8, y - 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, WHITE, 1, cv2.LINE_AA)
        except (KeyError, TypeError, ValueError):
            continue
    for a, b in COURT_EDGES:
        if a in pts_map and b in pts_map:
            cv2.line(img, pts_map[a], pts_map[b], TEAL, 2, cv2.LINE_AA)
    bnd = rec.get("court_boundary") or []
    if len(bnd) >= 3:
        poly = [(to_px(p[0], W), to_px(p[1], H)) for p in bnd
                if isinstance(p, (list, tuple)) and len(p) == 2]
        if len(poly) >= 3:
            cv2.polylines(img, [np.array(poly, dtype=np.int32)], True, MAGENTA, 3, cv2.LINE_AA)

    for i, person in enumerate(rec.get("persons") or []):
        try:
            x1, y1, x2, y2 = [to_px(v, W if k % 2 == 0 else H)
                              for k, v in enumerate(person["bbox"][:4])]
        except (KeyError, TypeError, ValueError):
            continue
        cv2.rectangle(img, (x1, y1), (x2, y2), YELLOW, 2)
        jersey = person.get("jersey") or "?"
        blur = " BLUR" if person.get("motion_blur") else ""
        cv2.putText(img, f"P{i} #{jersey} {person.get('team', '?')}{blur}",
                    (x1, max(15, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    RED if person.get("motion_blur") else WHITE, 2, cv2.LINE_AA)
        kp = {}
        for name, v in (person.get("kpts") or {}).items():
            try:
                kp[name] = (to_px(v[0], W), to_px(v[1], H), float(v[2]))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
        idx_of = {n: i for i, n in enumerate(COCO17)}
        for a, b in COCO17_EDGES:
            na, nb = COCO17[a], COCO17[b]
            if na in kp and nb in kp:
                c = min(kp[na][2], kp[nb][2])
                if c < 0.2:
                    continue
                cv2.line(img, kp[na][:2], kp[nb][:2], conf_color(c), 2, cv2.LINE_AA)
        for name, (x, y, c) in kp.items():
            cv2.circle(img, (x, y), 4, conf_color(c), -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rescue", default="cvat_rescue/rescue.jsonl")
    ap.add_argument("--out-dir", default="cvat_rescue/review")
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = ["| 帧 | 类型 | 模型 | 人工结论(留空) | 备注(留空) |", "|---|---|---|---|---|"]
    n = 0
    for line in Path(a.rescue).read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if "error" in rec and not rec.get("court_pts") and not rec.get("persons"):
            rows.append(f"| {rec.get('frame')} | {rec.get('type')} | — | ERR: {str(rec.get('error'))[:40]} | |")
            continue
        roots = {"court": "tools/annot_frames", "skeleton": "tools/fast_data/b1/img"}
        fp = Path(roots.get(rec["type"], ".")) / rec["frame"]
        img = cv2.imread(str(fp))
        if img is None:
            rows.append(f"| {rec['frame']} | {rec['type']} | {rec.get('model')} | 图片缺失 | |")
            continue
        cv2.rectangle(img, (0, 0), (img.shape[1], 34), BLACK, -1)
        cv2.putText(img, f"{rec['frame']} {rec.get('model','')} pts={len(rec.get('court_pts') or [])} "
                         f"persons={len(rec.get('persons') or [])}",
                    (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, WHITE, 2, cv2.LINE_AA)
        draw_record(img, rec)
        dst = out_dir / (Path(rec["frame"]).stem + "_rescue.jpg")
        cv2.imwrite(str(dst), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        rows.append(f"| {rec['frame']} | {rec['type']} | {rec.get('model')} |  |  |")
        n += 1
    (out_dir / "review_index.md").write_text(
        "# cvat-rescue 人工复核表\n\n逐图确认:绿点直接过,黄点核对,红点重点重标;审完填结论列,才允许 export 入 CVAT。\n\n"
        + "\n".join(rows), encoding="utf-8")
    print(f"复核图 {n} 张 → {out_dir}/ (+review_index.md)")


if __name__ == "__main__":
    main()
