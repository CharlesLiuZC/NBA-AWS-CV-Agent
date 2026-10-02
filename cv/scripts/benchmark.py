# -*- coding: utf-8 -*-
"""Gate 0-7 双档 benchmark：640/960 × 丢帧/背压，观测重心 = state age p50/p95 + 队列行为。

用法：
  python cv/scripts/benchmark.py --max-seconds 20
  python cv/scripts/benchmark.py --video <path> --max-seconds 10 --configs 640,960
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "cv"))
sys.path.insert(0, str(ROOT / "cv" / "scripts"))

from run_pipeline import run_once  # noqa: E402


def pick_benchmark_video(root: Path):
    """优先 1080p 的火箭/独行侠对阵（目标域），否则第一个 mp4。"""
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


DEFAULT_CONFIGS = [
    # 10Hz 档用 realtime 节奏：观测"生产 10Hz vs 消费能力"的稳态与 state age
    # （asap 爆读会把队列打满，丢帧数字反映的是读取速率而非分析瓶颈）
    {"name": "640@10Hz-live",   "imgsz": 640, "stride": 3, "drop": True,  "pacing": "realtime"},
    {"name": "960@10Hz-live",   "imgsz": 960, "stride": 3, "drop": True,  "pacing": "realtime"},
    # 逐帧背压档：纯吞吐上限（holdout NFR-7 形态）
    {"name": "640@full-block",  "imgsz": 640, "stride": 1, "drop": False, "pacing": "asap"},
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-seconds", type=float, default=20.0)
    ap.add_argument("--queue-size", type=int, default=8)
    ap.add_argument("--out", default=None, help="汇总 JSON 输出路径")
    args = ap.parse_args()

    video = args.video or pick_benchmark_video(ROOT)
    if not video:
        sys.exit("未找到基准视频，请用 --video 指定")

    results = []
    for cfg in DEFAULT_CONFIGS:
        print(f"\n>>> 配置 {cfg['name']} (imgsz={cfg['imgsz']} stride={cfg['stride']} "
              f"drop={cfg['drop']}) …", flush=True)
        res = run_once(ROOT, video=video, model=args.model, profile="bench",
                       imgsz=cfg["imgsz"], stride=cfg["stride"],
                       drop_frames=cfg["drop"], pacing=cfg.get("pacing", "asap"),
                       max_seconds=args.max_seconds,
                       queue_size=args.queue_size,
                       run_name=f"bench-{cfg['name']}-{time.strftime('%Y%m%d-%H%M%S')}")
        s = res["summary"]
        results.append({"config": cfg, "video": video, "summary": s,
                        "out_dir": res["out_dir"]})
        age = s["capture_to_commit_ms"]
        q = s["queue"]
        print(f"    processed={s['frames_processed']}  age_p50={age['p50']}ms "
              f"age_p95={age['p95']}ms  perceive_p50={s['perceive_ms']['p50']}ms  "
              f"dropped={q.get('dropped')}  hwm={q.get('high_water_mark')}  "
              f"eff_fps={s['effective_analysis_fps']}")

    # 汇总表
    out_path = Path(args.out or (ROOT / "artifacts" / "benchmarks" /
                                 f"bench-{time.strftime('%Y%m%d-%H%M%S')}.json"))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "video": video,
        "note": "Gate 0-7：观测重心 = state age p50/p95 与队列行为（非裸 mAP/FPS）；"
                "本机 torch 为 CPU 版（2026-10-02），数字按 CPU 口径解读。",
        "configs": results,
    }
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    print("\n===== benchmark 汇总 =====")
    header = f"{'config':<18}{'proc':>6}{'age_p50':>9}{'age_p95':>9}{'per_p50':>9}{'drop':>7}{'hwm':>5}{'fps':>7}"
    print(header)
    print("-" * len(header))
    for r in results:
        s, c = r["summary"], r["config"]
        print(f"{c['name']:<18}{s['frames_processed']:>6}"
              f"{str(s['capture_to_commit_ms']['p50']):>9}"
              f"{str(s['capture_to_commit_ms']['p95']):>9}"
              f"{str(s['perceive_ms']['p50']):>9}"
              f"{str(s['queue'].get('dropped')):>7}"
              f"{str(s['queue'].get('high_water_mark')):>5}"
              f"{str(s['effective_analysis_fps']):>7}")
    print(f"\n汇总已写入: {out_path}")


if __name__ == "__main__":
    main()
