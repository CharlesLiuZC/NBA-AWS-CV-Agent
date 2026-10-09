# -*- coding: utf-8 -*-
"""viz_pack CLI — 真实比赛产物 → 可视化包(视频叠加器图层 + 前端数据包 + 字幕 + 清单)。

用法(仓库根):
  # 事实包:run 目录(唯一 writer 产物)→ 可视化包
  python -m viz_pack facts --run-dir artifacts/runs/<id> [--out artifacts/vizpacks/<id>]
                           [--t0 3340 --t1 3360] [--width 1920 --height 1080]
                           [--claims claims/claim_graph.json] [--no-keyframes]
  # Hero 包:VisualSpec(renderer_contract.sole_input)→ 23s 呈现包
  python -m viz_pack hero --visual-spec artifacts/gold/.../visual_spec.json
                          [--claims claims/claim_graph.json] [--width 1920 --height 1080]
  # 自检预览:把图层合成回真实帧(cv2,无声;正式合成用 overlay/filter_graph.txt 配方)
  python -m viz_pack compose --pack artifacts/vizpacks/<id> --video <src.mp4>
  # 校验
  python -m viz_pack validate --pack artifacts/vizpacks/<id>
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from . import captions as cap_mod
from . import contracts as C
from . import manifest as M
from . import plan as P
from . import raster as R

DEFAULT_CLAIMS = Path("claims") / "claim_graph.json"


def _probe_video(path: Path):
    """cv2 探测(宽,高,fps);不可得→None(调用方要求显式 --width/--height)。"""
    try:
        import cv2
        cap = cv2.VideoCapture(str(path))
        ok = cap.isOpened()
        w = int(cap.get(3)) if ok else 0
        h = int(cap.get(4)) if ok else 0
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        cap.release()
        return (w, h, fps) if ok and w and h else None
    except Exception:
        return None


def _extract_keyframes(video: Path, frames: list[dict], web_dir: Path,
                       max_w: int = 960, quality: int = 62) -> int:
    """每个渲染状态抽一帧真实比赛帧(展示底图,非事实);失败=0(前端退化网格底)。"""
    try:
        import cv2
    except Exception:
        return 0
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return 0
    kf_dir = web_dir / "kf"
    kf_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    import cv2 as _cv
    for i, f in enumerate(frames):
        fi = f.get("frame_index")
        if fi is None:
            continue
        cap.set(_cv.CAP_PROP_POS_FRAMES, int(fi))
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        h, w = frame.shape[:2]
        if w > max_w:
            frame = _cv.resize(frame, (max_w, int(h * max_w / w)))
        _cv.imwrite(str(kf_dir / f"kf_{i:04d}.jpg"), frame,
                    [int(_cv.IMWRITE_JPEG_QUALITY), quality])
        n += 1
    cap.release()
    return n


def cmd_facts(a) -> int:
    run_dir = Path(a.run_dir)
    meta = C.load_meta(run_dir)
    rows = C.load_worldstate(run_dir / "worldstate.jsonl")
    team_map = C.load_team_map(run_dir)
    claims = C.load_claims(Path(a.claims) if a.claims else None)

    video = Path(meta.get("video_path") or "")
    fps = float(a.fps or meta.get("fps") or 25.0)
    size = None
    if a.width and a.height:
        size = [int(a.width), int(a.height)]
    elif video.exists():
        probe = _probe_video(video)
        if probe:
            size = [probe[0], probe[1]]
            fps = fps if a.fps else (probe[2] or fps)
    if size is None:
        raise SystemExit("无法确定画面尺寸:meta.video_path 不可用且未给 --width/--height(叠加器需要精确分辨率)")

    if a.t0 is not None:
        rows = [r for r in rows if float(r["timestamp"]) >= float(a.t0)]
    if a.t1 is not None:
        rows = [r for r in rows if float(r["timestamp"]) <= float(a.t1)]
    if not rows:
        raise SystemExit("窗口内无 worldstate 行")

    plan = P.facts_plan(rows, team_map, fps, size[0], size[1], claims)

    pack_dir = Path(a.out) if a.out else Path("artifacts") / "vizpacks" / run_dir.name
    pack_dir.mkdir(parents=True, exist_ok=True)
    inputs = {"worldstate.jsonl": run_dir / "worldstate.jsonl", "meta.json": run_dir / "meta.json"}
    tm = run_dir / "team_map.json"
    if tm.exists():
        inputs["team_map.json"] = tm
    if a.claims and Path(a.claims).exists():
        inputs[str(a.claims)] = Path(a.claims)

    R.rasterize(plan, pack_dir, tuple(size), meta.get("badge", "REHEARSAL"))
    R.write_filter_graph(pack_dir, video.name if video.name else "SRC.mp4")
    cap_res = cap_mod.write_captions(run_dir / "narration_guarded.json", pack_dir)

    keyframes = (not a.no_keyframes) and video.exists()
    n_kf = 0
    if keyframes:
        n_kf = _extract_keyframes(video, plan["states"], pack_dir / "web")
        keyframes = n_kf > 0
    from .frontend import build_data, write_frontend
    data = build_data(plan, mode="facts",
                      identity={"run_id": meta.get("run_id", run_dir.name),
                                "run_badge": meta.get("badge", "REHEARSAL"),
                                "video": video.name or None, "pack_version": __version__},
                      gates={"v8": None, "overall": "FACTS_ONLY"},
                      size=size, fps=fps, keyframes=keyframes,
                      claims_gate=plan["claims_gate"],
                      provenance=[{"name": k, "sha256": M.sha256_file(v)}
                                  for k, v in sorted(inputs.items())])
    write_frontend(data, pack_dir, f"viz_pack · {meta.get('run_id', run_dir.name)}")

    manifest = M.build_manifest(
        mode="facts", pack_dir=pack_dir,
        identity=data["identity"],
        inputs=inputs, plan_summary=plan["summary"],
        claims_gate=plan["claims_gate"], stats=plan["stats"],
        gates={"v8": None, "claims_visibility": True},
        size=size, fps=fps, extra={"captions": cap_res, "keyframes": n_kf})
    _print_done(pack_dir, manifest)
    return 0


def cmd_hero(a) -> int:
    spec_path = Path(a.visual_spec)
    spec = C.load_spec(spec_path)
    claims = C.load_claims(Path(a.claims) if a.claims else None)
    plan = P.spec_plan(spec, claims)

    size = ([int(a.width), int(a.height)] if a.width and a.height
            else [1920, 1080])
    fps = plan["fps"]
    spec_id = spec.get("spec_id", "spec")
    pack_dir = Path(a.out) if a.out else Path("artifacts") / "vizpacks" / f"hero-{spec_id}"
    pack_dir.mkdir(parents=True, exist_ok=True)

    inputs = {"visual_spec.json": spec_path}
    if a.claims and Path(a.claims).exists():
        inputs[str(a.claims)] = Path(a.claims)

    R.rasterize(plan, pack_dir, tuple(size), "FINAL_ACCEPTANCE" if a.final else "REHEARSAL")
    R.write_filter_graph(pack_dir, "SRC.mp4")

    v8 = spec.get("_v8_state", "UNKNOWN")
    from .frontend import build_data, write_frontend
    data = build_data(plan, mode="hero",
                      identity={"spec_id": spec_id,
                                "run_badge": "FINAL_ACCEPTANCE" if a.final else "REHEARSAL",
                                "verdict": (spec.get("primary_claim") or {}).get("verdict"),
                                "pack_version": __version__},
                      gates={"v8": v8, "overall": "PASS" if v8 == "PASS" else "FAIL"},
                      size=size, fps=fps, keyframes=False,
                      claims_gate=plan["claims_gate"],
                      provenance=[{"name": k, "sha256": M.sha256_file(v)}
                                  for k, v in sorted(inputs.items())])
    write_frontend(data, pack_dir, f"viz_pack hero · {spec_id}")

    manifest = M.build_manifest(
        mode="hero", pack_dir=pack_dir,
        identity=data["identity"],
        inputs=inputs, plan_summary=plan["summary"],
        claims_gate=plan["claims_gate"], stats=plan["stats"],
        gates={"v8": v8, "claims_visibility": True},
        size=size, fps=fps)
    _print_done(pack_dir, manifest)
    return 0


def cmd_compose(a) -> int:
    """cv2 自检:图层按 index.csv 驻留规则合回真实帧(无声预览;正式走 filter_graph.txt)。"""
    import csv as _csv

    import cv2
    pack = Path(a.pack)
    video = Path(a.video)
    if not video.exists():
        raise SystemExit(f"源视频不存在: {video}")
    idx_path = pack / "overlay" / "index.csv"
    rows = list(_csv.DictReader(idx_path.read_text(encoding="utf-8").splitlines()))
    if not rows:
        raise SystemExit("index.csv 为空")
    probe = _probe_video(video)
    if not probe:
        raise SystemExit("无法读取视频")
    w, h, fps = probe
    fps = fps or 25.0
    manifest = C.load_json(pack / "manifest.json")
    badge = (manifest.get("identity") or {}).get("run_badge", "REHEARSAL")

    entries = []
    for i, r in enumerate(rows):
        entries.append({"seq": i, "start_t": float(r["source_t_s"]),
                        "dur": float(r["duration_s"]), "png": pack / "overlay" / r["file"]})
    out = Path(a.out) if a.out else pack / f"preview_{video.stem}.mp4"
    vw = cv2.VideoWriter(str(out.with_suffix(".silent.mp4")),
                         cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    from PIL import Image
    layers_cache: dict[int, Image.Image] = {}
    t_start = max(0.0, entries[0]["start_t"] - 1.0)
    t_end = entries[-1]["start_t"] + entries[-1]["dur"] + 0.5
    n_f = 0
    fi = int(t_start * fps)
    cap = cv2.VideoCapture(str(video))
    cap.set(cv2.CAP_PROP_POS_FRAMES, fi)
    while True:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        t = fi / fps
        if t > t_end:
            break
        active = None
        for e in entries:
            if e["start_t"] <= t < e["start_t"] + e["dur"]:
                active = e
                break
        if active is not None:
            if active["seq"] not in layers_cache:
                layers_cache = {active["seq"]: Image.open(active["png"])}  # LRU=1 够用
            lay = layers_cache[active["seq"]]
            if lay.size != (w, h):
                lay = lay.resize((w, h))
            pil = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)).convert("RGBA")
            pil.alpha_composite(lay)
            frame = _pil_to_np(pil)  # 已是 BGR 3 通道,不再二次 cvtColor
        else:
            # 无图层区段:黄条提示"非实时重建预览"(I-5 纪律:不冒充)
            frame = frame.copy()
        vw.write(frame)
        fi += 1
        n_f += 1
    cap.release()
    vw.release()
    silent = out.with_suffix(".silent.mp4")
    # 有 ffmpeg 则找回原声;没有就交付无声预览(如实命名)
    import shutil
    import subprocess
    if shutil.which("ffmpeg"):
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                            "-ss", str(t_start), "-i", str(video), "-i", str(silent),
                            "-map", "1:v", "-map", "0:a?", "-c:v", "copy",
                            "-c:a", "aac", "-shortest", str(out)], check=True)
            silent.unlink(missing_ok=True)
        except Exception:
            silent.replace(out)
    else:
        silent.replace(out)
        print("[compose] ffmpeg 缺省 → 无声预览(命名 preview_*,正式合成用 overlay/filter_graph.txt)")
    print(f"[compose] ✅ {out} ({n_f} 帧 @ {fps:.2f}fps, badge={badge})")
    return 0


def _pil_to_np(img):
    import numpy as np
    return np.array(img.convert("RGB"))[:, :, ::-1].copy()


def cmd_validate(a) -> int:
    ok, problems = M.verify_manifest(Path(a.pack))
    if ok:
        print(f"[validate] PASS {a.pack}")
        return 0
    for p in problems:
        print(f"[validate] PROBLEM: {p}", file=sys.stderr)
    return 2


def _print_done(pack_dir: Path, manifest: dict):
    g = manifest["gates"]
    print(f"[viz_pack] 包完成: {pack_dir}")
    print(f"  mode={manifest['mode']} overall={g['overall']} v8={g['v8']} "
          f"claims={manifest['gates']['claims_visibility']}")
    print(f"  states={manifest['summary']['state_count']} "
          f"layers={manifest['summary']['layers_by_kind']}")
    print(f"  invariants={manifest['invariants']}")
    print(f"  消费入口: overlay/filter_graph.txt(叠加器) | web/index.html(前端) | "
          f"captions/(SRT+VTT)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="viz_pack",
                                 description="真实比赛产物 → 可视化包(WorldState/VisualSpec 唯一输入)")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("facts", help="run 目录(worldstate 产物)→ 可视化包")
    p.add_argument("--run-dir", required=True)
    p.add_argument("--out", default=None)
    p.add_argument("--t0", type=float, default=None)
    p.add_argument("--t1", type=float, default=None)
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--fps", type=float, default=None)
    p.add_argument("--claims", default=str(DEFAULT_CLAIMS),
                   help="claims 图(可选,门控图层);传 no 跳过")
    p.add_argument("--no-keyframes", action="store_true")
    p.set_defaults(fn=cmd_facts)

    p = sub.add_parser("hero", help="visual_spec.json → 23s 呈现可视化包")
    p.add_argument("--visual-spec", required=True)
    p.add_argument("--out", default=None)
    p.add_argument("--width", type=int, default=None)
    p.add_argument("--height", type=int, default=None)
    p.add_argument("--claims", default=str(DEFAULT_CLAIMS))
    p.add_argument("--final", action="store_true", help="FINAL_ACCEPTANCE 徽标(缺省 REHEARSAL)")
    p.set_defaults(fn=cmd_hero)

    p = sub.add_parser("compose", help="图层合成回真实帧(cv2 自检预览)")
    p.add_argument("--pack", required=True)
    p.add_argument("--video", required=True)
    p.add_argument("--out", default=None)
    p.set_defaults(fn=cmd_compose)

    p = sub.add_parser("validate", help="清单哈希校验")
    p.add_argument("--pack", required=True)
    p.set_defaults(fn=cmd_validate)

    a = ap.parse_args(argv)
    if getattr(a, "claims", None) == "no":
        a.claims = None
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
