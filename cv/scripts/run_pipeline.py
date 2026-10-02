# -*- coding: utf-8 -*-
"""实时链 CLI 入口。

示例（PowerShell，工作区根目录）：
  python cv/scripts/run_pipeline.py --profile bench --max-seconds 20
  python cv/scripts/run_pipeline.py --profile live  --max-seconds 60 --queue-size 8
  python cv/scripts/run_pipeline.py --profile holdout --max-seconds 10   # 逐帧在线、零丢帧
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cv"))

from rtchain.benchmark.metrics import MetricsCollector            # noqa: E402
from rtchain.contracts import RunMeta                             # noqa: E402
from rtchain.core.bounded_queue import BoundedQueue               # noqa: E402
from rtchain.core.segments import SceneCutDetector                # noqa: E402
from rtchain.core.state_store import StateStore                   # noqa: E402
from rtchain.perception.tracker import UltralyticsPoseTracker     # noqa: E402
from rtchain.pipeline import RealtimePipeline                     # noqa: E402
from rtchain.sources.video_file import VideoFileSource            # noqa: E402
from rtchain.writers.jsonl_writer import RunWriter                # noqa: E402


def pick_default_model(root: Path) -> str:
    """微调权重优先（Box mAP50 0.847），缺失回退预训练。"""
    ft = root / "_annot" / "runs" / "pose_finetune" / "weights" / "best.pt"
    if ft.exists():
        return str(ft)
    pt = root / "_annot" / "yolo11n-pose.pt"
    if pt.exists():
        return str(pt)
    return "yolo11n-pose.pt"


def pick_default_video(root: Path) -> Optional[str]:
    """优选目标域 1080P 对阵视频（与 benchmark.pick_benchmark_video 同口径）。"""
    vdir = root / "videos"
    if not vdir.exists():
        return None
    mp4s = sorted(vdir.glob("*.mp4"))
    for p in mp4s:
        name = p.name
        if ("1080" in name or "1080P" in name.upper()) and \
                (("独行侠" in name and "火箭" in name) or "vs" in name):
            return str(p)
    return str(mp4s[0]) if mp4s else None


def build_argparser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="NBA×AWS 深度赛场 — L1 感知实时链")
    ap.add_argument("--video", default=None, help="输入视频（默认自动挑选）")
    ap.add_argument("--model", default=None, help="YOLO 权重（默认微调 best.pt）")
    ap.add_argument("--profile", default="bench",
                    choices=["bench", "live", "holdout"],
                    help="bench=asap+丢旧帧+stride3；live=realtime+丢旧帧；"
                         "holdout=asap+背压零丢帧+逐帧（NFR-7）")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--stride", type=int, default=None, help="分析网格（默认随 profile）")
    ap.add_argument("--pacing", default=None, choices=[None, "asap", "realtime"])
    ap.add_argument("--no-drop", action="store_true",
                    help="覆盖 profile：改用背压（零丢帧）")
    ap.add_argument("--start", type=float, default=0.0,
                    help="起始秒（源时间轴绝对时间）")
    ap.add_argument("--max-seconds", type=float, default=None)
    ap.add_argument("--queue-size", type=int, default=8)
    ap.add_argument("--stale-ms", type=float, default=500.0)
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--device", default=None)
    ap.add_argument("--tracker", default="bytetrack.yaml")
    ap.add_argument("--scene-threshold", type=float, default=27.0)
    ap.add_argument("--scene-impl", default="auto", choices=["auto", "scenedetect", "hist"])
    ap.add_argument("--out", default=None, help="输出根目录（默认 artifacts/runs）")
    # 观众席过滤（沿用 run_track.py 口径，默认关闭——分辨率相关）
    ap.add_argument("--roi-y-min", type=float, default=None)
    ap.add_argument("--roi-y-max", type=float, default=None)
    ap.add_argument("--roi-h-min", type=float, default=None)
    ap.add_argument("--roi-h-max", type=float, default=None)
    return ap


def resolve_profile(args) -> dict:
    """profile → {pacing, drop_frames, stride}（显式参数可覆盖）。"""
    prof = {
        "bench":   {"pacing": "asap",     "drop_frames": True,  "stride": 3},
        "live":    {"pacing": "realtime", "drop_frames": True,  "stride": 3},
        "holdout": {"pacing": "asap",     "drop_frames": False, "stride": 1},
    }[args.profile]
    if args.pacing:
        prof["pacing"] = args.pacing
    if args.stride is not None:
        prof["stride"] = args.stride
    if args.no_drop:
        prof["drop_frames"] = False
    return prof


def run_once(root: Path, video: str, model: Optional[str] = None,
             profile: str = "bench", imgsz: int = 640, stride: Optional[int] = None,
             pacing: Optional[str] = None, drop_frames: Optional[bool] = None,
             start_seconds: float = 0.0,
             max_seconds: Optional[float] = None, queue_size: int = 8,
             stale_ms: float = 500.0, conf: float = 0.25, iou: float = 0.5,
             device: Optional[str] = None, tracker: str = "bytetrack.yaml",
             scene_impl: str = "auto", scene_threshold: float = 27.0,
             roi: Optional[dict] = None, out_base: Optional[str] = None,
             run_name: Optional[str] = None) -> dict:
    """组装并运行一次管线；返回 {summary, out_dir, meta}（供 benchmark 复用）。"""
    prof = {"pacing": pacing or ("asap" if profile != "live" else "realtime"),
            "drop_frames": True if drop_frames is None else drop_frames,
            "stride": stride if stride is not None else (1 if profile == "holdout" else 3)}

    source = VideoFileSource(video, start_seconds=start_seconds)
    trk = UltralyticsPoseTracker(model or pick_default_model(root), imgsz=imgsz,
                                  device=device, conf=conf, iou=iou, tracker=tracker)
    scene_cut = SceneCutDetector(threshold=scene_threshold, force=scene_impl)
    store = StateStore(stale_after_ms=stale_ms)

    run_id = run_name or f"{time.strftime('%Y%m%d-%H%M%S')}-{source.video_id}"
    out_dir = Path(out_base or (root / "artifacts" / "runs")) / run_id
    meta = RunMeta(
        run_id=run_id, video_id=source.video_id, video_path=source.path,
        online_first_pass=True,
        cache_bypass_reason="competition_holdout" if profile == "holdout" else None,
        fps=source.fps, analysis_hz=round(source.fps / prof["stride"], 2),
        imgsz=imgsz, stride=prof["stride"], pacing=prof["pacing"],
        drop_policy="drop_oldest" if prof["drop_frames"] else "block",
        tracker=tracker, model=model or pick_default_model(root),
        device=trk.device,
        ultralytics_ver=trk.version, scene_cut_impl=scene_cut.impl)
    writer = RunWriter(str(out_dir), meta)
    metrics = MetricsCollector()
    q = BoundedQueue(maxsize=queue_size)

    pipe = RealtimePipeline(source=source, tracker=trk, scene_cut=scene_cut,
                            state_store=store, writer=writer, metrics=metrics,
                            bounded_queue=q, stride=prof["stride"],
                            max_seconds=max_seconds, pacing=prof["pacing"],
                            drop_frames=prof["drop_frames"], roi=roi)
    summary = pipe.run()
    source.release()
    return {"summary": summary, "out_dir": str(out_dir), "meta": meta.to_dict()}


def main() -> None:
    args = build_argparser().parse_args()
    prof = resolve_profile(args)
    roi = None
    if args.roi_y_min is not None and args.roi_y_max is not None:
        roi = {"y_min": args.roi_y_min, "y_max": args.roi_y_max,
               "h_min": args.roi_h_min or 0.0, "h_max": args.roi_h_max or 1e9}

    video = args.video or pick_default_video(ROOT)
    if not video:
        sys.exit("未找到输入视频，请用 --video 指定")

    res = run_once(
        ROOT, video=video, model=args.model, profile=args.profile,
        imgsz=args.imgsz, stride=prof["stride"], pacing=prof["pacing"],
        drop_frames=prof["drop_frames"], start_seconds=args.start,
        max_seconds=args.max_seconds,
        queue_size=args.queue_size, stale_ms=args.stale_ms,
        conf=args.conf, iou=args.iou, device=args.device, tracker=args.tracker,
        scene_impl=args.scene_impl, scene_threshold=args.scene_threshold,
        roi=roi, out_base=args.out)

    s = res["summary"]
    print("\n===== run 完成 =====")
    print(f"out_dir        : {res['out_dir']}")
    print(f"badge          : {res['meta']['badge']}  drop_policy={res['meta']['drop_policy']}"
          f"  stride={res['meta']['stride']}  pacing={res['meta']['pacing']}")
    print(f"frames         : processed={s['frames_processed']}  "
          f"players/frame(mean)={s['players_per_frame_mean']}")
    age = s["capture_to_commit_ms"]
    print(f"state age (ms) : p50={age['p50']}  p95={age['p95']}  max={age['max']}   ← 核心指标")
    pv = s["perceive_ms"]
    print(f"perceive (ms)  : p50={pv['p50']}  p95={pv['p95']}")
    qst = s["queue"]
    print(f"queue          : pushed={qst.get('pushed')} dropped={qst.get('dropped')} "
          f"hwm={qst.get('high_water_mark')}/{qst.get('maxsize')}")
    print(f"scene cuts     : {s['scene_cuts']} @ {s['scene_cut_ts']}")
    print(f"effective fps  : {s['effective_analysis_fps']}  (wall {s['wall_elapsed_s']}s)")


if __name__ == "__main__":
    main()
