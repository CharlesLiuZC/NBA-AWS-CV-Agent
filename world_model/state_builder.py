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
    if len(k) >= 13 and k[11][:2] != [0, 0] and k[12][:2] != [0, 0]:
        return ((k[11][0] + k[12][0]) / 2, (k[11][1] + k[12][1]) / 2)
    return None


def pt(k, i):
    try:
        return PosePoint(
            xy=(k[i][0], k[i][1]),
            visible=(k[i][0] != 0 or k[i][1] != 0),
        )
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


def _event_is_asof(frame_t: float, event_t: float, window_s: float) -> bool:
    """Return whether an event belongs to the frame's past-only window.

    Keeping this policy as a pure predicate gives the future-isolation rule one
    auditable boundary and lets contract/mutation tests exercise both ends
    without traversing the full writer.
    """
    return 0 <= frame_t - event_t <= window_s


def _validate_build_options(schema, asof_window_s, t0, t1):
    """Validate public build options and return the v2 flag."""
    if schema not in ("v1", "v2"):
        raise ValueError(f"schema 只接受 v1|v2,收到 {schema!r}")
    if not math.isfinite(asof_window_s) or asof_window_s < 0:
        raise ValueError("asof_window_s 必须是非负有限数")
    if t0 is not None and not math.isfinite(float(t0)):
        raise ValueError("t0/t1 必须是有限数")
    if t1 is not None and not math.isfinite(float(t1)):
        raise ValueError("t0/t1 必须是有限数")
    if t0 is not None and t1 is not None and float(t0) > float(t1):
        raise ValueError("t0 必须小于或等于 t1")
    return schema == "v2"


def _resolve_input_paths(run_dir, tracks_jsonl, events_json, team_map_json, out_path):
    """Resolve the compatible run-dir and explicit-path input forms."""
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
    return run_dir, tracks_jsonl, events_json, team_map_json, out_path


def _load_events_and_team(events_json, team_map_json):
    events = json.loads(events_json.read_text(encoding="utf-8"))["events"]
    team = {}
    if team_map_json is not None and team_map_json.exists():
        team = {
            int(k): v["team"]
            for k, v in json.loads(team_map_json.read_text(encoding="utf-8"))["tracks"].items()
        }
    return events, team


def _validate_frame_metadata(frames_meta, key, t, seg_id, frame, v2):
    """Apply the v1 collision and v2 metadata consistency rules."""
    current = {"frame": frame, "seg_id": seg_id}
    if key in frames_meta:
        prior = frames_meta[key]
        if not v2 and prior.get("seg_id") != seg_id:
            raise ValueError("同一时间存在多个 seg_id，需使用 schema='v2'")
        if prior != current:
            raise ValueError("帧元数据冲突")
        return
    if not v2 and any(
        meta.get("seg_id") != seg_id
        for existing, meta in frames_meta.items()
        if existing == t
    ):
        raise ValueError("同一时间存在多个 seg_id，需使用 schema='v2'")


def _read_track_frames(tracks_jsonl, v2):
    """Read and aggregate track rows by the schema-specific frame key."""
    frames = {}
    frames_meta = {}
    with open(tracks_jsonl, encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            row = json.loads(line)
            t = row["t"]
            seg_id = row.get("seg_id")
            if isinstance(seg_id, (list, dict, set)):
                raise ValueError("seg_id 元数据必须是标量")
            key = (t, seg_id) if v2 else t
            _validate_frame_metadata(frames_meta, key, t, seg_id, row.get("frame"), v2)
            frames.setdefault(key, []).extend(row.get("players", []))
            frames_meta.setdefault(key, {"frame": row.get("frame"), "seg_id": seg_id})
    return frames, frames_meta


def _shoulder_point(k):
    if len(k) > 6 and k[5][:2] != [0, 0] and k[6][:2] != [0, 0]:
        return PosePoint(xy=((k[5][0] + k[6][0]) / 2, (k[5][1] + k[6][1]) / 2))
    return PosePoint(visible=False)


def _player_pose(player):
    k = player.get("kpts17") or []
    hip = hip_mid(player)
    return PoseLite(
        ankle_l=pt(k, 15),
        ankle_r=pt(k, 16),
        hip_mid=PosePoint(xy=hip) if hip else PosePoint(visible=False),
        shoulder_mid=_shoulder_point(k),
        nose=pt(k, 0),
    )


def _player_velocity(player, previous):
    if previous is None:
        return None
    current_hip = hip_mid(player)
    previous_hip = hip_mid(previous)
    if current_hip and previous_hip:
        return (
            (current_hip[0] - previous_hip[0]) / 0.12,
            (current_hip[1] - previous_hip[1]) / 0.12,
        )
    return None


def _build_player_state(player, previous, team, v2):
    velocity = _player_velocity(player, previous)
    return PlayerState(
        player_id=f"track_{player['id']}",
        team=team.get(player["id"], "unknown"),
        track_id=player["id"],
        pose=_player_pose(player),
        velocity=velocity,
        speed=math.hypot(*velocity) if velocity else None,
        velocity_unit="px/s" if (v2 and velocity) else None,
        speed_unit="px/s" if (v2 and velocity) else None,
        possession_state="unknown" if v2 else None,
    )


def _frame_players(frame_key, frames, team, v2):
    if v2:
        prev = frames.get((round(frame_key[0] - 0.12, 2), frame_key[1]), [])
    else:
        prev = frames.get(round(frame_key - 0.12, 2), [])
    players = []
    for player in frames[frame_key]:
        if player["id"] < 0:
            continue
        previous = next((candidate for candidate in prev if candidate["id"] == player["id"]), None)
        players.append(_build_player_state(player, previous, team, v2))
    return players


def _frame_events(events, timestamp, asof_window_s):
    return [
        EventRecord(
            id=event["id"],
            type=event["type"],
            t=event["t"][0],
            actors=[f"track_{actor[-1]}" for actor in event.get("actors", [])],
            zone=event.get("zone") or None,
            conf=event.get("conf"),
        )
        for event in events
        if _event_is_asof(timestamp, event["t"][0], asof_window_s)
    ]


def _phase_hint(events):
    types = {event.type for event in events}
    if {"make", "shot"} & types:
        return "game_action"
    if events:
        return "game_transition"
    return "no_event_window"


def _build_frame_state(frame_key, frames, frames_meta, events, team, v2, run_id, asof_window_s):
    timestamp = frame_key[0] if v2 else frame_key
    players = _frame_players(frame_key, frames, team, v2)
    window_events = _frame_events(events, timestamp, asof_window_s)
    meta = frames_meta.get(frame_key) or {}
    state = FrameState(
        frame_id=int(timestamp * 100),
        timestamp=timestamp,
        schema_version="framestate/v2" if v2 else None,
        state_ref=StateRef(
            run_id=run_id,
            seg_id=meta.get("seg_id"),
            source_frame_index=meta.get("frame"),
            source_t_s=round(float(timestamp), 3),
            pts=None,
            builder_version=BUILDER_VERSION,
        ) if v2 else None,
        camera=CameraState(shot_type="broadcast_halfcourt", homography_confidence=None),
        ball=BallState(possessor=None, source="cv_track"),
        players=players,
        events=window_events,
        phase_hint=_phase_hint(window_events),
    )
    return state.model_dump_json() if v2 else state.model_dump_json(exclude=_V1_EXCLUDE)


def _write_worldstate(out_path, frames, frames_meta, events, team, v2, run_id,
                      t0, t1, asof_window_s):
    count = 0
    with out_path.open("w", encoding="utf-8") as target:
        for frame_key in sorted(frames):
            timestamp = frame_key[0] if v2 else frame_key
            if t0 is not None and timestamp < t0:
                continue
            if t1 is not None and timestamp > t1:
                continue
            target.write(
                _build_frame_state(
                    frame_key, frames, frames_meta, events, team, v2, run_id, asof_window_s
                ) + "\n"
            )
            count += 1
    return count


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
    v2 = _validate_build_options(schema, asof_window_s, t0, t1)
    run_dir, tracks_jsonl, events_json, team_map_json, out_path = _resolve_input_paths(
        run_dir, tracks_jsonl, events_json, team_map_json, out_path
    )
    events, team = _load_events_and_team(events_json, team_map_json)
    frames, frames_meta = _read_track_frames(tracks_jsonl, v2)
    rid = _resolve_run_id(run_dir, run_id) if v2 else None
    count = _write_worldstate(
        out_path, frames, frames_meta, events, team, v2, rid, t0, t1, asof_window_s
    )
    print(f"WorldState v0 ({schema}, builder={BUILDER_VERSION}{', run_id=' + rid if rid else ''}): {count} 帧 → {out_path}")
    print(f"players均值: {sum(len(frame) for frame in frames.values()) / max(len(frames), 1):.1f}")
    return out_path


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
