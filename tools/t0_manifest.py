#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""t0_manifest.py — T0 Input Manifest 生成器+校验器(冠军产品架构令 §14.1 T0 任务卡)

职责: 对一段源视频(+可选 packet)产出可复跑定位的 run_manifest.json:
  - source_media: path/sha256/size/ffprobe 提要(codec/分辨率/帧数/时长/音轨)
  - official_packet: 未到场= present:false(官方层关闭,G5=NOT_RUN);到场=只读落盘哈希
  - linked_run: run-dir 内既有产物(tracks/events/meta/team_map)逐件 sha256+行数
  - exam_side: 预演=unknown;正式日抽签后回填 HOU|DAL
验收(方案 T0 卡): 重跑可定位同一输入;原件只读(本工具只读源文件,只写 manifest)。

用法:
  生成: python tools/t0_manifest.py --video videos/xxx.mp4 --run-dir artifacts/runs/xxx [--packet p.json --exam-side HOU]
  校验: python tools/t0_manifest.py --verify artifacts/runs/xxx/run_manifest.json
校验重算全部哈希并与 manifest 比对(忽略 generated_at 时间戳),输出逐项 PASS/FAIL。"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

PRODUCER = "tools/t0_manifest.py v0.1"
RUN_ARTIFACTS = ("tracks.jsonl", "events.json", "meta.json", "team_map.json")


def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(chunk), b""):
            h.update(blk)
    return h.hexdigest()


def count_lines(path):
    with open(path, "rb") as f:
        return sum(1 for _ in f)


def probe_video(path):
    """ffprobe 提要;工具缺失/非媒体时降级 null(诚实不编造)"""
    ff = shutil.which("ffprobe")
    if not ff:
        return {"probe_source": None, "note": "ffprobe not found; metadata degraded"}
    try:
        out = subprocess.run(
            [ff, "-v", "error", "-show_entries",
             "stream=codec_name,width,height,avg_frame_rate,nb_frames,sample_rate,channels",
             "-show_entries", "format=duration,size,bit_rate",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=120, check=True).stdout
        d = json.loads(out)
    except Exception as e:  # noqa: BLE001 — 降级而非失败
        return {"probe_source": None, "note": f"ffprobe failed: {type(e).__name__}"}
    streams = d.get("streams") or []
    v = next((s for s in streams if s.get("width")), None)
    a = next((s for s in streams if s.get("sample_rate")), None)
    fmt = d.get("format") or {}
    video = None
    if v:
        num, _, den = (v.get("avg_frame_rate") or "0/1").partition("/")
        fps = round(int(num) / int(den), 3) if den and int(den) else None
        video = {"codec": v.get("codec_name"), "width": v.get("width"),
                 "height": v.get("height"), "avg_fps": fps,
                 "nb_frames": int(v["nb_frames"]) if v.get("nb_frames", "").isdigit() else None}
    audio = ({"codec": a.get("codec_name"), "sample_rate": int(a["sample_rate"]),
              "channels": int(a["channels"])} if a and a.get("sample_rate") else None)
    return {"probe_source": "ffprobe", "video": video, "audio": audio,
            "duration_s": round(float(fmt["duration"]), 3) if fmt.get("duration") else None,
            "bit_rate": int(fmt["bit_rate"]) if fmt.get("bit_rate", "").isdigit() else None}


def build_manifest(video, run_dir, packet=None, exam_side="unknown"):
    src = {
        "path": str(Path(video).resolve().relative_to(Path.cwd()))
        if Path(video).resolve().is_relative_to(Path.cwd()) else str(Path(video).resolve()),
        "sha256": sha256_file(video),
        "size_bytes": Path(video).stat().st_size,
        **probe_video(video),
    }
    pk = {"present": False, "sha256": None,
          "note": "正式 packet 未到场: official_stats.source=none, 官方层关闭(G5=NOT_RUN)"}
    if packet:
        pk = {"present": True, "path": str(packet), "sha256": sha256_file(packet),
              "size_bytes": Path(packet).stat().st_size}
    arts = {}
    for name in RUN_ARTIFACTS:
        p = Path(run_dir) / name
        if p.exists():
            entry = {"sha256": sha256_file(p), "size_bytes": p.stat().st_size}
            if p.suffix == ".jsonl":
                entry["lines"] = count_lines(p)
            arts[name] = entry
    return {
        "schema": "run_manifest/v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "producer": PRODUCER,
        "source_media": src,
        "exam_side": exam_side,
        "exam_side_note": "预演=unknown;正式日 10/10 08:00 抽签后回填 HOU|DAL(只读 manifest)",
        "official_packet": pk,
        "linked_run": {"run_dir": str(run_dir), "artifacts": arts},
        "acceptance": {"rerun_locatable": True, "original_readonly": True},
    }


def verify_manifest(mp):
    m = json.loads(Path(mp).read_text(encoding="utf-8"))
    fails = []

    def chk(label, ok):
        print(("PASS " if ok else "FAIL ") + label)
        if not ok:
            fails.append(label)

    src = m.get("source_media") or {}
    vp = src.get("resolved_path") or _resolve(src.get("path"), mp)
    chk(f"source 存在: {src.get('path')}", vp and Path(vp).exists())
    if vp and Path(vp).exists():
        chk("source sha256", sha256_file(vp) == src.get("sha256"))
        chk("source size", Path(vp).stat().st_size == src.get("size_bytes"))
    pk = m.get("official_packet") or {}
    if pk.get("present"):
        pp = _resolve(pk.get("path"), mp)
        chk("packet 存在", pp and Path(pp).exists())
        if pp and Path(pp).exists():
            chk("packet sha256", sha256_file(pp) == pk.get("sha256"))
    lr = m.get("linked_run") or {}
    rd = _resolve(lr.get("run_dir"), mp)
    for name, meta in (lr.get("artifacts") or {}).items():
        p = Path(rd) / name
        chk(f"产物存在: {name}", p.exists())
        if p.exists():
            chk(f"产物 sha256: {name}", sha256_file(p) == meta.get("sha256"))
    print(f"\n判定: {'MATCH ✅' if not fails else f'MISMATCH ❌ ({len(fails)} 项)'}")
    return 0 if not fails else 1


def _resolve(p, base):
    """相对路径双解析:先按生成时语义(CWD=仓库根),再按 manifest 同级;命中即返回"""
    if not p:
        return None
    q = Path(p)
    if q.is_absolute():
        return q
    cands = [q.resolve(), (Path(base).resolve().parent / q).resolve()]
    for c in cands:
        if c.exists():
            return c
    return cands[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video")
    ap.add_argument("--run-dir")
    ap.add_argument("--packet", default=None)
    ap.add_argument("--exam-side", default="unknown")
    ap.add_argument("--verify", default=None, help="校验既有 manifest")
    a = ap.parse_args()
    if a.verify:
        sys.exit(verify_manifest(a.verify))
    if not (a.video and a.run_dir):
        ap.error("生成需要 --video 与 --run-dir(或用 --verify)")
    m = build_manifest(a.video, a.run_dir, a.packet, a.exam_side)
    m["source_media"]["resolved_path"] = str(Path(a.video).resolve())
    out = Path(a.run_dir) / "run_manifest.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"manifest → {out}")
    print(f"  source sha256={m['source_media']['sha256'][:16]}… size={m['source_media']['size_bytes']:,}B")
    print(f"  linked artifacts: {list(m['linked_run']['artifacts'])}")
    print(f"  packet present={m['official_packet']['present']} | exam_side={m['exam_side']}")


if __name__ == "__main__":
    main()
