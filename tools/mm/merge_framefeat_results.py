#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""framefeat results.jsonl → 逐帧 JSON 入库合并器（质量四层门的第③层执行者）

用法: D:/anaconda3/python.exe merge_framefeat_results.py --src Hermes:results.jsonl --dst <frame_feats子目录名> [--dry]
  --src  本地 jsonl 路径(先 scp 拉回)
  --dst  knowledge_base/processed/frame_feats/ 下的子目录(自动创建)
行为: 拆逐帧 JSON; zone 词表归一(保留原词进 zone_raw); 已存在帧跳过(正序/先到优先),
  冲突帧移 <dst>/_dups/; 完成后自动跑 validate_framefeat.py 出质量报告。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FEATS = os.path.join(REPO, "knowledge_base", "processed", "frame_feats")
VALIDATOR = os.path.join(os.path.dirname(__file__), "validate_framefeat.py")

# zone 自创词归一映射(验证器 22:0x 实测 drift: bench/sideline/left 等)
ZONE_MAP = {
    "bench": "bench", "bench_area": "bench", "bench_front": "bench",
    "sideline": "sideline", "sideline_front": "sideline",
    "center_court": "top", "centre_court": "top", "midcourt": "top",
    "left": "unknown", "right": "unknown", "front": "unknown",
    "left_elbow_low": "elbow_low", "right_elbow_low": "elbow_low",
    "left_elbow_high": "elbow_high", "right_elbow_high": "elbow_high",
    "left_corner_3": "left_corner", "right_corner_3": "right_corner",
    "three_point_line": "top", "perimeter": "top", "wing": "top",
}


def norm_zone(z):
    if not isinstance(z, str):
        return "unknown", None
    zl = z.strip()
    if zl in ("paint", "elbow_high", "elbow_low", "top", "left_wing", "right_wing",
              "left_corner", "right_corner", "backcourt", "unknown", "bench", "sideline"):
        return zl, None
    if zl in ZONE_MAP:
        return ZONE_MAP[zl], zl
    low = zl.lower()
    for k, v in ZONE_MAP.items():
        if low.startswith(k):
            return v, zl
    return "unknown", zl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    dst_dir = os.path.join(FEATS, a.dst)
    dup_dir = os.path.join(dst_dir, "_dups")
    os.makedirs(dst_dir, exist_ok=True)
    added = dup = skipped = bad = 0
    for ln in open(a.src, encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        try:
            d = json.loads(ln)
        except Exception:
            bad += 1
            continue
        fr = d.get("frame", "")
        if not fr.endswith(".jpg"):
            bad += 1
            continue
        d.pop("_meta", None)
        # zone 归一
        for p in d.get("players", []) or []:
            if isinstance(p, dict) and "zone" in p:
                nz, raw = norm_zone(p["zone"])
                if raw:
                    p["zone_raw"] = raw
                p["zone"] = nz
        b = d.get("ball", {}) or {}
        if isinstance(b, dict) and "zone" in b:
            nz, raw = norm_zone(b["zone"])
            if raw:
                b["zone_raw"] = raw
            b["zone"] = nz
        name = fr.replace(".jpg", ".json")
        dst = os.path.join(dst_dir, name)
        if os.path.exists(dst):
            if not a.dry:
                os.makedirs(dup_dir, exist_ok=True)
                json.dump(d, open(os.path.join(dup_dir, name), "w", encoding="utf-8"),
                          ensure_ascii=False, indent=1)
            dup += 1
        else:
            if not a.dry:
                json.dump(d, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            added += 1
    print(f"[{a.dst}] 新增 {added} / 重叠 {dup}(→_dups) / 坏行 {bad}")
    if not a.dry and added:
        r = subprocess.run([sys.executable, VALIDATOR, dst_dir,
                            "--out", os.path.join(dst_dir, "_qa_flagged.json")],
                           capture_output=True, text=True)
        print(r.stdout[-1500:])


if __name__ == "__main__":
    main()
