# -*- coding: utf-8 -*-
"""L4 事件检测 CLI：tracks.jsonl（rtchain 产物）+ 源视频 → events.json。

流程（四源投票器的三源，物理球源 P2）+ L2↔L4 集成（HANDOFF §7.2）：
  1) 消费 tracks.jsonl（含 kpts17）→ PoseShotDetector（姿态源）
  2) 逐分析帧读底部 ESPN 比分条 → ScoreboardSource（比分差分 → make）
     同一遍帧循环内联 L2 标定（CourtCalibrator，默认开，--no-calib 关闭）→
     CalibrationTimeline；切镜同步 reset_carry + 分段
  3) 可选 --audio wav → AudioKeywordSource（词检）
  4) court 过滤：姿态事件 foot 投影半场，场外（>margin）丢弃——压看台误报；
     场内回填 zone + 出手距离；无同时镜段有效 H → 保留不滤（I-2 无证据不判）
  5) EventFusionVoter 融合 → DATA_CONTRACT §6 events.json（含 segments 段级标定摘要）

用法（单命令全链）：
  # 1) 先跑 rtchain 产出 tracks（含 kpts17）
  python cv/scripts/run_pipeline.py --video <src> --start 3250 --max-seconds 150
  # 2) 事件检测 + 内联标定
  python cv/scripts/detect_events.py --run-dir artifacts/runs/<run_id> [--audio seg.wav]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cv"))

from events.court_filter import court_filter                     # noqa: E402
from events.fusion import EventFusionVoter                       # noqa: E402
from events.pose_shot_detector import PoseShotDetector           # noqa: E402
from events.scoreboard_source import ScoreboardSource            # noqa: E402
from spatial.alignment import CalibrationTimeline                # noqa: E402

DEFAULT_CALIB_MODEL = str(ROOT / "_annot" / "spatial" / "court_kpt.pt")


def load_tracks(run_dir: Path) -> tuple:
    """读 meta.json + tracks.jsonl。"""
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    recs = []
    with open(run_dir / "tracks.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                recs.append(json.loads(line))
    return meta, recs


def build_calibrator(args) -> tuple:
    """内联标定器（失败优雅降级 → None）。返回 (calibrator, timeline)。"""
    if not args.with_calib:
        return None, None
    try:
        from spatial.calibrator import CourtCalibrator
        calib = CourtCalibrator(args.calib_model, imgsz=args.calib_imgsz,
                                device="cpu")
        tl = CalibrationTimeline()
        return calib, tl
    except Exception as e:                    # 模型缺失等 → 不带标定继续
        print(f"[calib]  SKIP: {type(e).__name__}: {str(e)[:80]}")
        return None, None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True, help="rtchain run 目录（含 tracks.jsonl）")
    ap.add_argument("--audio", default=None, help="对应音轨 wav（可选，词检源）")
    ap.add_argument("--audio-model", default="small",
                    help="whisper 模型（small/base/large-v3）")
    ap.add_argument("--audio-offset", type=float, default=0.0,
                    help="音频 wav 的源时间偏移（wav 从视频 t=X 处截取则填 X）")
    ap.add_argument("--with-calib", action=argparse.BooleanOptionalAction,
                    default=True, help="内联 L2 标定（court 过滤 + zone 回填）")
    ap.add_argument("--calib-model", default=DEFAULT_CALIB_MODEL)
    ap.add_argument("--calib-imgsz", type=int, default=640,
                    help="640 实测更稳（court 模型尺度敏感）")
    ap.add_argument("--offcourt-max-ft", type=float, default=60.0,
                    help="场外证据上限（ft）：超出视为单应外推爆炸→无证据保留")
    ap.add_argument("--max-shot-dist-ft", type=float, default=35.0,
                    help="出手距离物理上限（ft）；超出判非投篮姿态")
    ap.add_argument("--burst-window-s", type=float, default=1.5,
                    help="同镜段出手候选抑制窗（s）：庆祝连发/重复触发")
    ap.add_argument("--offense-direction", default=None, choices=["left", "right"],
                    help="manual_anchor：段级进攻方向人工锚点（不填则置空，I-2）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    run_dir = Path(args.run_dir)
    meta, recs = load_tracks(run_dir)
    video_path = meta["video_path"]
    print(f"video: {Path(video_path).name}  frames={len(recs)}  "
          f"stride={meta['stride']}  device={meta.get('device')}  "
          f"calib={'on' if args.with_calib else 'off'}")

    calib, timeline = build_calibrator(args)
    pose = PoseShotDetector(frame_h=1080.0)
    sb = ScoreboardSource()
    voter = EventFusionVoter()

    # 1) 姿态源：逐记录消费
    t0 = time.monotonic()
    for rec in recs:
        if rec.get("cut"):
            pose.reset_segment(rec["seg_id"])
        pose.process_frame(rec["seg_id"], rec["t"], rec.get("players", []))
    print(f"[pose]   events={len(pose.events)}  ({time.monotonic()-t0:.1f}s)")

    # 2) 比分牌源 + 内联标定：同一遍帧循环（按 tracks 时间网格抽帧）
    t0 = time.monotonic()
    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    make_events, sb_readings = [], []
    for rec in recs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(rec["t"] * fps))
        ok, frame = cap.read()
        if not ok:
            continue
        if rec.get("cut"):
            sb.reset()
            if calib is not None:
                calib.reset_carry()            # 契约 I-4：切镜清 carry
                timeline.cut(rec["t"])
        reading = sb.read(frame, rec["t"])
        sb_readings.append(reading)
        make_events += sb.feed(reading)
        if calib is not None:
            res = calib.process_frame(frame)
            timeline.add(rec["t"], res)
    cap.release()
    ok_reads = sum(1 for r in sb_readings if r.ok)
    changed = sum(1 for r in sb_readings if r.changed)
    print(f"[score]  readings={len(sb_readings)} ok={ok_reads} changed={changed}  "
          f"make_events={len(make_events)}  ({time.monotonic()-t0:.1f}s)")
    if timeline is not None:
        segs_ok = sum(1 for s in timeline.segments_summary() if s["coverage"] > 0)
        print(f"[calib]  segs={len(timeline.segments_summary())} "
              f"seg_with_valid_H={segs_ok}")

    # 3) 音轨词检（可选；hit t + offset → 源视频绝对时间）
    audio_hits = []
    if args.audio:
        t0 = time.monotonic()
        try:
            from events.audio_keyword_source import AudioKeywordSource
            src = AudioKeywordSource(model_size=args.audio_model)
            audio_hits = src.shot_hits(args.audio)
            for h in audio_hits:
                h.t += args.audio_offset
            print(f"[audio]  hits={len(audio_hits)}  "
                  f"({time.monotonic()-t0:.1f}s)  words={[h.word for h in audio_hits][:8]}")
        except Exception as e:
            print(f"[audio]  SKIP: {type(e).__name__}: {str(e)[:80]}")

    # 4) L2↔L4 court 过滤 + zone 回填
    kept_pose, court_stats = court_filter(
        pose.events, timeline,
        max_shot_dist_ft=args.max_shot_dist_ft,
        offcourt_max_ft=args.offcourt_max_ft,
        burst_window_s=args.burst_window_s)
    if timeline is not None:
        print(f"[court]  kept={court_stats['kept']} "
              f"offcourt={court_stats['dropped_offcourt']} "
              f"implausible={court_stats['dropped_implausible']} "
              f"burst={court_stats['dropped_burst']} "
              f"no_calib={court_stats['no_calibration']} "
              f"why_none={dict(timeline.why_counts)}")
        for d in court_stats["dropped_offcourt_detail"]:
            print(f"         drop(off)  t={d['t']} (seg{d['seg']} id{d['id']}) "
                  f"xy={d['xy_ft']} dist={d.get('dist_ft')}")
        for d in court_stats["dropped_implausible_detail"]:
            print(f"         drop(imp)  t={d['t']} (seg{d['seg']} id{d['id']}) "
                  f"xy={d['xy_ft']} dist={d['dist_ft']} zone={d['zone']}")
        for d in court_stats["dropped_burst_detail"]:
            print(f"         drop(bst)  t={d['t']} (seg{d['seg']} id{d['id']})")

    # 5) 融合
    events = voter.fuse(kept_pose, make_events, audio_hits)
    narratable = [e for e in events if e["narrate"]]
    zoned = sum(1 for e in events if e["zone"])
    print(f"\n===== 融合结果 =====")
    print(f"events={len(events)}  narratable={len(narratable)}  with_zone={zoned}")
    for e in events:
        mark = "★" if e["narrate"] else " "
        print(f" {mark} {e['id']}  {e['type']:<5} t={e['t'][0]:>7.2f}s  "
              f"conf={e['conf']:.2f}  verify={e['verify']:<18} "
              f"zone={e['zone']:<10} actors={e['actors']}")

    # 6) 落档（segments 段级标定摘要 + offense_direction 锚点）
    segments = []
    if timeline is not None:
        segments = timeline.segments_summary()
        for s in segments:
            s["offense_direction"] = args.offense_direction   # manual_anchor | null
            s["offense_direction_src"] = ("manual_anchor"
                                          if args.offense_direction else None)
    out = Path(args.out or (run_dir / "events.json"))
    payload = {
        "schema_version": "0.1",
        "run_id": meta["run_id"],
        "events": events,
        "segments": segments,
        "sources": {
            "pose_events": [vars(e) for e in kept_pose],
            "make_events": make_events,
            "audio_hits": [vars(h) for h in audio_hits],
            "scoreboard_ok_ratio": round(ok_reads / max(1, len(sb_readings)), 2),
            "court_filter": court_stats,
        },
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n落档: {out}")


if __name__ == "__main__":
    main()
