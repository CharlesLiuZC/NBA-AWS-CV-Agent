# -*- coding: utf-8 -*-
"""clip — sonnet_viz 编排 CLI。

用法:
  python tools/sonnet_viz/clip.py --t0 4510 --t1 4530 --out out.mp4
  python tools/sonnet_viz/clip.py --still 4518 --out still.png   # 单帧目检

流程: L1窗口读取 → team_assign分队 → ffmpeg抽帧 → 油漆区锚定 →
      Sonnet4.6导演(每2s) → 光绘渲染 → ffmpeg合成(带原音)。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from bisect import bisect_right
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
os.chdir(ROOT)

from sonnet_viz import director, wsio                      # noqa: E402
from sonnet_viz.render import Scene, render_frame          # noqa: E402

PY = sys.executable
VIDEO_ABS = (ROOT / wsio.VIDEO).resolve()


def build_team_map(rows: list[dict], work: Path, max_frames: int = 40) -> dict:
    """把窗口行写成迷你 run-dir, 调 cv/identity/team_assign.py 分队。"""
    run = work / "teamrun"
    run.mkdir(parents=True, exist_ok=True)
    (run / "meta.json").write_text(json.dumps({"video_path": str(VIDEO_ABS)}),
                                   encoding="utf-8")
    with open(run / "tracks.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    subprocess.run([PY, "cv/identity/team_assign.py", "--run-dir", str(run),
                    "--max-frames", str(max_frames)], check=True,
                   capture_output=True, text=True, encoding="utf-8")
    tm = json.loads((run / "team_map.json").read_text(encoding="utf-8"))
    return {tid: v.get("team") or "unknown" for tid, v in tm["tracks"].items()}


def extract_frames(t0: float, t1: float, work: Path) -> Path:
    fr = work / "frames"
    fr.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t0:.3f}", "-i",
                    str(VIDEO_ABS), "-t", f"{t1 - t0:.3f}", "-qscale:v", "2",
                    str(fr / "%06d.jpg")], check=True)
    return fr


def track_index(rows: list[dict], conf: float = 0.35) -> tuple[dict, dict]:
    """预索引: tid → [(t, cx, foot_y)] 与 tid → [(t, speed)]。"""
    pos: dict[int, list] = {}
    for r in rows:
        for p in r.get("players", []):
            if p.get("conf", 0) < conf:
                continue
            b = p["bbox"]
            pos.setdefault(p["id"], []).append((r["t"], (b[0] + b[2]) / 2, b[3]))
    speed = {}
    for tid, seq in pos.items():
        sp = []
        for i in range(1, len(seq)):
            dt = seq[i][0] - seq[i - 1][0]
            if dt <= 0:
                continue
            sp.append((seq[i][0], ((seq[i][1] - seq[i - 1][1]) ** 2 +
                                   (seq[i][2] - seq[i - 1][2]) ** 2) ** 0.5 / dt))
        speed[tid] = sp
    return pos, speed


def scene_summary(rec: dict, team_of: dict, pos: dict, speed: dict) -> dict:
    ps = []
    for p in rec.get("players", []):
        if p.get("conf", 0) < 0.45:
            continue
        b = p["bbox"]
        sp_seq = speed.get(p["id"], [])
        v = sp_seq[-1][1] if sp_seq and sp_seq[-1][0] >= rec["t"] - 0.2 else 0.0
        ps.append({"id": p["id"], "team": team_of.get(str(p["id"]), "?"),
                   "x": int((b[0] + b[2]) / 2), "foot_y": int(b[3]),
                   "h": int(b[3] - b[1]), "speed_px_s": round(v, 1)})
    return {"t": round(rec["t"], 2), "players": ps}


def dir_state_at(cache: dict, t: float, every: float) -> tuple[dict | None, str, dict | None]:
    """取 t 时刻导演状态: 最新关键帧结果 + 球插值。"""
    ts = sorted(cache)
    i = bisect_right(ts, t + 1e-6) - 1
    if i < 0 or t - ts[i] > every + 1.0:
        return None, "", None
    cur = cache[ts[i]]
    st = dict(cur)
    # 球: 与前一关键帧线性插值
    if i > 0:
        prev = cache[ts[i - 1]]
        pb, cb = (prev or {}).get("ball") or {}, (cur or {}).get("ball") or {}
        if pb.get("xy") and cb.get("xy") and ts[i] > ts[i - 1]:
            f = (t - ts[i - 1]) / (ts[i] - ts[i - 1])
            st["_ball_prev"] = pb["xy"]
            if 0 <= f <= 1:
                st["ball"] = dict(cb, xy=[pb["xy"][0] + f * (cb["xy"][0] - pb["xy"][0]),
                                          pb["xy"][1] + f * (cb["xy"][1] - pb["xy"][1])])
    cap = (cur or {}).get("caption") or ""
    return st, cap, (cur or {}).get("score")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--t0", type=float, required=True)
    ap.add_argument("--t1", type=float, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--every", type=float, default=2.0, help="导演关键帧间隔(s)")
    ap.add_argument("--hoop", default="auto", choices=["auto", "left", "right"])
    ap.add_argument("--quad", default=None,
                    help="手动四角覆盖 tl,tr,br,bl: x1,y1,x2,y2,x3,y3,x4,y4")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--still", type=float, help="只渲染该时刻单帧(目检)")
    ap.add_argument("--no-audio", action="store_true")
    a = ap.parse_args()

    work = ROOT / "tools/sonnet_viz/work"
    work.mkdir(parents=True, exist_ok=True)
    rows = wsio.load_window(wsio.DEFAULT_TRACKS, a.t0, a.t1)
    print(f"[1/6] L1 rows: {len(rows)} ({rows[0]['t']:.2f}~{rows[-1]['t']:.2f}s)")

    team_of = build_team_map(rows, work)
    n_team = sum(1 for v in team_of.values() if v != "unknown")
    print(f"[2/6] team_map: {len(team_of)} tracks ({n_team} named)")

    fr_dir = extract_frames(a.t0, a.t1, work)
    frames = sorted(fr_dir.glob("*.jpg"))
    n_out = int(round((a.t1 - a.t0) * wsio.FPS))
    print(f"[3/6] frames extracted: {len(frames)} (need {n_out})")

    samples = [cv2.imread(str(frames[min(len(frames) - 1,
                int(round((t - a.t0) * wsio.FPS)))]))
               for t in np.arange(a.t0 + 0.5, a.t1, max((a.t1 - a.t0) / 12, 0.4))]
    quad_ov = None
    if a.quad:
        quad_ov = [float(x) for x in a.quad.split(",")]
    scene = Scene(samples, hoop=a.hoop, quad_override=quad_ov)
    print(f"[4/6] court anchor: {scene.diag}")

    pos, speed = track_index(rows, a.conf)
    pos_ts = {tid: [x[0] for x in seq] for tid, seq in pos.items()}

    if a.still is None:
        kf_ts = list(np.arange(a.t0, a.t1, a.every))
        kfs = []
        for t in kf_ts:
            fi = min(int(round((t - a.t0) * wsio.FPS)), len(frames) - 1)
            img = cv2.imread(str(frames[fi]))
            small = cv2.resize(img, (1280, 720))
            ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])
            rec = wsio.nearest(rows, t) or {}
            kfs.append({"t": round(t, 3), "jpeg_bytes": buf.tobytes(),
                        "scene": scene_summary(rec, team_of, pos, speed),
                        "width": 1920, "height": 1080})
        cache = director.run_keyframes(kfs, work / "director_cache.json")
        print(f"[5/6] director keyframes: {len(cache)}")

    out_dir = work / ("still_out" if a.still is not None else "out")
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.png"):
        f.unlink()
    targets = ([a.still] if a.still is not None else
               [a.t0 + i / wsio.FPS for i in range(n_out)])
    for i, t in enumerate(targets):
        fi = min(int(round((t - a.t0) * wsio.FPS)), len(frames) - 1)
        orig = cv2.imread(str(frames[fi]))
        rec = wsio.nearest(rows, t) or {"players": []}
        trails = {}
        for p in rec.get("players", []):
            tid = p["id"]
            if tid in pos:
                k = bisect_right(pos_ts[tid], t)
                trails[tid] = [x for x in pos[tid][max(0, k - 40):k] if t - x[0] <= 1.25]
        if a.still is not None:
            st, cap, sco = None, "光绘单帧目检", None
            cache = {}
            cpath = work / "director_cache.json"
            if cpath.exists():
                cache = {float(k): v for k, v in json.loads(
                    cpath.read_text(encoding="utf-8")).items()}
                st, cap, sco = dir_state_at(cache, t, 2.0)
        else:
            st, cap, sco = dir_state_at(cache, t, a.every)
        img = render_frame(scene, orig, rec.get("players", []), team_of,
                           trails, t, st, cap, sco, conf_min=a.conf)
        cv2.imwrite(str(out_dir / (f"{i:06d}.png")), img)
    print(f"[6/6] rendered {len(targets)} -> {out_dir}")

    if a.still is not None:
        dst = Path(a.out)
        dst.parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(dst), cv2.imread(str(out_dir / "000000.png")))
        print("still saved:", dst)
        return

    dst = Path(a.out)
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", "-framerate", "25",
           "-i", str(out_dir / "%06d.png")]
    if not a.no_audio:
        cmd += ["-ss", f"{a.t0:.3f}", "-t", f"{a.t1 - a.t0:.3f}", "-i", str(VIDEO_ABS),
                "-map", "0:v", "-map", "1:a:0?"]
    cmd += ["-c:v", "libx264", "-crf", "18", "-preset", "medium",
            "-pix_fmt", "yuv420p"]
    if not a.no_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd.append(str(dst))
    subprocess.run(cmd, check=True)
    print("clip saved:", dst)


if __name__ == "__main__":
    main()
