# -*- coding: utf-8 -*-
"""L4 事件检测 CLI：tracks.jsonl（rtchain 产物）+ 源视频 → events.json。

流程（四源投票器的三源，物理球源 P2）：
  1) 消费 tracks.jsonl（含 kpts17）→ PoseShotDetector（姿态源）
  2) 逐分析帧读底部 ESPN 比分条 → ScoreboardSource（比分差分 → make）
  3) 可选 --audio wav → AudioKeywordSource（词检）
  4) EventFusionVoter 融合 → DATA_CONTRACT §6 events.json

用法：
  # 1) 先跑 rtchain 产出 tracks（含 kpts17）
  python cv/scripts/run_pipeline.py --video <src> --start 3250 --max-seconds 150
  # 2) 事件检测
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

from events.fusion import EventFusionVoter                     # noqa: E402
from events.pose_shot_detector import PoseShotDetector         # noqa: E402
from events.scoreboard_source import ScoreboardSource          # noqa: E402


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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True, help="rtchain run 目录（含 tracks.jsonl）")
    ap.add_argument("--audio", default=None, help="对应音轨 wav（可选，词检源）")
    ap.add_argument("--audio-model", default="small",
                    help="whisper 模型（small/base/large-v3）")
    ap.add_argument("--audio-offset", type=float, default=0.0,
                    help="音频 wav 的源时间偏移（wav 从视频 t=X 处截取则填 X）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    run_dir = Path(args.run_dir)
    meta, recs = load_tracks(run_dir)
    video_path = meta["video_path"]
    print(f"video: {Path(video_path).name}  frames={len(recs)}  "
          f"stride={meta['stride']}  device={meta.get('device')}")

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

    # 2) 比分牌源：按 tracks 的时间网格抽帧读取（切镜 reset 基准）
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
        reading = sb.read(frame, rec["t"])
        sb_readings.append(reading)
        make_events += sb.feed(reading)
    cap.release()
    ok_reads = sum(1 for r in sb_readings if r.ok)
    changed = sum(1 for r in sb_readings if r.changed)
    print(f"[score]  readings={len(sb_readings)} ok={ok_reads} changed={changed}  "
          f"make_events={len(make_events)}  ({time.monotonic()-t0:.1f}s)")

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

    # 4) 融合
    events = voter.fuse(pose.events, make_events, audio_hits)
    narratable = [e for e in events if e["narrate"]]
    print(f"\n===== 融合结果 =====")
    print(f"events={len(events)}  narratable={len(narratable)}")
    for e in events:
        mark = "★" if e["narrate"] else " "
        print(f" {mark} {e['id']}  {e['type']:<5} t={e['t'][0]:>7.2f}s  "
              f"conf={e['conf']:.2f}  verify={e['verify']}  actors={e['actors']}")

    out = Path(args.out or (run_dir / "events.json"))
    payload = {
        "schema_version": "0.1",
        "run_id": meta["run_id"],
        "events": events,
        "sources": {
            "pose_events": [vars(e) for e in pose.events],
            "make_events": make_events,
            "audio_hits": [vars(h) for h in audio_hits],
            "scoreboard_ok_ratio": round(ok_reads / max(1, len(sb_readings)), 2),
        },
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n落档: {out}")


if __name__ == "__main__":
    main()
