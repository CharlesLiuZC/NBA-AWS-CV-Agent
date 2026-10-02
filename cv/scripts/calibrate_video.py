# -*- coding: utf-8 -*-
"""L2 空间层验证 CLI：对视频跑 M0-M7 标定管线，输出段级 calibration.json（D3 门禁证据）。

用法：
  python cv/scripts/calibrate_video.py --max-seconds 30
  python cv/scripts/calibrate_video.py --video <path> --stride 3 --keyframe-interval 30
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cv"))

from rtchain.core.segments import SceneCutDetector          # noqa: E402
from rtchain.sources.video_file import VideoFileSource      # noqa: E402
from spatial.calibrator import CourtCalibrator              # noqa: E402

MODEL = str(ROOT / "_annot" / "spatial" / "court_kpt.pt")


def pick_video(root: Path) -> str:
    vdir = root / "videos"
    for p in sorted(vdir.glob("*.mp4")):
        if "1080" in p.name and ("独行侠" in p.name or "火箭" in p.name):
            return str(p)
    return str(sorted(vdir.glob("*.mp4"))[0])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=None)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--max-seconds", type=float, default=30.0)
    ap.add_argument("--stride", type=int, default=3, help="标定网格（3=10Hz 口径；1=逐帧）")
    ap.add_argument("--keyframe-interval", type=int, default=30)
    ap.add_argument("--imgsz", type=int, default=640,
                    help="640 实测更稳（960 部分帧零检出，尺度敏感）")
    ap.add_argument("--scene-impl", default="auto", choices=["auto", "hist", "scenedetect"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--save-minimaps", type=int, default=6, help="保存可视化帧数")
    args = ap.parse_args()

    video = args.video or pick_video(ROOT)
    src = VideoFileSource(video)
    calib = CourtCalibrator(args.model, imgsz=args.imgsz, device="cpu",
                            keyframe_interval=args.keyframe_interval)
    cutter = SceneCutDetector(force=args.scene_impl)

    segs: list[dict] = []
    cur = None
    frame_records: list[dict] = []
    vis: list[np.ndarray] = []
    t0 = time.monotonic()

    for idx, t, _wall, frame in src.frames("asap", args.max_seconds):
        if args.stride > 1 and idx % args.stride:
            continue
        cut = cutter.process(frame, t)
        if cut or cur is None:
            if cut:
                calib.reset_carry()   # 契约 I-4：切镜清 carry（防跨段污染）
            if cur is not None:
                segs.append(_close_seg(cur))
            cur = {"seg_id": len(segs), "t0": t, "t1": t, "frames": 0,
                   "errs": [], "ok_flags": [], "methods": {}}
        res = calib.process_frame(frame)
        cur["t1"] = t
        cur["frames"] += 1
        cur["ok_flags"].append(res.ok)
        q = res.quality
        frame_records.append({"frame": idx, "t": round(t, 3),
                              "seg_id": cur["seg_id"], "quality": q,
                              "reproj_px": res.reproj_err_px,
                              "method": res.method, "origin": res.origin,
                              "n_inliers": res.n_inliers, "n_mapped": res.n_mapped,
                              "detect_ms": round(res.detect_ms, 1)})
        if res.ok:
            cur["errs"].append(res.reproj_err_px)
        cur["methods"][res.method] = cur["methods"].get(res.method, 0) + 1
        if len(vis) < args.save_minimaps and res.ok and res.quality == "ok" \
                and res.n_inliers >= 8:
            vis.append(_draw(frame, res))
    if cur is not None:
        segs.append(_close_seg(cur))

    elapsed = time.monotonic() - t0
    n_frames = sum(s["frames"] for s in segs)
    main_segs = [s for s in segs if s["angle"] == "main"]
    main_frames = sum(s["frames"] for s in main_segs)
    main_valid_frames = sum(s["valid_frames"] for s in main_segs)
    main_coverage = main_valid_frames / main_frames if main_frames else 0.0
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "video": video,
        "model": args.model,
        "imgsz": args.imgsz,
        "scene_cut_impl": cutter.impl,
        "scene_cuts": cutter.cuts,
        "gate": {"reproj_ok_px": 8.0, "reproj_edge_px": 15.0,
                 "coverage_min": 0.90, "note": "D3 门禁口径【待取证-v3.0原文】；"
                 "coverage 按主视角段（angle=main）口径"},
        "summary": {
            "frames_processed": n_frames,
            "wall_elapsed_s": round(elapsed, 1),
            "calib_fps": round(n_frames / elapsed, 1) if elapsed else None,
            "valid_frames": sum(1 for r in frame_records if r["quality"] == "ok"),
            "edge_frames": sum(1 for r in frame_records if r["quality"] == "edge"),
            "invalid_frames": sum(1 for r in frame_records if r["quality"] == "invalid"),
            "main_segments": len(main_segs),
            "main_frames": main_frames,
            "main_coverage": round(main_coverage, 3),
            "main_valid_segs": sum(1 for s in main_segs if s["valid"]),
        },
        "segments": segs,
        "frame_records_head": frame_records[:200],
    }
    out = Path(args.out or (ROOT / "artifacts" / "spatial" /
                            f"calibration-{time.strftime('%Y%m%d-%H%M%S')}.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for i, v in enumerate(vis):
        p = out.parent / f"vis_seg{i}.jpg"
        cv2.imwrite(str(p), v, [cv2.IMWRITE_JPEG_QUALITY, 80])

    print("\n===== L2 标定验证（D3） =====")
    print(f"video        : {Path(video).name}")
    print(f"frames       : {n_frames}  (calib {payload['summary']['calib_fps']} fps, "
          f"wall {elapsed:.0f}s)")
    print(f"quality      : ok={payload['summary']['valid_frames']}  "
          f"edge={payload['summary']['edge_frames']}  "
          f"invalid={payload['summary']['invalid_frames']}")
    print(f"main segs    : {main_segs and len(main_segs)}  主段coverage={main_coverage:.2f}  "
          f"主段valid={payload['summary']['main_valid_segs']}/{len(main_segs)}  ← D3 口径")
    print(f"scene cuts   : {cutter.cuts} ({cutter.impl})")
    for s in segs:
        print(f"  seg{s['seg_id']}: {s['frames']:>3}帧 [{s['angle']:<5}] coverage={s['validity']['coverage']:.2f} "
              f"reproj_p50={s['reproj_p50_px']} p95={s['reproj_p95_px']} "
              f"valid={s['valid']} origin={s['origin_hist']}")
    print(f"落档: {out}")


def _close_seg(cur: dict) -> dict:
    errs = sorted(e for e in cur["errs"] if e is not None)
    n = cur["frames"]
    n_ok = sum(1 for r in cur["ok_flags"] if r)   # ok 帧含 ECC 传播帧
    # M1 主视角段分类：court 检出率 ≥50% 为主机位（碎镜头/特写段本该静默，
    # D3 coverage 按主段口径评估——对齐 PRD「切镜静默」与 DATA_CONTRACT angle 字段）
    detect_rate = n_ok / n if n else 0.0
    angle = "main" if detect_rate >= 0.50 else "other"

    def pct(q):
        return round(errs[min(len(errs) - 1, int(q / 100 * (len(errs) - 1)))], 1) if errs else None

    coverage = n_ok / n if n else 0.0
    p50, p95 = pct(50), pct(95)
    mean = round(sum(errs) / len(errs), 1) if errs else None
    return {
        "seg_id": cur["seg_id"], "t": [round(cur["t0"], 2), round(cur["t1"], 2)],
        "frames": n, "valid_frames": n_ok, "angle": angle,
        "reproj_p50_px": p50, "reproj_p95_px": p95, "reproj_mean_px": mean,
        "validity": {"coverage": round(coverage, 3)},
        "valid": bool(angle == "main" and coverage >= 0.90
                      and p95 is not None and p95 <= 15.0),
        "origin_hist": cur["methods"],
    }


def _draw(frame: np.ndarray, res) -> np.ndarray:
    vis = frame.copy()
    q = res.quality
    color = (0, 255, 0) if q == "ok" else (0, 200, 255)
    txt = f"seg calib {q} err={res.reproj_err_px:.1f}px inliers={res.n_inliers}/{res.n_mapped} {res.method}"
    cv2.putText(vis, txt, (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 4)
    cv2.putText(vis, txt, (30, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, color, 2)
    return vis


if __name__ == "__main__":
    main()
