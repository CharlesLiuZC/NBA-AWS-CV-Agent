#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WindowRace P0 —— 持球者→单个接球目标的「直接传球」时间竞争包络(方案 §5 / T3 任务卡)。

把"底角空了"升级成可检验的时间竞争:球先到,还是防守先到(谁先到走廊/接球点)。
本模块是 WorldState 的纯函数式消费者(方案 §2.3):只读 versioned WorldState 帧序列
(artifacts/runs/*/worldstate_ball.jsonl),不读 tracks/CSV/API,不写回 WorldState。

合同要点(违反任何一条=返工):
- 双时间轴 future isolation(方案 §2.2):决策特征只读 [T0-2s, T0] 前缀;
  本文件所有计算入口 `envelope_from_frames` 第一步就切前缀,T0 之后的帧字节
  永不进入任何特征(测试 test_future_isolation 锁死)。
- 联合情景采样(§5.2):N 网格全因子组合,同一情景内 release/pass_speed/receiver/
  catch/reaction/vmax 参数绑定;严禁把不同变量的独立极值拼成"最坏情况"。
  包络 [low,high] = 同一情景内算出的 margin 在全部情景上的 min/max。
- verdict 只有五值:robust_open | robust_closed | indeterminate | insufficient |
  unsupported_action;guard band 预注册(默认 0.05s)。
  * 全部可行情景的必要 margin 都越过 guard band → robust_open
  * 某必要 margin 在全部可行情景都反向越过 guard band,或全部情景接球同步
    不可行(有证据的晚到)→ robust_closed
  * 可行/不可行情景并存,或 margin 区间重叠 → indeterminate(不宣布最佳路线)
  * 输入缺失(持球人/接球人/防守集合/单位不匹配等)→ insufficient,保留缺失原因
  * action != pass → unsupported_action 并 abstain
- calibrated_probability 恒 null(无校准证据);relative_score P0 恒 null;
  best_route_declared 恒 false(§5.2 两候选区间重叠不宣布最佳路线)。
- 未知不猜:本 run 无单应性(court_xy 全 null,homography_confidence null),
  几何退化为像素平面并在 envelope 显式标注 unit=px + geometry_basis;shot clock
  缺失只关闭 budget claim(budget_margin_s=null),不影响其余图层;球员逐帧速度
  缺失时防守可达集按 omnidirectional-v1 运动上限剖面包络(保守,显式版本化)。
- 确定性(V3 replay hash):无时钟、无随机、无 uuid;envelope_id 由输入规范形
  哈希派生;同输入+同 config 两次运行的输出 JSON 逐字节一致。

跑法:
  python counterfactual/window_race.py episode            # 冻结回合 → window_race.json
  python counterfactual/window_race.py single --t0 3303.89
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALGORITHM_VERSION = "window-race-v1"
ENVELOPE_SCHEMA = "window_race_envelope/v1"
BUNDLE_SCHEMA = "window_race_bundle/v1"

# 预注册判定参数(冻结于测试之前, 方案 §5.2)
GUARD_BAND_S_DEFAULT = 0.05
PREFIX_WINDOW_S = 2.0          # 决策前缀窗口 [T0-2s, T0](方案 §2.2)
POSSESSION_CONF_MIN = 0.5      # 持球关系可用下限(T3 派发令)
T0_FRAME_TOL_S = 0.30          # T0 帧定位容差(本 run 帧距 ~0.21s)
GRID_N_DEFAULT = 5             # 每维情景网格点数(奇数→含端点与中点)
CORRIDOR_POINTS = 13           # 走廊离散 s 点数
VALID_HOLDER_TEAMS = ("HOU", "DAL")   # REF/unknown 持球=身份不可用,不做时间比较
NEUTRAL_TEAMS = ("REF", "unknown", "none", None, "")

# 联合情景参数维度(顺序冻结;参与网格全因子组合)
RANGE_KEYS = (
    "release_delay_s",        # τ_release  传球启动时长
    "pass_speed_px_s",        # v_pass     直接传球地速(像素单位档)
    "receiver_move_time_s",   # τ_ready    接球者进入候选接球区/准备接球的时刻
    "catch_control_delay_s",  # τ_catch    收球控制时长
    "defender_reaction_s",    # τ_react    防守反应延迟
    "defender_vmax_px_s",      # v_max      防守运动上限(omnidirectional-v1)
)

VERDICTS = ("robust_open", "robust_closed", "indeterminate", "insufficient", "unsupported_action")

# ---------------------------------------------------------------------------
# 版本化假设规格(assumption spec)
# 数值来源全部可回溯:本 run episode 窗口 [3294.5,3317.0] 的实测分布 + 宽区间先验,
# 只给区间不给点估计("没有可验证动作边界时扩大范围,不猜到小数点后两位")。
# 实测底数(worldstate_ball.jsonl, 845 个可见踝点对):
#   逐帧位移速度 n=663: p50=70 / p95=222 / max=624 px/s
#   踝中点→髋中点(腿长 ~0.9m) p50=91px → 本机位身体比例 ~101px/m
# ---------------------------------------------------------------------------
ASSUMPTION_SPECS = {
    "pixel-broadcast-v1": {
        "spec_id": "pixel-broadcast-v1",
        "unit": "px",
        "geometry_basis": "pixel_no_homography",
        "derivation": (
            "court_xy 全 null + homography_confidence null → 无米制几何;全部距离为广播像素平面。"
            "pass_speed_px_s=[500,2000]=观测冲刺上界 624px/s 的 0.8~3.2 倍(直接传球快于任何人跑动);"
            "defender_vmax_px_s=[220,700]=窗口位移速度 p95=222 到 max=624 放宽到 700;"
            "catch_zone_radius_px=40≈0.44×中位腿长91px≈0.4m 接球半径;corridor_half_width 同源;"
            "release/receiver/catch/reaction 为宽区间先验,无小数点后两位伪精度"
        ),
        "scenario_ranges": {
            "release_delay_s": [0.20, 0.60],
            "pass_speed_px_s": [500.0, 2000.0],
            "receiver_move_time_s": [0.20, 0.60],
            "catch_control_delay_s": [0.10, 0.35],
            "defender_reaction_s": [0.15, 0.45],
            "defender_vmax_px_s": [220.0, 700.0],
        },
        "shot_prepare_s": None,           # P0 只做"完成传球"claim,不做出手 claim
        "catch_zone_radius_px": 40.0,
        "corridor_half_width_px": 40.0,
        "defender_motion_limits": "omnidirectional-v1",
        "receive_tolerance_rule": "2*catch_zone_radius/pass_speed(球穿越接球区的时间窗,情景绑定)",
    },
}

DEFAULT_SPEC_ID = "pixel-broadcast-v1"

# 冻结回合默认路径(派发令指定)
DEFAULT_WORLDSTATE = ROOT / "artifacts" / "runs" / "20261002-164143-0362da728ad6" / "worldstate_ball.jsonl"
DEFAULT_EPISODE_MANIFEST = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "manifest.json"
DEFAULT_OUT = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "window_race.json"


# ---------------------------------------------------------------------------
# 基础工具(全部纯函数/确定性)
# ---------------------------------------------------------------------------

def _r(x, nd=4):
    """确定性舍入;消灭 -0.0。"""
    if x is None:
        return None
    v = round(float(x), nd)
    return 0.0 if v == 0 else v


def _interval(values):
    """[low, high] 或 None(空集)。"""
    if not values:
        return None
    return [_r(min(values)), _r(max(values))]


def _linspace(lo, hi, n):
    if n <= 1:
        return [(lo + hi) / 2.0]
    step = (hi - lo) / (n - 1)
    vals = [lo + i * step for i in range(n)]
    vals[0], vals[-1] = lo, hi
    return vals


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def dump_json(path, obj):
    """确定性写盘:sort_keys + 固定缩进 → 同输入逐字节一致(V3 replay hash)。"""
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    Path(path).write_text(text, encoding="utf-8")
    return text


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def load_frames(path):
    """读 WorldState JSONL(唯一允许的输入侧;禁止读 tracks.jsonl)。"""
    frames = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                frames.append(json.loads(line))
    frames.sort(key=lambda r: r["timestamp"])
    return frames


# ---------------------------------------------------------------------------
# 前缀切片与几何(future isolation 唯一入口)
# ---------------------------------------------------------------------------

def prefix_frames(frames, t0, window_s=PREFIX_WINDOW_S):
    """[T0-window, T0] 前缀。本模块对 T0 之后帧的唯一合法操作是:丢弃。"""
    return [f for f in frames if t0 - window_s <= f["timestamp"] <= t0]


def frame_at_or_before(frames, t0, tol=T0_FRAME_TOL_S):
    """ts<=t0 的最近帧(在 tol 内);没有则 None。绝不取 T0 之后的帧。"""
    cands = [f for f in frames if f["timestamp"] <= t0]
    if not cands:
        return None
    best = min(cands, key=lambda f: (t0 - f["timestamp"], f.get("frame_id", 0)))
    return best if (t0 - best["timestamp"]) <= tol else None


def foot_point(player):
    """踝中点=脚点;双踝不可见时取单踝;全不可见→None。"""
    pose = player.get("pose") or {}
    a, b = pose.get("ankle_l"), pose.get("ankle_r")
    pa = a.get("xy") if a and a.get("visible") else None
    pb = b.get("xy") if b and b.get("visible") else None
    if pa and pb:
        return [(pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0]
    return pa or pb


def position_of(player, unit):
    """按几何档取位置:unit='m' 只认 court_xy(禁止像素/米混算);'px' 用踝中点脚点。"""
    if unit == "m":
        c = player.get("court_xy")
        if not c or len(c) < 2 or not all(math.isfinite(float(v)) for v in c[:2]):
            return None
        return [float(c[0]), float(c[1])]
    fp = foot_point(player)
    if not fp or not all(math.isfinite(float(v)) for v in fp[:2]):
        return None
    return [float(fp[0]), float(fp[1])]


def geometry_unit_of(frame):
    """帧内任一球员有 court_xy → 'm'(米制);否则 'px'(像素退化档)。"""
    for p in frame.get("players", []):
        if p.get("court_xy"):
            return "m"
    return "px"


# ---------------------------------------------------------------------------
# 持球切换点检测与 T0 选择(episode 模式;规则冻结可回放)
# ---------------------------------------------------------------------------

def possession_switch_t0s(frames, window, conf_min=POSSESSION_CONF_MIN,
                          valid_teams=VALID_HOLDER_TEAMS):
    """窗口内的持球切换点:possessor 与前一帧不同,且新持球 ball.confidence>=conf_min。

    返回按 t0 升序的候选列表(含未中选者,便于审计)。
    只读 t<=t0 的帧判定切换;持球者队伍必须可分类(HOU/DAL),REF/unknown 不做时间比较。
    """
    t_lo, t_hi = window
    switches = []
    prev_possessor = None
    for prev, cur in zip(frames, frames[1:]):
        if cur["timestamp"] > t_hi:
            break
        poss = (cur.get("ball") or {}).get("possessor")
        if poss != prev_possessor and poss is not None:
            t0 = cur["timestamp"]
            prev_possessor = poss
            if not (t_lo <= t0 <= t_hi):
                continue
            ball = cur.get("ball") or {}
            conf = ball.get("confidence")
            holder = next((p for p in cur.get("players", []) if p.get("player_id") == poss), None)
            holder_team = (holder or {}).get("team")
            row = {
                "t0": _r(t0, 3),
                "holder": poss,
                "ball_confidence": _r(conf, 2) if conf is not None else None,
                "holder_team": holder_team,
                "holder_in_frame": holder is not None,
                "holder_foot_usable": foot_point(holder) is not None if holder else False,
                "holder_prefix_frames": _holder_persistence(frames, t0, poss),
            }
            row["eligible"] = bool(
                conf is not None and conf >= conf_min
                and holder is not None and row["holder_foot_usable"]
                and holder_team in valid_teams
            )
            switches.append(row)
        else:
            prev_possessor = poss
    return switches


def _holder_persistence(frames, t0, holder_id, window_s=PREFIX_WINDOW_S):
    """持球人在 [T0-2s,T0] 前缀出现的帧数(只读过去)。"""
    return sum(
        1
        for f in prefix_frames(frames, t0, window_s)
        for p in f.get("players", [])
        if p.get("player_id") == holder_id
    )


def select_episode_t0s(switches, max_n=5):
    """冻结选择规则:eligible 切换点按「持球人前缀持续性」降序,平手取更早 t0,取前 max_n。"""
    eligible = [s for s in switches if s["eligible"]]
    eligible.sort(key=lambda s: (-s["holder_prefix_frames"], s["t0"]))
    return eligible[:max_n]


# ---------------------------------------------------------------------------
# 候选解析(持球者→最近同队队友;防守=对方可分类队员)
# ---------------------------------------------------------------------------

def nearest_teammate(frame, holder_id, holder_team, unit="px"):
    """冻结规则:P0 直接传球,目标=T0 帧上脚点可用的最近同队队友(非持球者)。
    平手按 track_id 字典序,保证确定性。"""
    holder = next((q for q in frame["players"] if q.get("player_id") == holder_id), None)
    holder_fp = position_of(holder, unit) if holder else None
    if holder_fp is None:
        return None
    best = None
    for p in frame.get("players", []):
        if p.get("player_id") == holder_id or p.get("team") != holder_team:
            continue
        fp = position_of(p, unit)
        if not fp:
            continue
        cand = (dist(holder_fp, fp), p["player_id"], fp)
        if best is None or cand[:2] < best[:2]:
            best = cand
    if best is None:
        return None
    return (best[1], best[2], best[0])  # (track_id, foot, distance)


def split_defenders(frame, holder_team, unit="px"):
    """可见防守人=对方队伍且脚点可用;REF/unknown 计入 unclassified(身份不明不做截线证据)。"""
    defenders, unclassified = [], []
    for p in frame.get("players", []):
        team = p.get("team")
        fp = position_of(p, unit)
        if not fp:
            continue
        if team == holder_team:
            continue
        if team in NEUTRAL_TEAMS:
            unclassified.append(p["player_id"])
        else:
            defenders.append({"track_id": p["player_id"], "team": team, "xy": fp})
    return defenders, unclassified


# ---------------------------------------------------------------------------
# request 构建(把 WorldState 前缀解析成 WindowRaceRequest, §5.1)
# ---------------------------------------------------------------------------

def _request_skeleton(frames, t0, action, run_id, episode_ref, prefix_window_s):
    pre = prefix_frames(frames, t0, prefix_window_s)
    return {
        "schema": "window_race_request/v1",
        "action": action,
        "t0": _r(t0, 3),
        "run_id": run_id,
        "episode_ref": episode_ref,
        "as_of": None,
        "holder": None,
        "target": None,
        "defenders": [],
        "unclassified": [],
        "geometry": None,
        "shot_clock_remaining_s": None,
        "evidence_refs": [],
        "prefix_frame_ids": [f.get("frame_id") for f in pre],
        "missing_reasons": [],
        "notes": [],
    }, pre


def _apply_segment_selection(candidates, pre, t0_frame, seg_id, req):
    same_time = [f for f in candidates if f.get("timestamp") == t0_frame["timestamp"]]
    if seg_id is not None:
        same_time = [
            f for f in same_time
            if isinstance(f.get("state_ref"), dict)
            and f["state_ref"].get("seg_id") == seg_id
        ]
        pre = [
            f for f in pre
            if isinstance(f.get("state_ref"), dict)
            and f["state_ref"].get("seg_id") == seg_id
        ]
        req["prefix_frame_ids"] = [f.get("frame_id") for f in pre]
        t0_frame = same_time[0] if same_time else None
    elif len(same_time) > 1 and all(isinstance(f.get("state_ref"), dict) for f in same_time):
        segs = {f["state_ref"].get("seg_id") for f in same_time}
        if len(segs) > 1:
            req["missing_reasons"].append(
                "state_ref_ambiguous_at_t0(multiple frames share nearest source_t; provide seg_id)"
            )
            return None, pre, True
    return t0_frame, pre, False


def _select_t0_frame(frames, t0, pre, seg_id, req):
    """Select the as-of frame and apply segment disambiguation rules."""
    candidates = [f for f in frames if f.get("timestamp") <= t0]
    t0_frame = frame_at_or_before(frames, t0)
    if t0_frame is None:
        req["missing_reasons"].append(
            "t0_frame_missing(no frame within %.2fs before t0)" % T0_FRAME_TOL_S
        )
        return None, pre
    selected, pre, ambiguous = _apply_segment_selection(candidates, pre, t0_frame, seg_id, req)
    if selected is None and not ambiguous:
        req["missing_reasons"].append("state_ref_seg_id_missing")
    return selected, pre


def _attach_state_ref(req, t0_frame, run_id):
    state_ref = t0_frame.get("state_ref")
    if state_ref is not None and not isinstance(state_ref, dict):
        req["missing_reasons"].append("state_ref_invalid(expected object)")
        state_ref = None
    if isinstance(state_ref, dict):
        req["as_of"] = dict(state_ref)
        if run_id is not None and state_ref.get("run_id") not in (None, run_id):
            req["missing_reasons"].append(
                "run_id_mismatch(request=%s, state_ref=%s)" % (run_id, state_ref.get("run_id"))
            )
        source_t = state_ref.get("source_t_s")
        if not isinstance(source_t, (int, float)) or not math.isfinite(float(source_t)):
            req["missing_reasons"].append("state_ref_source_t_invalid")
        elif abs(float(source_t) - float(t0_frame["timestamp"])) > 1e-3:
            req["missing_reasons"].append("state_ref_source_t_mismatch")
        return
    req["as_of"] = {
        "run_id": run_id,
        "seg_id": None,
        "source_frame_index": None,
        "source_t_s": _r(t0_frame["timestamp"], 3),
        "pts": None,
        "builder_version": None,
        "note": "legacy frame_id=%s; state_ref 未提供,不将其当 source_frame_index"
                 % t0_frame.get("frame_id"),
    }


def _attach_possession(req, t0_frame, config):
    ball = t0_frame.get("ball") or {}
    poss = ball.get("possessor")
    conf = ball.get("confidence")
    if poss is None:
        req["missing_reasons"].append("possessor_missing")
    elif conf is None or (isinstance(conf, float) and not math.isfinite(conf)):
        req["missing_reasons"].append("possessor_conf_invalid")
    elif conf < config["possession_conf_min"]:
        req["missing_reasons"].append(
            "possessor_conf_below_min(conf=%s < %s)" % (_r(conf, 2), config["possession_conf_min"])
        )
    holder = next((p for p in t0_frame.get("players", []) if p.get("player_id") == poss), None)
    if poss is not None and holder is None:
        req["missing_reasons"].append("holder_not_in_frame")
        return None, True
    if holder is not None:
        team = holder.get("team")
        if team not in VALID_HOLDER_TEAMS:
            req["missing_reasons"].append("holder_team_unclassified(team=%s)" % team)
        req["holder"] = {"track_id": poss, "team": team}
    return holder, False


def _attach_geometry(req, t0_frame, spec, holder):
    unit = geometry_unit_of(t0_frame)
    if unit != spec["unit"]:
        req["missing_reasons"].append(
            "assumption_unit_mismatch(geometry=%s, spec=%s)" % (unit, spec["unit"])
        )
        return unit, False
    if holder is not None:
        hpos = position_of(holder, unit)
        if hpos is None:
            req["missing_reasons"].append(
                "holder_foot_unavailable" if unit == "px" else "holder_court_xy_unavailable"
            )
        else:
            req["geometry"] = {"unit": unit, "holder_xy": hpos}
    return unit, True


def _attach_target(req, t0_frame, target_ref, unit):
    if not req["holder"] or req["missing_reasons"]:
        return
    team = req["holder"]["team"]
    if target_ref is not None:
        target = next((p for p in t0_frame.get("players", []) if p.get("player_id") == target_ref), None)
        if target is None:
            req["missing_reasons"].append("target_not_in_frame(%s)" % target_ref)
        elif target.get("team") != team:
            req["missing_reasons"].append("target_team_mismatch(%s)" % target.get("team"))
        else:
            target_pos = position_of(target, unit)
            if target_pos is None:
                req["missing_reasons"].append(
                    "target_foot_unavailable" if unit == "px" else "target_court_xy_unavailable"
                )
            else:
                req["target"] = {"track_id": target_ref, "team": target.get("team"), "xy": target_pos}
        return
    near = nearest_teammate(t0_frame, req["holder"]["track_id"], team, unit)
    if near is None:
        req["missing_reasons"].append("no_receiver_candidate(no same-team foot point at t0)")
        return
    track_id, target_pos, distance = near
    req["target"] = {"track_id": track_id, "team": team, "xy": target_pos}
    req["notes"].append(
        "target_selection_rule=nearest_teammate(distance=%s%s)" % (_r(distance, 1), unit)
    )


def _attach_defenders(req, t0_frame, unit):
    if not req["holder"] or not req["holder"].get("team"):
        return
    defenders, unclassified = split_defenders(t0_frame, req["holder"]["team"], unit)
    req["defenders"] = defenders
    req["unclassified"] = unclassified
    if not defenders and not req["missing_reasons"]:
        req["missing_reasons"].append("defender_set_empty(intercept evidence unavailable)")


def _attach_corridor(req, spec):
    if not req["geometry"] or not req["target"]:
        return
    length = dist(req["geometry"]["holder_xy"], req["target"]["xy"])
    if length <= 2 * float(_spec_value(spec, "catch_zone_radius_")):
        req["missing_reasons"].append("corridor_degenerate(length<=catch_zone_diameter)")
    req["geometry"]["corridor_length"] = _r(length, 2)
    if req["geometry"]["corridor_length"] == 0:
        req["missing_reasons"].append("corridor_length_zero")


def _attach_shot_clock(req, t0_frame):
    clock = (t0_frame.get("game") or {}).get("shot_clock")
    if clock is None:
        req["notes"].append("shot_clock_unavailable(budget claim disabled)")
        return
    try:
        clock_value = float(clock)
    except (TypeError, ValueError):
        clock_value = math.nan
    if not math.isfinite(clock_value) or clock_value < 0:
        req["missing_reasons"].append("shot_clock_invalid")
    else:
        req["shot_clock_remaining_s"] = _r(clock_value, 2)


def _attach_evidence(req, t0_frame, worldstate_path, worldstate_sha):
    if worldstate_path is None:
        return
    path = Path(worldstate_path)
    event = {
        "type": "worldstate",
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "t0_frame_id": t0_frame.get("frame_id"),
        "prefix_frame_ids": req["prefix_frame_ids"],
    }
    if worldstate_sha:
        event["sha256"] = worldstate_sha
    req["evidence_refs"].append(event)


def build_request(frames, t0, config, run_id=None, episode_ref=None,
                  action="pass", target_ref=None, worldstate_path=None,
                  worldstate_sha=None, seg_id=None):
    """解析 T0 前缀 → request dict。所有读取只发生在 [T0-2s, T0]。"""
    spec = ASSUMPTION_SPECS[config["spec_id"]]
    req, pre = _request_skeleton(
        frames, t0, action, run_id, episode_ref, config["prefix_window_s"]
    )
    t0_frame, _ = _select_t0_frame(frames, t0, pre, seg_id, req)
    if t0_frame is None:
        return req
    _attach_state_ref(req, t0_frame, run_id)
    holder, aborted = _attach_possession(req, t0_frame, config)
    if aborted:
        return req
    unit, compatible = _attach_geometry(req, t0_frame, spec, holder)
    if not compatible:
        return req
    _attach_target(req, t0_frame, target_ref, unit)
    _attach_defenders(req, t0_frame, unit)
    _attach_corridor(req, spec)
    _attach_shot_clock(req, t0_frame)
    _attach_evidence(req, t0_frame, worldstate_path, worldstate_sha)
    return req


# ---------------------------------------------------------------------------
# 联合情景采样与包络计算(§5.2 计算分解)
# ---------------------------------------------------------------------------

def sample_joint_scenarios(spec, grid_n):
    """全因子网格;返回 (keys, [param_tuple,...])。同一情景内参数绑定,
    严禁独立极值拼接(每个 tuple 就是一个联合情景)。键序冻结→确定性。"""
    if not isinstance(grid_n, int) or grid_n < 1:
        raise ValueError("grid_n 必须是正整数")
    ranges = spec["scenario_ranges"]
    for key, bounds in ranges.items():
        if not isinstance(bounds, (list, tuple)) or len(bounds) != 2:
            raise ValueError("assumption range %s 必须是 [low, high]" % key)
        low, high = (float(bounds[0]), float(bounds[1]))
        if not math.isfinite(low) or not math.isfinite(high) or low > high:
            raise ValueError("assumption range %s 必须满足 low<=high" % key)
    keys = list(RANGE_KEYS) if all(k in ranges for k in RANGE_KEYS) else sorted(ranges)
    axes = [_linspace(float(ranges[k][0]), float(ranges[k][1]), grid_n) for k in keys]
    return keys, list(itertools.product(*axes))


def _spec_value(spec, prefix):
    """按前缀取 spec 标量(catch_zone_radius_px / _m 等单位后缀自适应)。"""
    for k, v in spec.items():
        if isinstance(v, (int, float)) and k.startswith(prefix):
            return v
    raise KeyError("assumption spec 缺 %s* 参数" % prefix)


def _corridor_points(a, b, n=CORRIDOR_POINTS):
    pts = []
    for s in _linspace(0.0, 1.0, n):
        pts.append((a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s))
    return pts


def _scenario_dimensions(spec, config):
    keys, scenarios = sample_joint_scenarios(spec, config["grid_n"])
    pass_key = next(key for key in keys if key.startswith("pass_speed_"))
    vmax_key = next(key for key in keys if key.startswith("defender_vmax_"))
    required = ("release_delay_s", pass_key, "receiver_move_time_s",
                "catch_control_delay_s", "defender_reaction_s", vmax_key)
    if any(key not in keys for key in required):
        raise ValueError("assumption spec %s 缺联合情景必需维度" % spec["spec_id"])
    return keys, scenarios, pass_key, vmax_key


def _evaluate_scenarios(request, keys, scenarios, pass_key, vmax_key, distance,
                        s_pts, d_line_band, d_end_band, catch_r):
    sync_all, feasible, corridor_m, receive_m, budget_m, finish_t = [], [], [], [], [], []
    for params in scenarios:
        values = dict(zip(keys, params))
        release, pass_speed = values["release_delay_s"], values[pass_key]
        ready, catch = values["receiver_move_time_s"], values["catch_control_delay_s"]
        reaction, vmax = values["defender_reaction_s"], values[vmax_key]
        ball_end = release + distance / pass_speed
        tolerance = 2.0 * catch_r / pass_speed
        sync_margin = tolerance - max(0.0, ready - ball_end)
        sync_all.append(sync_margin)
        if sync_margin < 0.0:
            continue
        feasible.append(params)
        corridor_margin = min(
            reaction + d_line_band[i][k] / vmax
            - (release + distance * s_pts[k] / pass_speed)
            for i in range(len(d_line_band)) for k in range(len(s_pts)))
        receive_time = ball_end + catch
        receive_margin = min(
            reaction + d_end_band[i] / vmax - receive_time
            for i in range(len(d_end_band)))
        corridor_m.append(corridor_margin)
        receive_m.append(receive_margin)
        finish_t.append(receive_time)
        if request["shot_clock_remaining_s"] is not None:
            budget_m.append(request["shot_clock_remaining_s"] - receive_time)
    return sync_all, feasible, corridor_m, receive_m, budget_m, finish_t


def _populate_outputs(out, ranges, pass_key, distance, sync_all, corridor_m,
                      receive_m, budget_m, finish_t, shot_clock_remaining_s):
    out["release_s"] = [_r(ranges["release_delay_s"][0]), _r(ranges["release_delay_s"][1])]
    out["flight_s"] = [_r(distance / ranges[pass_key][1]), _r(distance / ranges[pass_key][0])]
    out["receiver_arrival_s"] = [_r(ranges["receiver_move_time_s"][0]), _r(ranges["receiver_move_time_s"][1])]
    out["receiver_sync_margin_s"] = _interval(sync_all)
    out["catch_control_delay_s"] = [_r(ranges["catch_control_delay_s"][0]), _r(ranges["catch_control_delay_s"][1])]
    out["finish_s"] = _interval(finish_t)
    out["corridor_margin_s"] = _interval(corridor_m)
    out["receive_margin_s"] = _interval(receive_m)
    out["finish_margin_s"] = None
    out["budget_margin_s"] = (
        _interval(budget_m) if shot_clock_remaining_s is not None else None)


def compute_envelope(request, config):
    """request+config → WindowRaceEnvelope(§5.3)。纯函数,确定性。"""
    spec = ASSUMPTION_SPECS[config["spec_id"]]
    env = _envelope_skeleton(request, config, spec)

    # ① unsupported_action:P0 只支持 pass,abstain 不套传球公式
    if request["action"] not in ("pass",):
        env["verdict"] = "unsupported_action"
        env["missing_reasons"] = ["unsupported_action:%s(P0 仅支持直接 pass)" % request["action"]]
        return env

    # ② insufficient:前置条件缺失,保留原因(§5.1)
    if request["missing_reasons"]:
        env["missing_reasons"] = list(request["missing_reasons"])
        env["verdict"] = "insufficient"
        return env

    holder_xy = request["geometry"]["holder_xy"]
    target_xy = request["target"]["xy"]
    L = dist(holder_xy, target_xy)
    defenders = request["defenders"]
    catch_r = float(_spec_value(spec, "catch_zone_radius_"))
    corridor_w = float(_spec_value(spec, "corridor_half_width_"))
    s_pts = _linspace(0.0, 1.0, config["corridor_points"])
    c_pts = _corridor_points(holder_xy, target_xy, config["corridor_points"])
    ranges = spec["scenario_ranges"]

    # 情景无关预计算:防守人到走廊点/接球点的距离
    d_line = [[dist(d["xy"], c) for c in c_pts] for d in defenders]
    d_line_band = [[max(0.0, v - corridor_w) for v in row] for row in d_line]
    d_end_band = [max(0.0, dist(d["xy"], target_xy) - catch_r) for d in defenders]

    keys, scenarios, pass_key, vmax_key = _scenario_dimensions(spec, config)
    sync_all, feas, corridor_m, receive_m, budget_m, finish_t = _evaluate_scenarios(
        request, keys, scenarios, pass_key, vmax_key, L, s_pts, d_line_band,
        d_end_band, catch_r)
    _populate_outputs(
        env["outputs"], ranges, pass_key, L, sync_all, corridor_m, receive_m,
        budget_m, finish_t, request["shot_clock_remaining_s"])
    guard = config["guard_band_s"]
    out = env["outputs"]

    env["scenario_counts"] = {
        "total": len(scenarios), "feasible": len(feas),
        "receiver_late": len(scenarios) - len(feas),
    }

    # verdict 判定规则(冻结于测试前,§5.2)
    necessary = {"corridor_margin_s": out["corridor_margin_s"],
                 "receive_margin_s": out["receive_margin_s"]}
    if request["shot_clock_remaining_s"] is not None:
        necessary["budget_margin_s"] = out["budget_margin_s"]

    verdict, verdict_notes, verdict_missing = _classify_verdict(
        len(feas), len(scenarios), necessary, guard
    )
    env["verdict"] = verdict
    env["notes"].extend(verdict_notes)
    env["missing_reasons"].extend(verdict_missing)
    if env["verdict"] in ("robust_open", "robust_closed"):
        env["stable_under"] = spec["spec_id"]

    env["evidence_refs"] = list(request["evidence_refs"]) + [
        {"type": "assumption_spec", "id": spec["spec_id"]},
        {"type": "defender_set", "track_ids": [d["track_id"] for d in defenders]},
        {"type": "corridor", "holder": request["holder"]["track_id"],
         "target": request["target"]["track_id"],
         "points": [[_r(c[0], 2), _r(c[1], 2)] for c in c_pts]},
    ]
    env["missing_reasons"].extend(
        m for m in (
            "budget_margin_s=null:%s" % ("shot_clock_missing" if request["shot_clock_remaining_s"] is None else "n/a"),
            "finish_margin_s=null:P0 pass-only(出手 claim 不启用)",
        ) if not m.endswith("n/a")
    )
    return env


def _envelope_skeleton(request, config, spec):
    t0 = request["t0"]
    cand_id = "pass@t0=%s" % t0
    if request["holder"]:
        cand_id += ":%s" % request["holder"]["track_id"]
    if request["target"]:
        cand_id += "->%s" % request["target"]["track_id"]
    digest_src = canonical_json({
        "candidate_id": cand_id, "t0": t0, "action": request["action"],
        "geometry": request["geometry"], "holder": request["holder"],
        "target": request["target"], "defenders": request["defenders"],
        "shot_clock": request["shot_clock_remaining_s"],
        "spec_id": spec["spec_id"], "guard_band_s": config["guard_band_s"],
        "grid_n": config["grid_n"], "corridor_points": config["corridor_points"],
        "algorithm_version": ALGORITHM_VERSION,
    })
    return {
        "schema": ENVELOPE_SCHEMA,
        "envelope_id": "wr-" + hashlib.sha256(digest_src.encode("utf-8")).hexdigest()[:12],
        "algorithm_version": ALGORITHM_VERSION,
        "as_of": request["as_of"],
        "candidate_id": cand_id,
        "action": request["action"],
        "assumption_spec_id": spec["spec_id"],
        "assumption_ranges": dict(spec["scenario_ranges"]),
        "assumption_derivation": spec["derivation"],
        "unit": spec["unit"],
        "geometry_basis": spec["geometry_basis"],
        "defender_motion_limits": spec["defender_motion_limits"],
        "guard_band_s": config["guard_band_s"],
        "outputs": {
            "release_s": None, "flight_s": None, "receiver_arrival_s": None,
            "receiver_sync_margin_s": None, "catch_control_delay_s": None,
            "finish_s": None, "corridor_margin_s": None, "receive_margin_s": None,
            "finish_margin_s": None, "budget_margin_s": None,
        },
        "verdict": None,
        "stable_under": None,
        "relative_score": None,          # P0 恒 null
        "calibrated_probability": None,  # 恒 null(无校准证据,§2.1)
        "best_route_declared": False,    # §5.2:区间重叠不宣布最佳路线
        "evidence_refs": [],
        "missing_reasons": [],
        "notes": list(request.get("notes", [])),
        "prefix_window_s": config["prefix_window_s"],
        "scenario_counts": None,
        "unclassified_visible": list(request.get("unclassified", [])),
    }


def envelope_from_frames(frames, t0, config, **kwargs):
    """便捷入口:frames(全量)→ 切前缀 → request → envelope。
    future isolation 在此强制:T0 之后帧不进入任何计算。"""
    req = build_request(frames, t0, config, **kwargs)
    return compute_envelope(req, config)


def _classify_verdict(feasible, total, necessary, guard):
    """Classify precomputed margin intervals using the frozen guard band.

    Kept as a small pure compatibility seam so boundary contracts can test the
    policy independently of geometry and scenario generation.
    """
    if total <= 0:
        return "indeterminate", [], ["no_scenarios"]
    if feasible <= 0:
        return "robust_closed", ["all_scenarios_receiver_late(接球同步全不可行)"], [
            "margins_null:全部情景接球同步不可行,无完成时刻可比较"
        ]
    if feasible < total:
        return "indeterminate", ["mixed_feasibility(可行/接球晚到情景并存)"], []
    if any(iv is None for iv in necessary.values()):
        return "indeterminate", [], []
    intervals = list(necessary.values())
    if any(iv[1] < -guard for iv in intervals):
        return "robust_closed", [], []
    if intervals and all(iv[0] > guard for iv in intervals):
        return "robust_open", [], []
    return "indeterminate", [], []


def default_config(spec_id=DEFAULT_SPEC_ID, guard_band_s=GUARD_BAND_S_DEFAULT,
                   grid_n=GRID_N_DEFAULT):
    if spec_id not in ASSUMPTION_SPECS:
        raise ValueError("unknown assumption spec: %s" % spec_id)
    if not isinstance(grid_n, int) or grid_n < 1:
        raise ValueError("grid_n 必须是正整数")
    if not math.isfinite(float(guard_band_s)) or guard_band_s < 0:
        raise ValueError("guard_band_s 必须是非负有限数")
    return {
        "spec_id": spec_id,
        "guard_band_s": guard_band_s,
        "grid_n": grid_n,
        "corridor_points": CORRIDOR_POINTS,
        "prefix_window_s": PREFIX_WINDOW_S,
        "possession_conf_min": POSSESSION_CONF_MIN,
    }


# ---------------------------------------------------------------------------
# 冻结回合批量产出(episode 模式)
# ---------------------------------------------------------------------------

def build_episode_bundle(worldstate_path, episode_manifest_path, config,
                         max_t0=5, run_id=None):
    ws_path = Path(worldstate_path)
    frames = load_frames(ws_path)
    ws_sha = sha256_file(ws_path)
    manifest = json.loads(Path(episode_manifest_path).read_text(encoding="utf-8"))
    man_sha = sha256_file(Path(episode_manifest_path))
    primary = manifest["primary_episode"]
    window = primary["source_window"]
    run_id = run_id or manifest.get("linked_run", {}).get("run_dir", "").rstrip("/").split("/")[-1] \
        or (ws_path.parent.name)

    episode_ref = {
        "episode_id": manifest.get("episode_id"),
        "run_id": run_id,
        "source_window": window,
        "t0_possession_change": primary.get("t0_possession_change"),
        "seg_span": primary.get("seg_span"),
        "manifest_path": str(Path(episode_manifest_path).relative_to(ROOT)),
        "manifest_sha256": man_sha,
        "video_sha256": manifest.get("source_video", {}).get("sha256"),
    }

    switches = possession_switch_t0s(frames, window,
                                     conf_min=config["possession_conf_min"])
    selected = select_episode_t0s(switches, max_n=max_t0)

    envelopes = []
    for row in selected:
        env = envelope_from_frames(
            frames, row["t0"], config,
            run_id=run_id, episode_ref=episode_ref,
            worldstate_path=ws_path, worldstate_sha=ws_sha,
        )
        envelopes.append(env)

    counts = {v: 0 for v in VERDICTS}
    for e in envelopes:
        counts[e["verdict"]] += 1
    spec = ASSUMPTION_SPECS[config["spec_id"]]
    bundle = {
        "schema": BUNDLE_SCHEMA,
        "producer": "counterfactual/window_race.py %s" % ALGORITHM_VERSION,
        "algorithm_version": ALGORITHM_VERSION,
        "episode_ref": episode_ref,
        "worldstate_source": {
            "path": str(ws_path.relative_to(ROOT)) if ws_path.is_relative_to(ROOT) else str(ws_path),
            "sha256": ws_sha, "frames_total": len(frames), "unit": spec["unit"],
            "geometry_basis": spec["geometry_basis"],
        },
        "t0_selection": {
            "rule": ("episode 窗口内 possessor 切换点,ball.confidence>=0.5,持球人队伍可分类"
                     "(HOU/DAL)且 T0 帧脚点可用;按持球人 [T0-2s,T0] 前缀持续性降序,平手取更早 t0,取前 %d" % max_t0),
            "conf_min": config["possession_conf_min"],
            "candidates_evaluated": switches,
            "selected_t0s": [s["t0"] for s in selected],
        },
        "assumption_spec": dict(spec),
        "guard_band_s": config["guard_band_s"],
        "joint_sampling": {
            "grid_n_per_dim": config["grid_n"], "dimensions": list(RANGE_KEYS),
            "note": "全因子联合网格,同情景内参数绑定;禁止独立极值拼接(方案 §5.2)",
        },
        "envelopes": envelopes,
        "summary": {
            "envelope_count": len(envelopes),
            "verdict_counts": counts,
            "best_route_declared": False,
            "calibrated_probability": None,
            "limitations": [
                "无单应性:像素几何退化档,秒数只在 pixel-broadcast-v1 假设组内可比(D 类话语)",
                "shot clock 缺失:budget claim 全部关闭",
                "REF/unknown 身份球员不入防守集合(身份不明不猜)",
            ],
        },
    }
    return bundle


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="WindowRace P0 直接传球时间竞争包络(方案 §5/T3)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ep = sub.add_parser("episode", help="冻结回合批量:选 3-5 个持球 T0 → window_race.json")
    p_ep.add_argument("--worldstate", default=str(DEFAULT_WORLDSTATE))
    p_ep.add_argument("--episode-manifest", default=str(DEFAULT_EPISODE_MANIFEST))
    p_ep.add_argument("--out", default=str(DEFAULT_OUT))
    p_ep.add_argument("--spec", default=DEFAULT_SPEC_ID)
    p_ep.add_argument("--guard-band", type=float, default=GUARD_BAND_S_DEFAULT)
    p_ep.add_argument("--grid-n", type=int, default=GRID_N_DEFAULT)
    p_ep.add_argument("--max-t0", type=int, default=5)

    p_one = sub.add_parser("single", help="单 T0 包络(打印 JSON)")
    p_one.add_argument("--worldstate", default=str(DEFAULT_WORLDSTATE))
    p_one.add_argument("--t0", type=float, required=True)
    p_one.add_argument("--target", default=None, help="显式接球目标 track_id(默认最近同队队友)")
    p_one.add_argument("--action", default="pass", help="P0 仅支持 pass;其余返回 unsupported_action")
    p_one.add_argument("--spec", default=DEFAULT_SPEC_ID)
    p_one.add_argument("--guard-band", type=float, default=GUARD_BAND_S_DEFAULT)
    p_one.add_argument("--grid-n", type=int, default=GRID_N_DEFAULT)

    args = ap.parse_args(argv)
    config = default_config(args.spec, args.guard_band, args.grid_n)
    if args.spec not in ASSUMPTION_SPECS:
        print("未知 assumption spec: %s(可用: %s)" % (args.spec, ", ".join(ASSUMPTION_SPECS)))
        return 2

    if args.cmd == "episode":
        bundle = build_episode_bundle(args.worldstate, args.episode_manifest, config,
                                      max_t0=args.max_t0)
        dump_json(args.out, bundle)
        for e in bundle["envelopes"]:
            print("[envelope] %s | verdict=%s" % (e["candidate_id"], e["verdict"]))
        print("selected_t0s=%s" % bundle["t0_selection"]["selected_t0s"])
        print("verdict_counts=%s" % json.dumps(bundle["summary"]["verdict_counts"], sort_keys=True))
        print("written: %s" % args.out)
        return 0

    # single
    frames = load_frames(args.worldstate)
    env = envelope_from_frames(frames, args.t0, config, action=args.action,
                               target_ref=args.target, run_id=Path(args.worldstate).parent.name,
                               worldstate_path=args.worldstate,
                               worldstate_sha=sha256_file(args.worldstate))
    print(json.dumps(env, ensure_ascii=False, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
