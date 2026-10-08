#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fullgame_adapter — AWS G1 全场感知产物(tracks_all.jsonl)→ 窗口版 tracks 兼容格式适配层

唯一 writer 纪律(方案 §2.3 / 审计 §4.1):本模块是**输入侧 observation 适配层**,
只做格式归一与重叠带处置,不写 FrameState——FrameState 仍只由
world_model/state_builder.py 经 world_model/pipeline_entry.py 唯一生成;
本模块产出的分片 tracks 由 pipeline_entry.build_worldstate 消费。

输入 schema(AWS G1 merged, s3://.../awsbatch/g1/merged/tracks_all.jsonl):
  {"frame", "t", "seg_id", "tracks":[{"id", "team"(null=未知), "box", "conf", "pose"(17点)}]}
  段间重叠带 ≤5s;跨段唯一键=(seg_id, id);events/team_map 全场版没有。

输出 schema(窗口版 tracks.jsonl 兼容,state_builder.build 直接可读):
  {"frame", "t", "seg_id", "players":[{"id", "bbox", "conf", "kpts17"}]}
  每 t 恰一行;t 归一到 2 位小数网格(G1 源是 3 位小数;state_builder 速度查表
  round(t-0.12,2) 按 2 位网格,3 位键会全 miss——见 normalize_row 注释);
  额外字段(team 等)不进 players(诚实纪律:team=null 全程保留 unknown,
  严禁编队;全场无 events → 空事件文件)。

重叠带处置(stats 声明"按 t 去重/裁剪由消费者处置"),两步:
  1) 段边界裁剪:扫描得每段 [t_min, t_max],相邻段(按 t_min 排序)若重叠,
     以重叠中点为切线——前段保留 t < cut,后段保留 t >= cut(两段各丢自己
     最边缘=跟踪初始化/老化最差的帧);
  2) 全局 t 去重兜底:裁剪后仍重号的 t,按 (t, seg_id, frame) 确定性排序留第一行。

用法:
  python world_model/fullgame_adapter.py adapt   --src <tracks_all.jsonl> --out-dir <dir> [--shards 8]
  python world_model/fullgame_adapter.py build-shard --tracks <shard.jsonl> --events <empty.json> \
      --out <worldstate_shard.jsonl> [--t0 <float>] [--team-map <path>]
  python world_model/fullgame_adapter.py full    --src ... --out-dir ... [--shards 8] [--workers 8]
      (full = adapt + 并行 build-shard + 拼接校验 + summary.json,一键全场)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ADAPTER_VERSION = "fullgame-adapter-v1"

# ---------------------------------------------------------------------------
# 行级归一:G1 全场 schema → 窗口版 schema(字段名映射,不做任何语义改写)
# ---------------------------------------------------------------------------

def normalize_row(d: dict) -> dict | None:
    """一行 tracks_all → 一行窗口版 tracks。字段缺失按"缺=空"诚实传递,不编造。

    t 网格归一:G1 全场 t 为 3 位小数(≈0.12/0.121 交替,毫秒取整所致),窗口版
    契约为 2 位小数网格——state_builder 的速度查表是 frames.get(round(t-0.12,2)),
    3 位小数键会全部 miss(速度静默变 None)。本层把 t 归一到 round(t,2)
    (≤5ms 偏移,不改变 0.12s 网格语义),属"格式归一",不改 state_builder 契约。
    """
    if "t" not in d:
        return None
    players = []
    for tr in d.get("tracks") or d.get("players") or []:
        players.append({
            "id": tr.get("id"),
            "bbox": tr.get("box") if tr.get("box") is not None else tr.get("bbox"),
            "conf": tr.get("conf"),
            "kpts17": tr.get("pose") if tr.get("pose") is not None else tr.get("kpts17"),
        })
    return {"frame": d.get("frame"), "t": round(float(d["t"]), 2),
            "seg_id": d.get("seg_id"), "players": players}


def iter_jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# 第一步:扫描段结构(每段 t 范围/帧数/team 分布/t 网格)
# ---------------------------------------------------------------------------

def scan_segments(src: Path) -> dict:
    segs: dict[int, dict] = {}
    n_lines = 0
    team_null = team_nonnull = 0
    team_values: dict[str, int] = {}
    last_t = None
    t_monotonic = True
    dts = []
    for d in iter_jsonl(src):
        n_lines += 1
        t, sid = d["t"], d.get("seg_id")
        s = segs.setdefault(sid, {"seg_id": sid, "t_min": t, "t_max": t, "frames": 0})
        s["t_min"] = min(s["t_min"], t)
        s["t_max"] = max(s["t_max"], t)
        s["frames"] += 1
        if last_t is not None:
            if t < last_t:
                t_monotonic = False
            else:
                dts.append(round(t - last_t, 4))
        last_t = t
        for tr in d.get("tracks") or []:
            v = tr.get("team")
            if v is None:
                team_null += 1
            else:
                team_nonnull += 1
                team_values[str(v)] = team_values.get(str(v), 0) + 1
    order = sorted(segs.values(), key=lambda s: (s["t_min"], s["seg_id"]))
    dt_hist = {}
    for dt in dts:
        dt_hist[dt] = dt_hist.get(dt, 0) + 1
    top_dts = sorted(dt_hist.items(), key=lambda kv: -kv[1])[:5]
    return {"lines": n_lines, "segments": order, "t_monotonic": t_monotonic,
            "team_null": team_null, "team_nonnull": team_nonnull,
            "team_values": team_values, "top_dts": top_dts}


def compute_cuts(segments: list[dict]) -> list[dict]:
    """相邻段重叠 → 中点切线;返回带 owned 区间 [lo, hi] 的段列表。

    lo/hi 为闭区间边界数值:段保留 lo <= t < next_cut(无下一段则 t <= t_max);
    对段自身,lo = 上一条切线(或 t_min)。多段重叠时按 (t_min, seg_id) 顺序
    两两处理,结果确定。
    """
    segs = [dict(s) for s in segments]  # 不改调用方数据
    for i, s in enumerate(segs):
        s["cut_with_next"] = None
    for i in range(len(segs) - 1):
        a, b = segs[i], segs[i + 1]
        if b["t_min"] <= a["t_max"]:  # 重叠
            cut = round((b["t_min"] + a["t_max"]) / 2.0, 4)
            a["cut_with_next"] = cut
    for i, s in enumerate(segs):
        s["owned_lo"] = segs[i - 1]["cut_with_next"] if i > 0 and segs[i - 1]["cut_with_next"] is not None else s["t_min"]
        s["owned_hi"] = s["cut_with_next"] if s["cut_with_next"] is not None else s["t_max"]
    return segs


def owned(seg: dict, t: float) -> bool:
    """t 是否落在该段 owned 区间(切线归后段:前段 t < cut,后段 t >= cut)。"""
    if seg["cut_with_next"] is not None:
        return seg["owned_lo"] <= t < seg["owned_hi"]
    return seg["owned_lo"] <= t <= seg["owned_hi"]


# ---------------------------------------------------------------------------
# 第二步:归一+裁剪+去重+分片(每片带 1 帧速度上文帧)
# ---------------------------------------------------------------------------

def adapt(src: Path, out_dir: Path, n_shards: int = 8, keep_full: bool = True) -> dict:
    """tracks_all.jsonl → 归一化全量 + 分片 tracks + 空事件文件。返回统计。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    scan = scan_segments(src)
    t_scan = time.perf_counter() - t_start
    segs = compute_cuts(scan["segments"])

    t2 = time.perf_counter()
    # 内存纪律:行以"序列化字符串"暂存(97k 帧 × 解析 dict 会有数 GB 峰值,
    # 本机可用内存受限;字符串 ~250MB),统计在遍历中增量完成。
    rows = []  # (t, seg_id, frame, normalized_line_str, n_players)
    trimmed = 0
    key_set: set[tuple] = set()   # (seg_id, track_id) 跨段唯一键;重复行加同键无害
    pid_set: set[str] = set()
    for d in iter_jsonl(src):
        sid = d.get("seg_id")
        seg = next((s for s in segs if s["seg_id"] == sid), None)
        nd = normalize_row(d)
        if nd is None or seg is None or not owned(seg, nd["t"]):
            trimmed += 1
            continue
        t = nd["t"]
        n = 0
        for p in nd["players"]:
            n += 1
            key_set.add((nd["seg_id"], p["id"]))
            pid_set.add(f"track_{p['id']}")
        rows.append((t, sid if sid is not None else 0,
                     d.get("frame") if d.get("frame") is not None else 0,
                     json.dumps(nd, ensure_ascii=False), n))
    rows.sort(key=lambda r: (r[0], r[1], r[2]))
    kept, dropped_dup = [], 0
    for r in rows:
        if kept and r[0] == kept[-1][0]:
            dropped_dup += 1
            continue
        kept.append(r)
    del rows
    t_norm = time.perf_counter() - t2
    player_frames = sum(r[4] for r in kept)
    per_frame_counts = [r[4] for r in kept]

    # 归一化全量(溯源/测试用;build 用分片)
    full_path = out_dir / "tracks_normalized.jsonl"
    if keep_full:
        with open(full_path, "w", encoding="utf-8") as f:
            for row in kept:
                f.write(row[3] + "\n")

    # 分片:每片 1 帧速度上文(前片最后一行写入片首,build 时 t0 跳过输出)
    n_shards = max(1, min(n_shards, len(kept)))
    bounds = [round(i * len(kept) / n_shards) for i in range(n_shards + 1)]
    shard_paths = []
    for k in range(n_shards):
        lo, hi = bounds[k], bounds[k + 1]
        p = out_dir / f"tracks_shard_{k:02d}.jsonl"
        with open(p, "w", encoding="utf-8") as f:
            if k > 0 and lo > 0:  # 速度上文帧
                f.write(kept[lo - 1][3] + "\n")
            for row in kept[lo:hi]:
                f.write(row[3] + "\n")
        shard_paths.append({"path": p, "t0": kept[lo][0], "t1": kept[hi - 1][0],
                            "frames": hi - lo, "context_frame": k > 0})
    events_path = out_dir / "events_fullgame_empty.json"
    events_path.write_text(json.dumps({"events": []}, ensure_ascii=False), encoding="utf-8")

    return {
        "adapter_version": ADAPTER_VERSION,
        "source": {"path": str(src), "bytes": src.stat().st_size,
                   "sha256": sha256_of(src)},
        "scan": {"lines": scan["lines"], "t_monotonic_in_source": scan["t_monotonic"],
                 "top_dts": scan["top_dts"],
                 "team_null": scan["team_null"], "team_nonnull": scan["team_nonnull"],
                 "team_values": scan["team_values"]},
        "segments": [{"seg_id": s["seg_id"], "t_min": s["t_min"], "t_max": s["t_max"],
                      "frames": s["frames"], "owned_lo": s["owned_lo"],
                      "owned_hi": s["owned_hi"]} for s in segs],
        "dedup": {"frames_in": scan["lines"], "frames_after_trim_dedup": len(kept),
                  "trimmed_at_boundaries": trimmed, "duplicate_t_dropped": dropped_dup},
        "players": {"player_frames": player_frames,
                    "mean_per_frame": round(statistics.fmean(per_frame_counts), 2) if per_frame_counts else 0,
                    "median_per_frame": statistics.median(per_frame_counts) if per_frame_counts else 0,
                    "max_per_frame": max(per_frame_counts) if per_frame_counts else 0,
                    "unique_keys_seg_id_track": len(key_set),
                    "unique_player_ids": len(pid_set)},
        "outputs": {"tracks_normalized": str(full_path) if keep_full else None,
                    "events_empty": str(events_path),
                    "shards": [{"path": str(s["path"]), "t0": s["t0"], "t1": s["t1"],
                                "frames": s["frames"]} for s in shard_paths]},
        "_shards_internal": shard_paths,
        "_events_path": str(events_path),
        "timing_s": {"scan": round(t_scan, 1), "normalize_dedup_shard": round(t_norm, 1)},
    }


# ---------------------------------------------------------------------------
# 第三步:分片经唯一入口 build_worldstate(subprocess,Windows 安全)
# ---------------------------------------------------------------------------

def build_shard(tracks: Path, events: Path, out: Path, t0: float | None = None,
                t1: float | None = None, team_map: Path | None = None) -> Path:
    """进程内直接调用唯一入口 pipeline_entry.build_worldstate(本模块内函数,
    CLI 的 build-shard 子命令在独立进程里调它 → 并行)。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pipeline_entry import build_worldstate  # 唯一入口(方案 §2.3 no-bypass)
    tm = team_map if (team_map is not None and Path(team_map).exists()) else \
        Path(out).parent / "team_map_fullgame_absent.json"  # 不存在=unknown
    return build_worldstate(tracks, events, tm, out, t0=t0, t1=t1)


def _run_build_subprocess(py: str, adapter_path: Path, tracks: Path, events: Path,
                          out: Path, t0: float | None) -> dict:
    cmd = [py, str(adapter_path), "build-shard", "--tracks", str(tracks),
           "--events", str(events), "--out", str(out)]
    if t0 is not None:
        cmd += ["--t0", repr(t0)]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       cwd=str(adapter_path.parents[1]))
    if r.returncode != 0:
        raise RuntimeError(f"shard build 失败 {tracks.name}: {r.stderr[-2000:]}")
    n = sum(1 for _ in open(out, encoding="utf-8"))
    return {"shard": tracks.name, "out": str(out), "frames": n}


def build_all(adapt_result: dict, out_dir: Path, workers: int = 8,
              py: str = sys.executable) -> tuple[list[dict], float]:
    adapter_path = Path(__file__).resolve()
    events = Path(adapt_result["_events_path"])
    jobs = []
    for i, s in enumerate(adapt_result["_shards_internal"]):
        jobs.append((s["path"], events, out_dir / f"worldstate_shard_{i:02d}.jsonl",
                     s["t0"] if s["context_frame"] else None))
    t0 = time.perf_counter()
    results: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {i: ex.submit(_run_build_subprocess, py, adapter_path, *j)
                for i, j in enumerate(jobs)}
        for i, f in futs.items():
            try:
                results[i] = f.result()
            except Exception as e:  # 内存波动等 → 串行重试一次
                print(f"[fullgame] shard {i} 失败,待串行重跑: {e}", flush=True)
    for i, j in enumerate(jobs):  # 失败片串行补跑(覆盖半截输出)
        if i not in results:
            results[i] = _run_build_subprocess(py, adapter_path, *j)
    return [results[i] for i in sorted(results)], time.perf_counter() - t0


# ---------------------------------------------------------------------------
# 第四步:拼接 + 全行校验 + 汇总
# ---------------------------------------------------------------------------

def concat_and_summarize(adapt_result: dict, shard_results: list[dict],
                         out_dir: Path, build_s: float, adapt_s: float,
                         out_name: str = "worldstate_v1.jsonl") -> dict:
    out_path = out_dir / out_name
    frames = 0
    player_frames = 0
    team_counts: dict[str, int] = {}
    vel_ok = vel_null = 0
    phase_counts: dict[str, int] = {}
    t_prev = None
    t_sorted_ok = True
    with open(out_path, "w", encoding="utf-8") as w:
        for sr in sorted(shard_results, key=lambda r: r["shard"]):
            for line in open(sr["out"], encoding="utf-8"):
                line = line.strip()
                if not line:
                    continue
                fs = json.loads(line)  # 每行必须可解析(FrameState JSON)
                frames += 1
                t = fs["timestamp"]
                if t_prev is not None and t < t_prev:
                    t_sorted_ok = False
                t_prev = t
                for p in fs.get("players", []):
                    player_frames += 1
                    tc = p.get("team", "unknown")
                    team_counts[tc] = team_counts.get(tc, 0) + 1
                    if p.get("velocity") is None:
                        vel_null += 1
                    else:
                        vel_ok += 1
                ph = fs.get("phase_hint") or "none"
                phase_counts[ph] = phase_counts.get(ph, 0) + 1
                w.write(line + "\n")
    total_team = sum(team_counts.values())
    summary = {k: v for k, v in adapt_result.items() if not k.startswith("_")}
    summary["build"] = {
        "entry": "world_model/pipeline_entry.build_worldstate(唯一 writer=state_builder)",
        "writer": "world_model/state_builder.py",
        "asof_window_s": 2.0,
        "shards": shard_results,
        "t_sorted": t_sorted_ok,
    }
    summary["worldstate"] = {
        "path": str(out_path), "frames": frames, "player_frames": player_frames,
        "team_counts": team_counts,
        "team_unknown_ratio": round(team_counts.get("unknown", 0) / total_team, 4) if total_team else None,
        "velocity_available_ratio": round(vel_ok / (vel_ok + vel_null), 4) if (vel_ok + vel_null) else None,
        "phase_counts": phase_counts,
        "bytes": out_path.stat().st_size,
    }
    summary["timing_s"]["build_parallel"] = round(build_s, 1)
    summary["timing_s"]["adapt_total"] = round(adapt_s, 1)
    summary["timing_s"]["total"] = round(adapt_s + build_s, 1)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


# ---------------------------------------------------------------------------

def cmd_full(args):
    src, out_dir = Path(args.src), Path(args.out_dir)
    t_all = time.perf_counter()
    print(f"[fullgame] adapt: {src} → {out_dir} (shards={args.shards})", flush=True)
    ar = adapt(src, out_dir, n_shards=args.shards, keep_full=not args.no_full)
    print(f"[fullgame] scan: {ar['scan']['lines']} 行, {len(ar['segments'])} 段, "
          f"team null/nonnull={ar['scan']['team_null']}/{ar['scan']['team_nonnull']}, "
          f"源t单调={ar['scan']['t_monotonic_in_source']}", flush=True)
    print(f"[fullgame] trim={ar['dedup']['trimmed_at_boundaries']} "
          f"dup={ar['dedup']['duplicate_t_dropped']} → 保留 {ar['dedup']['frames_after_trim_dedup']} 行", flush=True)
    print(f"[fullgame] build: {len(ar['_shards_internal'])} 分片 × pipeline_entry(唯一入口) "
          f"workers={args.workers}", flush=True)
    shard_results, build_s = build_all(ar, out_dir, workers=args.workers)
    n_built = sum(r["frames"] for r in shard_results)
    print(f"[fullgame] build 完成: {n_built} 帧 worldstate, {build_s:.0f}s", flush=True)
    adapt_s = time.perf_counter() - t_all - build_s
    summary = concat_and_summarize(ar, shard_results, out_dir, build_s, adapt_s)
    ws = summary["worldstate"]
    print(f"[fullgame] worldstate: {ws['frames']} 帧 → {ws['path']} "
          f"({ws['bytes']/1e6:.0f}MB)", flush=True)
    print(f"[fullgame] team_unknown_ratio={ws['team_unknown_ratio']} "
          f"velocity_available_ratio={ws['velocity_available_ratio']} "
          f"t_sorted={summary['build']['t_sorted']}", flush=True)
    print(f"[fullgame] 总耗时 {summary['timing_s']['total']}s; summary → "
          f"{out_dir/'summary.json'}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_full = sub.add_parser("full", help="一键:adapt+并行build+拼接+summary")
    p_full.add_argument("--src", required=True)
    p_full.add_argument("--out-dir", required=True)
    p_full.add_argument("--shards", type=int, default=8)
    p_full.add_argument("--workers", type=int, default=8)
    p_full.add_argument("--no-full", action="store_true", help="不写归一化全量文件")

    p_adapt = sub.add_parser("adapt", help="仅归一化+裁剪+分片")
    p_adapt.add_argument("--src", required=True)
    p_adapt.add_argument("--out-dir", required=True)
    p_adapt.add_argument("--shards", type=int, default=8)
    p_adapt.add_argument("--no-full", action="store_true")

    p_bs = sub.add_parser("build-shard", help="单片经唯一入口 build(内部并行单元)")
    p_bs.add_argument("--tracks", required=True)
    p_bs.add_argument("--events", required=True)
    p_bs.add_argument("--out", required=True)
    p_bs.add_argument("--t0", type=float, default=None)
    p_bs.add_argument("--team-map", default=None)

    a = ap.parse_args()
    if a.cmd == "full":
        cmd_full(a)
    elif a.cmd == "adapt":
        adapt(Path(a.src), Path(a.out_dir), n_shards=a.shards,
              keep_full=not a.no_full)
    else:
        build_shard(Path(a.tracks), Path(a.events), Path(a.out), t0=a.t0,
                    t1=None, team_map=Path(a.team_map) if a.team_map else None)


if __name__ == "__main__":
    main()
