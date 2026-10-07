#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""state_builder v0 — 现有 run 产物 → WorldState JSON 流(CHAMPION_ROADMAP 10/5 Gate1)

输入: artifacts/runs/<id>/{tracks.jsonl, events.json, team_map.json}
输出: artifacts/runs/<id>/worldstate.jsonl (每分析帧一条 FrameState)
用法: python world_model/state_builder.py --run-dir artifacts/runs/<id> [--window 3250 3290]

v0 范围(诚实边界):players/court_xy/velocity/kpts→pose子集/team_map 分队/events 窗口挂载;
orientation/attention_cone/pressure/space 待 v1(kinematics/cone/pressure 接入后回填)。

T2 切片1(2026-10-06):①事件挂载改严格 as-of——只挂 t_event <= t_frame 的过去事件
(默认 2s 回看窗,asof_window_s 可配),修复审计§4.2 future 泄漏硬伤;②build() 支持
显式 tracks/events/team_map/out 路径(供 world_model/pipeline_entry.py 唯一入口
进程内调用),run_dir 位置签名保持兼容。本文件仍是唯一 FrameState writer(方案§2.3)。
"""
import argparse
import json
import math
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from schema import (FrameState, PlayerState, PosePoint, PoseLite, EventRecord,
                    CameraState, BallState, StateRef)

BUILDER_VERSION = "state-builder-v0.2"
# v2 shadow 序列化排除集:v1 模式输出不含任何 v2-only 字段 → v1 行为零变化
_V1_EXCLUDE = {"schema_version": True, "state_ref": True,
               "players": {"__all__": {"velocity_unit": True, "speed_unit": True,
                                       "possession_state": True}}}


def hip_mid(p):
    k = p.get("kpts17") or []
    if len(k) >= 12 and k[11][:2] != [0, 0] and k[12][:2] != [0, 0]:
        return ((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2)
    return None


def pt(k, i):
    try:
        return PosePoint(xy=(k[i][0], k[i][1]), visible=k[i][0] != 0)
    except (IndexError, TypeError):
        return PosePoint(visible=False)


def _resolve_run_id(run_dir: Path | None, run_id: str | None) -> str:
    """run_id 解析(只读,不编造): 显式参数 > run_dir/meta.json.run_id >
    run_dir 目录名 > "unknown"。state_ref.run_id 由此而来。"""
    if run_id:
        return run_id
    if run_dir is not None:
        meta = Path(run_dir) / "meta.json"
        if meta.exists():
            try:
                v = json.loads(meta.read_text(encoding="utf-8")).get("run_id")
                if v:
                    return str(v)
            except (json.JSONDecodeError, OSError):
                pass
        return Path(run_dir).name
    return "unknown"


def build(run_dir: Path = None, t0=None, t1=None, *,
          tracks_jsonl=None, events_json=None, team_map_json=None,
          out_path=None, asof_window_s: float = 2.0,
          schema: str = "v1", run_id: str | None = None):
    """唯一 FrameState writer。

    输入两种等价给法:
      - run_dir: 读 <run_dir>/{tracks.jsonl, events.json, team_map.json},写 <run_dir>/worldstate.jsonl
      - 显式路径 tracks_jsonl/events_json/out_path(优先于 run_dir;team_map_json 可缺省
        或指向不存在的文件 → 无分队信息,按 unknown 处理,不编造)
    as-of 纪律(审计§4.2 修复): 只挂 0 <= t_frame - t_event <= asof_window_s 的
    过去事件(默认 2s 回看窗,可配);未来事件绝不进入当前帧(future isolation,方案§2.2)。
    schema="v2"(shadow,2026-10-06 卡5 BP5): 每帧增写 state_ref(run_id/seg_id/
    source_frame_index/source_t_s/builder_version;pts 未接入=null)与
    schema_version="framestate/v2";players 增写 possession_state 四态(无四态
    证据来源一律 "unknown",不猜、不压 false)与 velocity_unit/speed_unit="px/s"
    (仅当速度非 null);frame_id 保留(v1 兼容)但 state_ref 为权威。v1 模式
    (默认)输出与既往逐字节一致(v2-only 字段被排除,行为不变)。
    返回输出文件 Path。
    """
    if schema not in ("v1", "v2"):
        raise ValueError(f"schema 只接受 v1|v2,收到 {schema!r}")
    v2 = schema == "v2"
    if run_dir is not None:
        run_dir = Path(run_dir)
    elif tracks_jsonl is None or events_json is None or out_path is None:
        raise ValueError("build(): 需要 run_dir,或显式给出 tracks_jsonl/events_json/out_path")
    tracks_jsonl = Path(tracks_jsonl) if tracks_jsonl is not None else run_dir / "tracks.jsonl"
    events_json = Path(events_json) if events_json is not None else run_dir / "events.json"
    # team_map 可缺省:显式路径模式不传且无 run_dir → None=无分队信息(unknown,不编造)
    # (远端同义重构:run_dir 为 None 时不再解引用,pipeline_entry 显式路径模式可安全省略)
    team_map_json = (
        Path(team_map_json)
        if team_map_json is not None
        else (run_dir / "team_map.json" if run_dir is not None else None)
    )
    out_path = Path(out_path) if out_path is not None else run_dir / "worldstate.jsonl"

    events = json.loads(events_json.read_text(encoding="utf-8"))["events"]
    team = {}
    if team_map_json is not None and team_map_json.exists():
        team = {int(k): v["team"] for k, v in
                json.loads(team_map_json.read_text(encoding="utf-8"))["tracks"].items()}
    frames = {}
    frames_meta = {}  # t → {"frame","seg_id"}(同 t 多行取首行;缺=null,不猜)
    with open(tracks_jsonl, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            t = d["t"]
            frames.setdefault(t, []).extend(d.get("players", []))
            if t not in frames_meta:
                frames_meta[t] = {"frame": d.get("frame"), "seg_id": d.get("seg_id")}
    rid = _resolve_run_id(run_dir, run_id) if v2 else None
    out = out_path
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for t in sorted(frames):
            if t0 is not None and t < t0:
                continue
            if t1 is not None and t > t1:
                continue
            players = []
            prev = frames.get(round(t - 0.12, 2), [])
            for p in frames[t]:
                if p["id"] < 0:
                    continue  # track_-1=球误标/占位,不入 WorldState
                k = p.get("kpts17") or []
                pl = PoseLite(
                    ankle_l=pt(k, 15), ankle_r=pt(k, 16),
                    hip_mid=PosePoint(xy=hip_mid(p)) if hip_mid(p) else PosePoint(visible=False),
                    shoulder_mid=(PosePoint(xy=((k[5][0] + k[6][0]) / 2, (k[5][1] + k[6][1]) / 2))
                                  if len(k) > 6 and k[5][:2] != [0, 0] and k[6][:2] != [0, 0]
                                  else PosePoint(visible=False)),
                    nose=pt(k, 0))
                # 速度: 像素/0.12s(粗);球场系速度待 L2 单应接入后回填 v1
                pv = next((q for q in prev if q["id"] == p["id"]), None)
                h1, h2 = hip_mid(p), hip_mid(pv) if pv else None
                vel_px = None
                if h1 and h2:
                    vel_px = ((h1[0] - h2[0]) / 0.12, (h1[1] - h2[1]) / 0.12)
                players.append(PlayerState(
                    player_id=f"track_{p['id']}",
                    team=team.get(p["id"], "unknown"),
                    track_id=p["id"],
                    pose=pl,
                    velocity=vel_px,
                    speed=math.hypot(*vel_px) if vel_px else None,
                    # v2:速度带单位(§7.5;px/s,0.12s 差分窗);四态球权无证据来源
                    # 一律 unknown(不压 false,不猜)
                    velocity_unit="px/s" if (v2 and vel_px) else None,
                    speed_unit="px/s" if (v2 and vel_px) else None,
                    possession_state="unknown" if v2 else None))
            # as-of 事件挂载:只挂已发生(0 <= t - e_t <= asof_window_s,默认 2s)的事件。
            # 未来事件进窗口 = future isolation 泄漏(架构令:决策特征只读 [T0-2s,T0],
            # 真实结果严禁倒灌排序;审计§4.2 硬伤)
            win = [EventRecord(id=e["id"], type=e["type"], t=e["t"][0],
                               actors=[f"track_{a[-1]}" for a in e.get("actors", [])],
                               zone=e.get("zone") or None, conf=e.get("conf"))
                   for e in events if 0 <= t - e["t"][0] <= asof_window_s]
            # phase_hint(场景标签体系 v0): 按事件类型推断(手册 EVENT_TAXONOMY 对齐起步)
            types = {e.type for e in win}
            if {"make", "shot"} & types:
                phase = "game_action"
            elif win:
                phase = "game_transition"
            else:
                phase = "no_event_window"
            meta = frames_meta.get(t) or {}
            fs = FrameState(
                frame_id=int(t * 100), timestamp=t,
                schema_version="framestate/v2" if v2 else None,
                state_ref=StateRef(
                    run_id=rid,
                    seg_id=meta.get("seg_id"),
                    source_frame_index=meta.get("frame"),
                    source_t_s=round(float(t), 3),   # 原 t 保留 3 位小数(不截成 2)
                    pts=None,                        # PTS 未接入 demux,不猜
                    builder_version=BUILDER_VERSION,
                ) if v2 else None,
                camera=CameraState(shot_type="broadcast_halfcourt", homography_confidence=None),
                ball=BallState(possessor=None, source="cv_track"),
                players=players, events=win,
                phase_hint=phase)
            line = fs.model_dump_json() if v2 else fs.model_dump_json(exclude=_V1_EXCLUDE)
            f.write(line + "\n")
            n += 1
    print(f"WorldState v0 ({schema}, builder={BUILDER_VERSION}{', run_id=' + rid if rid else ''}): {n} 帧 → {out}")
    print(f"players均值: {sum(len(f2) for f2 in frames.values()) / max(len(frames), 1):.1f}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--window", nargs=2, type=float, default=None)
    ap.add_argument("--asof-window", type=float, default=2.0,
                    help="as-of 回看窗秒数:只挂 [t-窗, t] 的过去事件,默认 2")
    ap.add_argument("--schema", choices=["v1", "v2"], default="v1",
                    help="v1=兼容模式(默认,输出零变化);v2=shadow:每帧写 state_ref"
                         "+possession_state 四态+速度单位(工程版 §7.2/§7.5)")
    ap.add_argument("--run-id", default=None,
                    help="v2 state_ref.run_id;缺省时读 <run-dir>/meta.json 的 run_id,"
                         "再退目录名")
    a = ap.parse_args()
    rd = Path(a.run_dir)
    build(rd, *(a.window if a.window else (None, None)), asof_window_s=a.asof_window,
          schema=a.schema, run_id=a.run_id)
