# -*- coding: utf-8 -*-
"""VisualSpec 编译器 — claim → 画面(T5 任务卡,冠军方案 §9.2 23s 脚本 + §12.1 Visualize 行)。

职责(画面编译层,Renderer 的唯一输入):
  1. 只消费 status=active 的 claim;display_policy=hide 的 claim 零 layer;
  2. occurrence 表(§9.2):occ1=正常播放 0-3s / occ2=freeze at T0 / occ3=倒带 1s / occ4=复播
     + spec 级 end card(22-23s,O/D/S/F 徽标);
  3. layer 类型白名单:role_highlight(角色点亮)/corridor(传球走廊)/time_band(时间带)/
     badge(来源徽标,作 layer 字段与 end card 汇总,不单独占屏)/caption(字幕行);
  4. freeze 帧几何 = WorldState 该帧 tracks(像素坐标,px 退化档,与 T3 一致);
     play/rewind 的 anchors 只采样 [start, T0] 帧前缀——occ4 复播不携带 T0 后几何(future isolation);
  5. 门控(V8 预注册):同屏 layer 类别≤4;正文(字幕)≤2 行;forbidden_phrases 全局禁;
     indeterminate envelope 只画走廊与中性区间带,不画先后结论;禁止写任何概率数字。

纪律:纯函数+CLI;只读 claims/claim_graph.json、window_race sidecar、episode manifest、
worldstate jsonl(唯一 writer 产物);输出逐字节确定(无时间戳,排序固定),同输入重放 hash 一致。
跑法: cd 仓库根 && python visual_spec/spec.py build  [--out artifacts/gold/episode_houdal_0201/visual_spec.json]
                 python visual_spec/spec.py validate --spec <path>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_CLAIMS = ROOT / "claims" / "claim_graph.json"
DEFAULT_OUT = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "visual_spec.json"

SCHEMA = "visual_spec/v1"

# ── §9.2 23s 呈现表(presentation 秒;source 区间由 T0 派生) ─────────────────
OCC_PLAN = (
    # (occurrence_id, presentation, pres_range, source offset 相对 T0)
    ("occ1", "play",   (0.0, 3.0),   (-3.0, 0.0)),
    ("occ2", "freeze", (3.0, 14.0),  (0.0, 0.0)),
    ("occ3", "rewind", (14.0, 18.0), (-1.0, 0.0)),
    ("occ4", "resume", (18.0, 22.0), (0.0, 4.0)),
)
END_CARD_PRES = (22.0, 23.0)
PRESENTATION_DURATION_S = 23.0

LAYER_TYPES = ("role_highlight", "corridor", "time_band", "caption")  # 屏上类别白名单
MAX_CATEGORIES_PER_OCC = 4      # V8: 同屏标注 ≤4 类
MAX_CAPTION_LINES_PER_OCC = 2   # V8: 正文 ≤2 行
MAX_ANCHORS = 6                 # play/rewind 每段最多采样帧数(确定性等距)

_RE_PSEUDO_PRECISION = re.compile(r"\d+\.\d+\s*s\b")   # 0.37s 类伪精确时间
_RE_PROBABILITY = re.compile(r"\d+(\.\d+)?\s*%")


# ── 小工具(全部确定性) ────────────────────────────────────────────────────

def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _px(v) -> list:
    """像素坐标统一 2 位小数(px 退化档;与 T3 走廊 2 位一致)。"""
    return [round(float(v[0]), 2), round(float(v[1]), 2)]


def _dist(a: list, b: list) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm_path(p: str) -> Path:
    return ROOT / str(p).replace("\\", "/")


def _foot(prow: dict):
    """脚点 = 双踝中点(WorldState pose 像素);不可用返回 None。"""
    pose = prow.get("pose") or {}
    a, b = pose.get("ankle_l"), pose.get("ankle_r")
    if not a or not b or not a.get("xy") or not b.get("xy"):
        return None
    if not (a.get("visible") and b.get("visible")):
        return None
    return [(a["xy"][0] + b["xy"][0]) / 2.0, (a["xy"][1] + b["xy"][1]) / 2.0]


class _WorldState:
    """只读索引:frame_id → 行(唯一 writer 产物,不重算任何事实)。"""

    def __init__(self, path: Path):
        self.path = path
        self.rows = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                self.rows[int(row["frame_id"])] = row

    def frame(self, frame_id: int):
        return self.rows.get(int(frame_id))

    def frames_in(self, t_start: float, t_end: float, t_max: float):
        """[t_start, t_end] 且 t<=t_max 的帧,按时间升序(future isolation 上限)。"""
        out = [r for r in sorted(self.rows.values(), key=lambda r: r["timestamp"])
               if t_start <= r["timestamp"] <= t_end and r["timestamp"] <= t_max + 1e-9]
        return out


def _sample(frames: list, k: int = MAX_ANCHORS) -> list:
    """确定性等距采样 ≤k 帧。"""
    if len(frames) <= k:
        return frames
    idx = {round(i * (len(frames) - 1) / (k - 1)) for i in range(k)}
    return [frames[i] for i in sorted(idx)]


# ── claim 侧定位(T4 产物只读) ─────────────────────────────────────────────

def _find_scenario(graph: dict) -> dict:
    scen = [c for c in graph["claims"]
            if c.get("kind") == "scenario" and c.get("status") == "active"]
    if not scen:
        raise SystemExit("无 active scenario claim:Hero 单洞见缺位,fail closed")
    if len(scen) > 1:
        scen.sort(key=lambda c: c["claim_id"])
    return scen[0]


def _scope_claims(graph: dict, primary: dict) -> list:
    """primary + 依赖闭包(依赖闭包含观察 claim;其余 T0 的 claims 不进 Hero)。"""
    by_id = {c["claim_id"]: c for c in graph["claims"]}
    scope, stack = {}, [primary["claim_id"]]
    while stack:
        cid = stack.pop()
        if cid in scope:
            continue
        c = by_id[cid]
        scope[cid] = c
        stack.extend(c.get("dependency_claim_ids") or [])
    return [scope[cid] for cid in sorted(scope)]


def _evidence(corridor_claim: dict, ev_type: str) -> dict:
    for ref in corridor_claim.get("evidence_refs") or []:
        if ref.get("type") == ev_type:
            return ref
    return {}


# ── 几何编译(WorldState 该帧 tracks → layer geometry) ────────────────────

def _nearest_two_defenders(defense_claim: dict, frame: dict, corridor_pts: list) -> list:
    """确定性规则:claim.actors.defenders ∩ 该帧可见脚点,按(到走廊折线最近点距, track_id)
    升序取 2。§9.2 freeze 只亮最近两名相关防守者。"""
    by_id = {p["player_id"]: p for p in frame.get("players") or []}
    cand = []
    for tid in sorted(defense_claim["actors"].get("defenders") or []):
        prow = by_id.get(tid)
        if not prow:
            continue
        foot = _foot(prow)
        if foot is None:
            continue
        d = min(_dist(foot, pt) for pt in corridor_pts) if corridor_pts else None
        cand.append((round(d, 4) if d is not None else float("inf"), tid, foot, round(d, 2) if d is not None else None))
    cand.sort(key=lambda t: (t[0], t[1]))
    return [{"track_id": tid, "foot_px": _px(foot), "distance_to_corridor_px": dpx}
            for _, tid, foot, dpx in cand[:2]]


def _holder_geom(claim: dict, frame: dict) -> dict:
    by_id = {p["player_id"]: p for p in frame.get("players") or []}
    tid = claim["actors"].get("holder")
    prow = by_id.get(tid)
    holder = {"track_id": tid, "label": "持球人"}
    if prow:
        foot = _foot(prow)
        if foot is not None:
            holder["foot_px"] = _px(foot)
    ball = frame.get("ball") or {}
    if claim["actors"].get("holder") and ball.get("possessor") == tid and ball.get("xy"):
        holder["ball_px"] = _px(ball["xy"])
    return holder


def _role_layer(claim: dict, occ_id: str, seq: int, geometry: dict, basis: str,
                anchors=None, fade=None) -> dict:
    layer = {
        "type": "role_highlight",
        "layer_id": f"{occ_id}-L{seq}",
        "claim_id": claim["claim_id"],
        "badge": "O" if claim.get("kind") == "observed" else "S",
        "geometry": geometry,
        "visual_basis": basis,
    }
    if anchors is not None:
        layer["anchors"] = anchors
    if fade:
        layer["fade"] = fade
    return layer


def _caption_layer(claim: dict, occ_id: str, seq: int, phrase: str, phrase_idx: int, line: int) -> dict:
    return {
        "type": "caption",
        "layer_id": f"{occ_id}-L{seq}",
        "claim_id": claim["claim_id"],
        "badge": "O" if claim.get("kind") == "observed" else "S",
        "text": phrase,
        "line": line,
        "allowed_phrase_source": f"allowed_phrases[{phrase_idx}]",
    }


def _anchor_row(frame: dict, holder_id: str, defender_ids: list) -> dict:
    by_id = {p["player_id"]: p for p in frame.get("players") or []}
    row = {"t_s": round(float(frame["timestamp"]), 3), "frame_id": int(frame["frame_id"])}
    hp = by_id.get(holder_id)
    if hp:
        foot = _foot(hp)
        if foot is not None:
            row["holder_foot_px"] = _px(foot)
    ball = frame.get("ball") or {}
    if ball.get("possessor") == holder_id and ball.get("xy"):
        row["ball_px"] = _px(ball["xy"])
    defs = {}
    for tid in defender_ids:
        prow = by_id.get(tid)
        if prow:
            foot = _foot(prow)
            if foot is not None:
                defs[tid] = _px(foot)
    if defs:
        row["defenders_foot_px"] = defs
    return row


# ── layer 编译(WorldState 几何 → layer;按 occurrence 显式编排) ─────────────

def _holder_layer(claim: dict, ctx: dict) -> dict:
    """持球角色点亮。occ1/occ3 带前缀 anchors;occ2 静态 freeze;occ4 静态 T0 锚+褪回实色。"""
    occ_id = ctx["occ_id"]
    frame = ctx["t0_frame"]
    geometry = {"holder": _holder_geom(claim, frame)}
    basis = f"worldstate frame_id={ctx['t0_frame_id']} (px 退化档)"
    if occ_id in ("occ1", "occ3"):
        anchors = [_anchor_row(f, claim["actors"]["holder"],
                               ctx["defense_ids"] if occ_id == "occ3" else [])
                   for f in ctx["anchor_frames"]]
        basis = f"worldstate frames [start,T0] n={len(anchors)} (px 退化档)"
        return _role_layer(claim, occ_id, ctx["seq"], geometry, basis, anchors=anchors)
    if occ_id == "occ4":
        return _role_layer(claim, occ_id, ctx["seq"], geometry, basis,
                           fade="scenario_to_fact")
    return _role_layer(claim, occ_id, ctx["seq"], geometry, basis)


def _defense_layer(claim: dict, ctx: dict) -> dict:
    """防守点亮:freeze=最近两名静态;rewind=最近两名+前缀 anchors(防守移动)。"""
    frame = ctx["t0_frame"]
    defs = _nearest_two_defenders(claim, frame, ctx["corridor_pts"])
    if not defs:
        return None
    nearest_ids = [d["track_id"] for d in defs]
    geometry = {"defenders": defs}
    basis = (f"worldstate frame_id={ctx['t0_frame_id']} (px 退化档);"
             "最近两名=到走廊折线最近点距升序")
    if ctx["occ_id"] == "occ3":
        anchors = [_anchor_row(f, "", nearest_ids) for f in ctx["anchor_frames"]]
        return _role_layer(claim, ctx["occ_id"], ctx["seq"], geometry,
                           basis + ";anchors=rewind 前缀帧", anchors=anchors)
    return _role_layer(claim, ctx["occ_id"], ctx["seq"], geometry, basis)


def _scenario_layers(claim: dict, ctx: dict, subset: str) -> list:
    """情景 layers。subset: 'full'(occ2:接应+走廊+时间带+字幕) | 'corridor'(occ3:走廊+字幕)。"""
    occ_id = ctx["occ_id"]
    frame = ctx["t0_frame"]
    corridor_pts = ctx["corridor_pts"]
    out = []
    seq = ctx["seq"]

    def take():
        nonlocal seq
        seq += 1

    if subset == "full":
        receiver = claim["actors"].get("receiver")
        if receiver:
            by_id = {p["player_id"]: p for p in frame.get("players") or []}
            prow = by_id.get(receiver)
            geom = {"receiver": {"track_id": receiver, "label": "接应点"}}
            if prow:
                foot = _foot(prow)
                if foot is not None:
                    geom["receiver"]["foot_px"] = _px(foot)
            layer = _role_layer(claim, occ_id, seq, geom,
                                f"worldstate frame_id={ctx['t0_frame_id']} (px 退化档)")
            layer["badge"] = "S"
            out.append(layer)
            take()
    if corridor_pts:
        mid = corridor_pts[len(corridor_pts) // 2]
        out.append({
            "type": "corridor",
            "layer_id": f"{occ_id}-L{seq}",
            "claim_id": claim["claim_id"],
            "badge": "S",
            "geometry": {
                "points_px": [_px(p) for p in corridor_pts],
                "half_width_px": ctx["corridor_half_width_px"],
                "holder": claim["actors"].get("holder"),
                "target": claim["actors"].get("receiver"),
                "window_bracket": {"kind": "neutral_mid_and_end",
                                   "mid_px": _px(mid),
                                   "end_px": _px(corridor_pts[-1])},
            },
            "assumption_group": claim.get("assumption_spec_id"),
            "visual_basis": "claim evidence corridor (px 退化档,继承 T3)",
        })
        take()
    if subset == "full":
        # 时间带:区间取自 window_race envelope outputs 原值;indeterminate 不画先后结论
        env = ctx["envelope"]
        if env and claim.get("verdict") == "indeterminate":
            outs = env.get("outputs") or {}
            bands = []
            if outs.get("finish_s"):
                bands.append(("ball_arrival", outs["finish_s"],
                              "球到达区间(假设组内);envelope.outputs.finish_s"))
            if outs.get("corridor_margin_s"):
                bands.append(("defender_close_margin", outs["corridor_margin_s"],
                              "截线裕度区间 margin=防守-球,跨零=区间重叠;"
                              "envelope.outputs.corridor_margin_s"))
            for bkind, rng, basis in bands:
                zero_cross = float(rng[0]) <= 0.0 <= float(rng[1])
                out.append({
                    "type": "time_band",
                    "layer_id": f"{occ_id}-L{seq}",
                    "claim_id": claim["claim_id"],
                    "badge": "S",
                    "band": {"kind": bkind, "range_s": [float(rng[0]), float(rng[1])],
                             "zero_cross": zero_cross, "basis": basis},
                    "ordering_claim": False,   # indeterminate:只画带,不画先后结论
                    "visual_basis": "window_race envelope 原值,未做任何二次推导",
                })
                take()
    # 字幕:由 occurrence 组装层统一出(可挂任意 scope claim),仅取 allowed_phrases
    return out


def _caption_layers(ctx: dict, claims_by_id: dict) -> list:
    out = []
    seq = ctx["seq"]
    for cid, phrase_idx, line in ctx.get("caption_plan", []):
        claim = claims_by_id.get(cid)
        if claim is None:
            continue
        phrases = claim.get("allowed_phrases") or []
        if phrase_idx >= len(phrases):
            continue
        out.append(_caption_layer(claim, ctx["occ_id"], seq, phrases[phrase_idx], phrase_idx, line))
        seq += 1
    return out


# ── claim → layers(门控核心;hide/非 active 恒空) ─────────────────────────

def layers_for_claim(claim: dict, ctx: dict) -> list:
    """单 claim → layers(通用门控入口,供门控单测直接调用)。

    门控:非 active 或 display_policy=hide → [](零 layer)。
    """
    if claim.get("status") != "active":
        return []
    if claim.get("display_policy") == "hide":
        return []
    if claim.get("kind") == "observed" and claim["actors"].get("holder"):
        return [_holder_layer(claim, ctx)]
    if claim.get("kind") == "observed" and claim["actors"].get("defenders"):
        layer = _defense_layer(claim, ctx)
        return [layer] if layer else []
    if claim.get("kind") == "scenario":
        return _scenario_layers(claim, ctx, ctx.get("scenario_subset", "full"))
    return []


# ── occurrence 组装 ────────────────────────────────────────────────────────

def _caption_plan(verdict: str, scen: dict, defense: dict) -> dict:
    """§9.2 各 occurrence 的字幕计划(全部取 allowed_phrases;正文≤2 行)。"""
    plan = {}
    if verdict == "indeterminate":
        # occ2 两行:走廊事实行 + 不确定结论行(§9.2 不确定版)
        plan["occ2"] = [(scen["claim_id"], 0, 1), (scen["claim_id"], 1, 2)]
        # occ3 一行:防守集合观察(P0 只复述一条可回源证据)
        plan["occ3"] = [(defense["claim_id"], 0, 1)] if defense else []
    elif verdict in ("robust_open", "robust_closed"):
        plan["occ2"] = [(scen["claim_id"], 0, 1)]
        plan["occ3"] = [(defense["claim_id"], 0, 1)] if defense else []
    else:  # insufficient / unsupported:诚实留白
        plan = {}
    return plan


def _build_occurrences(scope: list, scen: dict, envelope: dict, ws: _WorldState,
                       t0: float, t0_frame_id: int, source_window: list) -> tuple:
    possessor = next((c for c in scope if c.get("actors", {}).get("holder")
                      and c.get("status") == "active"
                      and c.get("display_policy") != "hide"
                      and c["as_of"]["source_t_s"] == scen["as_of"]["source_t_s"]), None)
    defense = next((c for c in scope if c.get("actors", {}).get("defenders")
                    and c.get("status") == "active"
                    and c.get("display_policy") != "hide"
                    and c["as_of"]["source_t_s"] == scen["as_of"]["source_t_s"]), None)

    corridor_ref = _evidence(scen, "corridor")
    corridor_pts = corridor_ref.get("points") or []
    corridor_half = float((envelope.get("assumption_spec") or {}).get("corridor_half_width_px")
                          or (envelope.get("assumption_ranges") or {}).get("corridor_half_width_px")
                          or 40.0)
    defense_ids = (defense["actors"]["defenders"] if defense
                   else scen["actors"].get("defenders") or [])

    caption_plan = _caption_plan(scen.get("verdict"), scen, defense)
    claims_by_id = {c["claim_id"]: c for c in scope}
    # §9.2 每 occurrence 的编排:哪些 claim 角色出 layer、情景层给多少
    emission = {
        "occ1": {"holder": True, "defenders": False, "scenario": None},           # 轻量角色点
        "occ2": {"holder": True, "defenders": True, "scenario": "full"},          # freeze 全量
        "occ3": {"holder": True, "defenders": True, "scenario": "corridor"},      # 倒带:走廊+防守移动
        "occ4": {"holder": True, "defenders": False, "scenario": None},           # 复播:回到比赛
    }
    occurrences = []
    for occ_id, presentation, pres, (s_off_a, s_off_b) in OCC_PLAN:
        src_a = max(source_window[0], round(t0 + s_off_a, 3))
        src_b = min(source_window[1], round(t0 + s_off_b, 3))
        plan = emission[occ_id]
        ctx = {
            "occ_id": occ_id, "seq": 1, "t0_frame": ws.frame(t0_frame_id),
            "t0_frame_id": t0_frame_id, "corridor_pts": corridor_pts,
            "corridor_half_width_px": corridor_half, "envelope": envelope,
            "defense_ids": defense_ids, "caption_plan": caption_plan.get(occ_id, []),
            "anchor_frames": [], "scenario_subset": plan["scenario"],
        }
        if presentation in ("play", "rewind"):
            ctx["anchor_frames"] = _sample(ws.frames_in(src_a, src_b, t0))
        layers = []
        # 顺序固定:持球观察 → 防守观察 → 接应/走廊/时间带/字幕(scenario)
        if plan["holder"] and possessor is not None:
            layers.extend(layers_for_claim(possessor, ctx))
            ctx["seq"] = 1 + len(layers)
        if plan["defenders"] and defense is not None:
            layers.extend(layers_for_claim(defense, ctx))
            ctx["seq"] = 1 + len(layers)
        if plan["scenario"] and scen is not None:
            layers.extend(layers_for_claim(scen, ctx))
            ctx["seq"] = 1 + len(layers)
        layers.extend(_caption_layers(ctx, claims_by_id))
        beats = []
        if occ_id == "occ2" and layers:
            ids = [l["layer_id"] for l in layers]
            beats = [
                {"at_presentation_s": 3.0, "layers": ids[:3],
                 "note": "§9.2 3-5s:只亮持球角色、接应区与最近两名相关防守者"},
                {"at_presentation_s": 5.0, "layers": ids[3:6],
                 "note": "§9.2 5-10s:候选走廊+两条中性区间带(indeterminate 不画先后结论)"},
                {"at_presentation_s": 10.0, "layers": ids[6:],
                 "note": "§9.2 10-14s:一句关键证据字幕"},
            ]
        occurrences.append({
            "occurrence_id": occ_id,
            "presentation": presentation,
            "presentation_t_range": [pres[0], pres[1]],
            "source_t_range": [src_a, src_b],
            "playback": ("forward" if presentation in ("play", "resume")
                         else ("freeze_frame" if presentation == "freeze" else "backward")),
            "layers": layers,
            "beats": beats,
        })
    return occurrences, possessor, defense


# ── 门控校验(V8 预注册) ────────────────────────────────────────────────────

def _forbidden_union(graph: dict) -> list:
    phrases = set()
    for c in graph["claims"]:
        phrases.update(c.get("forbidden_phrases") or [])
    return sorted(phrases)


def validate_spec(spec: dict, graph: dict | None = None) -> list:
    """V8 前置校验。返回问题清单(空=全过)。"""
    problems = []
    occs = spec.get("occurrences") or []
    presentations = [o.get("presentation") for o in occs]
    if presentations != ["play", "freeze", "rewind", "resume"]:
        problems.append(f"occurrence 结构不完整: {presentations} != ['play','freeze','rewind','resume']")
    if len(occs) != 4:
        problems.append(f"occurrence 数 {len(occs)} != 4")
    for o in occs:
        oid = o.get("occurrence_id", "?")
        cats = []
        cap_lines = []
        for l in o.get("layers") or []:
            if l.get("type") not in LAYER_TYPES:
                problems.append(f"{oid}: 非法 layer 类型 {l.get('type')}")
            cats.append(l.get("type"))
            if l.get("type") == "caption":
                cap_lines.append(l)
                text = l.get("text", "")
                if _RE_PSEUDO_PRECISION.search(text):
                    problems.append(f"{oid}: 字幕伪精确时间: {text}")
                if _RE_PROBABILITY.search(text):
                    problems.append(f"{oid}: 字幕含概率数字: {text}")
        if len(set(cats)) > MAX_CATEGORIES_PER_OCC:
            problems.append(f"{oid}: 同屏类别 {sorted(set(cats))} > {MAX_CATEGORIES_PER_OCC}")
        if len(cap_lines) > MAX_CAPTION_LINES_PER_OCC:
            problems.append(f"{oid}: 字幕行 {len(cap_lines)} > {MAX_CAPTION_LINES_PER_OCC}")
        if [l.get("line") for l in cap_lines] != list(range(1, len(cap_lines) + 1)):
            problems.append(f"{oid}: 字幕行号不连续")
        rng = o.get("source_t_range") or []
        if len(rng) != 2 or rng[0] > rng[1]:
            problems.append(f"{oid}: source_t_range 非法 {rng}")
        if o.get("presentation") == "freeze" and rng and rng[0] != rng[1]:
            problems.append(f"{oid}: freeze 区间应为单帧 {rng}")
    # forbidden 全局扫描:字幕+note 字段
    forb = set((graph and _forbidden_union(graph)) or
               (spec.get("gates", {}).get("forbidden_phrases") or []))
    def _strings(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("text", "note", "caption"):
                    if isinstance(v, str):
                        yield v
                yield from _strings(v)
        elif isinstance(node, list):
            for v in node:
                yield from _strings(v)
    for s in _strings(spec.get("occurrences")):
        for f in forb:
            if f and f in s:
                problems.append(f"forbidden 短语命中: {f} in {s}")
    # hide claim 零 layer + 非 active 不出现
    if graph:
        by_id = {c["claim_id"]: c for c in graph["claims"]}
        for o in occs:
            for l in o.get("layers") or []:
                cid = l.get("claim_id")
                c = by_id.get(cid)
                if c is None:
                    problems.append(f"layer 引用未知 claim {cid}")
                elif c.get("display_policy") == "hide":
                    problems.append(f"hide claim {cid} 产生了 layer")
                elif c.get("status") != "active":
                    problems.append(f"非 active claim {cid} 产生了 layer")
    # 禁止概率字段
    if spec.get("summary", {}).get("calibrated_probability") is not None:
        problems.append("calibrated_probability 必须缺省(null/无字段)")
    return problems


# ── 主入口 ────────────────────────────────────────────────────────────────

def build_spec(claims_path: Path = DEFAULT_CLAIMS,
               worldstate_path: Path | None = None) -> dict:
    claims_path = Path(claims_path)
    graph = json.loads(claims_path.read_text(encoding="utf-8"))

    episode_ref = graph["episode_ref"]
    manifest_path = _norm_path(episode_ref["manifest_path"])
    bundle_path = _norm_path(graph["source_bundle"]["path"])
    if worldstate_path is None:
        scen0 = _find_scenario(graph)
        ref = _evidence(scen0, "worldstate")
        if not ref or not ref.get("path"):
            raise SystemExit("scenario claim 无 worldstate evidence:freeze 几何不可编译")
        worldstate_path = _norm_path(ref["path"])

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ws = _WorldState(worldstate_path)

    scen = _find_scenario(graph)
    scope = _scope_claims(graph, scen)
    envelope_id = scen.get("source_envelope_id")
    envelope = next((e for e in json.loads(bundle_path.read_text(encoding="utf-8"))["envelopes"]
                     if e.get("envelope_id") == envelope_id), None)
    if envelope is None:
        raise SystemExit(f"envelope {envelope_id} 不在 sidecar 中:fail closed")

    t0 = float(scen["as_of"]["source_t_s"])
    t0_frame_id = int(scen["as_of"]["source_frame_index"])
    if ws.frame(t0_frame_id) is None:
        raise SystemExit(f"WorldState 缺 freeze 帧 {t0_frame_id}:fail closed")
    source_window = list(episode_ref["source_window"])

    occurrences, possessor, defense = _build_occurrences(
        scope, scen, envelope, ws, t0, t0_frame_id, source_window)

    layers_all = [l for o in occurrences for l in o["layers"]]
    by_type, by_badge = {}, {}
    for l in layers_all:
        by_type[l["type"]] = by_type.get(l["type"], 0) + 1
        by_badge[l["badge"]] = by_badge.get(l["badge"], 0) + 1
    gated_hide = sorted(c["claim_id"] for c in graph["claims"]
                        if c.get("display_policy") == "hide")
    gated_inactive = sorted(c["claim_id"] for c in graph["claims"]
                            if c.get("status") != "active")

    src_shas = {
        "claims": _sha256_file(claims_path),
        "window_race": _sha256_file(bundle_path),
        "manifest": _sha256_file(manifest_path),
        "worldstate": _sha256_file(worldstate_path),
    }
    spec_id = "vs-" + hashlib.sha256(
        "|".join([src_shas["claims"], src_shas["window_race"], src_shas["manifest"],
                  src_shas["worldstate"], str(t0), SCHEMA]).encode("utf-8")).hexdigest()[:16]

    claim_kind_of = {c["claim_id"]: c.get("kind") for c in scope}
    badges_claim_level = {"O": 0, "S": 0, "D": 0, "F": None}
    for l in layers_all:
        kind = claim_kind_of.get(l["claim_id"])
        if kind == "observed":
            badges_claim_level["O"] = 1
        elif kind == "scenario":
            badges_claim_level["S"] = 1
        elif kind == "derived":
            badges_claim_level["D"] = 1

    spec = {
        "schema": SCHEMA,
        "spec_id": spec_id,
        "episode_ref": {
            "episode_id": episode_ref["episode_id"],
            "manifest_path": str(manifest_path.relative_to(ROOT)).replace("\\", "/"),
            "manifest_sha256": src_shas["manifest"],
            "source_window": source_window,
            "t0_freeze_s": t0,
            "t0_freeze_frame_id": t0_frame_id,
            "t0_possession_change": episode_ref.get("t0_possession_change"),
            "video_sha256": episode_ref.get("video_sha256"),
        },
        "primary_claim": {
            "claim_id": scen["claim_id"],
            "verdict": scen.get("verdict"),
            "kind": scen.get("kind"),
            "source_envelope_id": envelope_id,
            "assumption_group": scen.get("assumption_spec_id"),
            "best_route_declared": scen.get("best_route_declared", False),
        },
        "geometry_basis": "pixel_no_homography(px 退化档,与 T3 一致;Renderer 不重算事实)",
        "sources": {
            "claims_path": str(claims_path.relative_to(ROOT)).replace("\\", "/"),
            "claims_sha256": src_shas["claims"],
            "window_race_path": str(bundle_path.relative_to(ROOT)).replace("\\", "/"),
            "window_race_sha256": src_shas["window_race"],
            "worldstate_path": str(worldstate_path.relative_to(ROOT)).replace("\\", "/"),
            "worldstate_sha256": src_shas["worldstate"],
            "worldstate_freeze_frame_id": t0_frame_id,
        },
        "renderer_contract": {
            "sole_input": "visual_spec.json(含 freeze 帧 px 几何与 anchors,Renderer 零 tracks/events 读取)",
            "layer_types": list(LAYER_TYPES),
            "badge_semantics": "O=观测 D=派生 S=情景 F=官方(本期 official_layer=disabled,无 F layer)",
            "future_isolation": "spec 不携带 T0 后几何;occ4 复播只播原片+静态 T0 锚",
        },
        "occurrences": occurrences,
        "end_card": {
            "presentation_t_range": list(END_CARD_PRES),
            "badges": badges_claim_level,
            "badge_note": "F=官方层未接入(T7 typed join 未接),不显示官方徽标;"
                          "O/S 计数为本 spec 出现的 claim 来源类",
            "claim_trace": {
                "primary_claim_id": scen["claim_id"],
                "scope_claim_ids": sorted(c["claim_id"] for c in scope),
            },
            "product_line": "球先到，还是防守先到？",
            "product_line_note": "固定产品句(方案 §10),非 claim 断言,不进话语纪律口径",
        },
        "summary": {
            "presentation_duration_s": PRESENTATION_DURATION_S,
            "occurrence_count": len(occurrences),
            "layer_count": len(layers_all),
            "layers_by_type": dict(sorted(by_type.items())),
            "layers_by_badge": dict(sorted(by_badge.items())),
            "scope_claim_count": len(scope),
            "gated_hide_claim_ids": gated_hide,
            "gated_inactive_claim_ids": gated_inactive,
            "verdict": scen.get("verdict"),
            "calibrated_probability": None,
            "ordering_conclusion": False if scen.get("verdict") == "indeterminate" else None,
        },
        "gates": {
            "v8_preregistration": {
                "hide_claim_zero_layer": "PASS",
                "layer_category_max": MAX_CATEGORIES_PER_OCC,
                "caption_lines_max": MAX_CAPTION_LINES_PER_OCC,
                "forbidden_phrases": _forbidden_union(graph),
                "no_probability_numbers": True,
                "deterministic_bytes": "由 tests/test_visual_spec.py 锁定",
            },
        },
    }

    problems = validate_spec(spec, graph)
    spec["gates"]["v8_validate_result"] = {
        "state": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    return spec


def write_spec(spec: dict, out_path: Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(spec, ensure_ascii=False, indent=2) + "\n"
    out_path.write_bytes(data.encode("utf-8"))
    return out_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="VisualSpec 编译器(T5,claim → 画面)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_b = sub.add_parser("build", help="编译冻结回合 visual_spec.json")
    p_b.add_argument("--claims", default=str(DEFAULT_CLAIMS))
    p_b.add_argument("--worldstate", default=None,
                     help="缺省从 scenario claim evidence 的 worldstate 路径解析")
    p_b.add_argument("--out", default=str(DEFAULT_OUT))
    p_v = sub.add_parser("validate", help="校验已生成的 visual_spec.json")
    p_v.add_argument("--spec", default=str(DEFAULT_OUT))
    p_v.add_argument("--claims", default=str(DEFAULT_CLAIMS))
    args = ap.parse_args(argv)

    if args.cmd == "build":
        spec = build_spec(Path(args.claims),
                          Path(args.worldstate) if args.worldstate else None)
        problems = spec["gates"]["v8_validate_result"]["problems"]
        out = write_spec(spec, Path(args.out))
        s = spec["summary"]
        print(f"spec_id={spec['spec_id']} out={out}")
        print(f"occurrences={s['occurrence_count']} layers={s['layer_count']} "
              f"by_type={s['layers_by_type']} by_badge={s['layers_by_badge']}")
        print(f"gated hide={len(s['gated_hide_claim_ids'])} "
              f"inactive={len(s['gated_inactive_claim_ids'])} "
              f"v8={spec['gates']['v8_validate_result']['state']}")
        for p in problems:
            print(f"  PROBLEM: {p}", file=sys.stderr)
        return 0 if not problems else 2
    # validate
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    graph = json.loads(Path(args.claims).read_text(encoding="utf-8"))
    problems = validate_spec(spec, graph)
    if problems:
        for p in problems:
            print(f"PROBLEM: {p}", file=sys.stderr)
        return 2
    print(f"OK {spec.get('spec_id')} occurrences={len(spec.get('occurrences') or [])} "
          f"layers={sum(len(o.get('layers') or []) for o in spec.get('occurrences') or [])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
