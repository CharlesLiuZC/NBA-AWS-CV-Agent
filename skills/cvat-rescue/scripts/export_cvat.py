#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 rescue.jsonl(经人工审核修订后)导出为 CVAT 预标注与标注平台队列条目。

产出(默认 cvat_rescue/cvat_export/):
- court_48.xml      CVAT for images 1.1(skeleton court,子标签 p0..p47,缺=outside)
- persons_coco17.xml 骨骼任务预标注(⚠ 导入前先把下方配置与目标任务 skeleton 子标签名对齐)
- queue_entries.json fast_annotator ⚡队列风格条目(并入 golden_queue 的 queue.json)

坐标: rescue 记录为 0-1000 归一化 → 本脚本按实际图片尺寸换算像素。
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from court48 import COCO17                                        # noqa: E402

# ── 配置:导出前与目标任务 label 对齐(云 CVAT 任务建任务脚本见 tools/cvat_setup_task.py) ──
COURT_LABEL, COURT_SUB_PREFIX = "court", "p"       # court-kpt48-137frames 已核实
POSE_LABEL = "person"                              # ⚠ S3-pose-17 任务的 skeleton 主标签名,导入前核对
POSE_SUBSTYLE = "coco17"                           # ⚠ 子标签命名风格: "coco17"=直接用部位名; "p"=p0..p16


def img_size(fp):
    img = cv2.imread(str(fp))
    if img is None:
        return None
    h, w = img.shape[:2]
    return w, h


def px(v, size):
    return round(v / 1000.0 * size, 1)


def sub_name(i):
    return COCO17[i] if POSE_SUBSTYLE == "coco17" else f"p{i}"


def add_skeleton(image_el, label, elements):
    sk = ET.SubElement(image_el, "skeleton", {
        "label": label, "z_order": "0", "outside": "0",
        "occluded": "0", "source": "manual"})
    for sub_label, xy, outside in elements:
        ET.SubElement(sk, "points", {
            "label": sub_label, "points": xy, "z_order": "0",
            "outside": "1" if outside else "0", "occluded": "0",
            "source": "manual"})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rescue", default="cvat_rescue/rescue.jsonl")
    ap.add_argument("--out-dir", default="cvat_rescue/cvat_export")
    a = ap.parse_args()
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ann_court = ET.Element("annotations")
    ET.SubElement(ann_court, "version").text = "1.1"
    ann_pose = ET.Element("annotations")
    ET.SubElement(ann_pose, "version").text = "1.1"
    queue = []

    roots = {"court": "tools/annot_frames", "skeleton": "tools/fast_data/b1/img"}
    for line in Path(a.rescue).read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        fp = Path(roots.get(rec["type"], ".")) / rec["frame"]
        size = img_size(fp)
        if not size:
            continue
        W, H = size

        if rec.get("court_pts"):
            im = ET.SubElement(ann_court, "image", {
                "name": rec["frame"], "width": str(W), "height": str(H)})
            got = {int(p["idx"]): (px(p["x"], W), px(p["y"], H))
                   for p in rec["court_pts"] if isinstance(p, dict) and "idx" in p}
            elements = [(f"{COURT_SUB_PREFIX}{i}",
                         f"{got[i][0]},{got[i][1]}" if i in got else "0,0",
                         i not in got) for i in range(48)]
            add_skeleton(im, COURT_LABEL, elements)

        if rec.get("persons"):
            im = ET.SubElement(ann_pose, "image", {
                "name": rec["frame"], "width": str(W), "height": str(H)})
            for person in rec["persons"]:
                kp = person.get("kpts") or {}
                elements = []
                for i, name in enumerate(COCO17):
                    v = kp.get(name)
                    if isinstance(v, (list, tuple)) and len(v) >= 2:
                        elements.append((sub_name(i), f"{px(v[0], W)},{px(v[1], H)}", False))
                    else:
                        elements.append((sub_name(i), "0,0", True))
                add_skeleton(im, POSE_LABEL, elements)

        queue.append({"frame": rec["frame"], "type": rec["type"],
                      "reasons": rec.get("reasons", []),
                      "review_img": f"cvat_rescue/review/{Path(rec['frame']).stem}_rescue.jpg",
                      "note": "GLM预标注已生成,待/已人工审核(见review_index.md)"})

    ET.indent(ann_court, space="  ")
    ET.indent(ann_pose, space="  ")
    ET.ElementTree(ann_court).write(out_dir / "court_48.xml", encoding="utf-8", xml_declaration=True)
    ET.ElementTree(ann_pose).write(out_dir / "persons_coco17.xml", encoding="utf-8", xml_declaration=True)
    (out_dir / "queue_entries.json").write_text(
        json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"导出 → {out_dir}/court_48.xml, persons_coco17.xml, queue_entries.json "
          f"(frames: court={len(ann_court)}, pose={len(ann_pose)})")
    print("⚠ persons_coco17.xml 导入前先核对 POSE_LABEL/POSE_SUBSTYLE 与目标任务 skeleton 子标签名一致")


if __name__ == "__main__":
    main()
