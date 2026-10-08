#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Claim Graph / 六类撤回引擎(T4,方案 §7 Claim Graph 依赖图 + §8 撤回测试表)。

职责(T4 任务卡):
- 把 T3 WindowRace sidecar(artifacts/gold/*/window_race.json)与证据依赖编织成
  Claim Ledger:observed 层事实 claim(持球观察/防守集合观察/unknown 记录)
  + scenario 层派生 claim(每个 robust/indeterminate envelope 一条,依赖
  possessor 观察 claim + defender 观察 claim + assumption spec)。
- 实现六类撤回(§8 metamorphic 证据表):future_isolation /
  corridor_evidence_removal / geometry_invalidation / identity_masking /
  assumption_perturbation / official_join_ambiguity。

合同要点(违反任何一条=返工):
- 本模块只消费 T3 sidecar(window_race.json),不读 tracks/CSV/API,不写
  WorldState(唯一 writer 仍是 world_model/state_builder.py,§2.3)。
- 不读 T0 后数据:T3 envelope 已保证 future isolation(§2.2);本层禁止
  outcome 类证据进入任何 claim,future_isolation 撤回测试据此断言
  "结果翻转下 T0 候选与排序等价(零撤回)"。
- unknown 不猜:insufficient envelope 不生成强 claim,只落 observed 层
  unknown 记录(防守缺位/接球目标缺失,原样保留 T3 missing_reason)。
- official 类 claim 本期恒空(T4 派发令:官方层关闭,T7 未接入);引擎仍实现
  official_join_ambiguity:歧义 → 官方层关闭+候选全部入 quarantine,不任选。
- 话语纪律(§2.1):allowed_phrases 只写观察/情景话术;forbidden_phrases 钉死
  官方指标冒名(Gravity/xFG)与概率化表达(calibrated_probability 恒 null)。
- withdraw() 是纯函数:深拷贝入参、不改调用者数据;同 ablation 输入输出逐字节
  一致;对已撤回 claim 不覆盖首个 withdrawal_reason(幂等 fixpoint)。

跑法:
  python claims/claim_graph.py episode      # 冻结回合 → claim_graph.json + withdrawal_report.json
  python claims/claim_graph.py build --bundle PATH [--out PATH]
  python claims/claim_graph.py withdraw --graph PATH --ablation '{"type":...}' [--out PATH]
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

ALGORITHM_VERSION = "claim-graph-v1"
GRAPH_SCHEMA = "claim_graph/v1"
CLAIM_SCHEMA = "claim/v1"
REPORT_SCHEMA = "withdrawal_report/v1"

CLAIM_KINDS = ("observed", "derived", "scenario", "official")
CLAIM_STATUSES = ("active", "degraded", "withdrawn")
DISPLAY_POLICIES = ("show", "show_with_limit", "hide")
ABLATION_TYPES = (
    "future_isolation",
    "corridor_evidence_removal",
    "geometry_invalidation",
    "identity_masking",
    "assumption_perturbation",
    "official_join_ambiguity",
)

# 冻结回合默认路径(T4 派发令)
DEFAULT_BUNDLE = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "window_race.json"
DEFAULT_CLAIMS_OUT = ROOT / "claims" / "claim_graph.json"
DEFAULT_REPORT_OUT = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "withdrawal_report.json"

# 官方层本期关闭(T4 派发令):official 类 claim 恒空
OFFICIAL_LAYER_ENABLED = False

# 话语纪律:任何 claim 一律禁止的短语(官方指标冒名/概率化表达,§2.1)
FORBIDDEN_BASE = ("Gravity", "xFG", "概率", "概率为")

# 假设扰动默认扰动区间(把速度/反应范围扩到确保区间重叠,§8)
PERTURB_RANGES_DEFAULT = {
    "release_delay_s": [0.1, 0.9],
    "pass_speed_px_s": [300.0, 2600.0],
    "receiver_move_time_s": [0.1, 0.9],
    "catch_control_delay_s": [0.05, 0.5],
    "defender_reaction_s": [0.05, 0.7],
    "defender_vmax_px_s": [150.0, 3000.0],
}

_EPS = 1e-9


# ---------------------------------------------------------------------------
# 基础工具(纯函数/确定性)
# ---------------------------------------------------------------------------

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_obj(obj):
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def dump_json(path, obj):
    """确定性写盘:sort_keys + 固定缩进 → 同输入逐字节一致(replay hash)。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    p.write_text(text, encoding="utf-8")
    return text


def _git_commit():
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT),
                           capture_output=True, text=True, timeout=10)
        out = (r.stdout or "").strip()
        return out or None
    except Exception:
        return None


def _utcnow_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_candidate(candidate_id):
    """'pass@t0=3303.89:track_419->track_388' → (holder, receiver|None)。"""
    cid = candidate_id or ""
    holder = receiver = None
    if ":" in cid:
        tail = cid.split(":", 1)[1]
        parts = tail.split("->")
        holder = parts[0].strip() or None
        if len(parts) > 1:
            receiver = parts[1].strip() or None
    return holder, receiver


def _actors_from_envelope(env):
    """从 envelope 的 evidence_refs 还原参与者(持球人/接球目标/防守集合)。"""
    holder, receiver = parse_candidate(env.get("candidate_id", ""))
    defenders = []
    for ref in env.get("evidence_refs", []) or []:
        if ref.get("type") == "defender_set":
            defenders = [str(t) for t in (ref.get("track_ids") or [])]
        if ref.get("type") == "corridor":
            holder = ref.get("holder") or holder
            receiver = ref.get("target") or receiver
    return {"holder": holder, "receiver": receiver, "defenders": defenders}


def _missing_category(reason):
    """T3 missing_reason → unknown 记录类别(原样保留原始 reason,不猜)。"""
    key = str(reason).split("(", 1)[0].strip()
    return {"defender_set_empty": "defense",
            "no_receiver_candidate": "receiver"}.get(key, "other")


# ---------------------------------------------------------------------------
# Claim 构造(observed / scenario;official 恒不构造)
# ---------------------------------------------------------------------------

def _base_claim(claim_id, kind, as_of, env_id):
    return {
        "schema": CLAIM_SCHEMA,
        "claim_id": claim_id,
        "kind": kind,
        "as_of": copy.deepcopy(as_of or {}),
        "source_envelope_id": env_id,
        "actors": {},
        "evidence_refs": [],
        "dependency_claim_ids": [],
        "assumptions": [],
        "text_template_id": None,
        "allowed_visuals": [],
        "allowed_phrases": [],
        "forbidden_phrases": list(FORBIDDEN_BASE),
        "status": "active",
        "withdrawal_reason": None,
        "display_policy": "hide",
    }


def _possessor_claim(env, env_id, bundle_ref):
    as_of = env.get("as_of") or {}
    holder, _ = parse_candidate(env.get("candidate_id", ""))
    t0 = as_of.get("source_t_s")
    c = _base_claim("claim-obs-possessor-%s" % as_of.get("source_frame_index"),
                    "observed", as_of, env_id)
    c["actors"] = {"holder": holder, "receiver": None, "defenders": []}
    world_refs = [r for r in (env.get("evidence_refs") or []) if r.get("type") == "worldstate"]
    c["evidence_refs"] = [copy.deepcopy(r) for r in world_refs] + [copy.deepcopy(bundle_ref)]
    c["text_template_id"] = "tpl.obs.possessor.v1"
    c["allowed_visuals"] = ["ball_marker", "holder_label"]
    c["allowed_phrases"] = ["%s 在 T0=%s 持球(观察)" % (holder, t0)]
    c["display_policy"] = "show"
    return c


def _defense_claim(env, env_id, bundle_ref, defense_ref):
    as_of = env.get("as_of") or {}
    actors = _actors_from_envelope(env)
    c = _base_claim("claim-obs-defense-%s" % as_of.get("source_frame_index"),
                    "observed", as_of, env_id)
    c["actors"] = {"holder": None, "receiver": None, "defenders": list(actors["defenders"])}
    c["evidence_refs"] = [copy.deepcopy(defense_ref), copy.deepcopy(bundle_ref)]
    c["text_template_id"] = "tpl.obs.defense_set.v1"
    c["allowed_visuals"] = ["defender_set_labels"]
    c["allowed_phrases"] = ["防守集合(观察): %s" % ", ".join(actors["defenders"])]
    c["display_policy"] = "show"
    return c


def _unknown_claim(env, env_id, bundle_ref, reason, ordinal=0):
    as_of = env.get("as_of") or {}
    category = _missing_category(reason)
    holder, _ = parse_candidate(env.get("candidate_id", ""))
    token = hashlib.sha256(str(reason).encode("utf-8")).hexdigest()[:8]
    c = _base_claim("claim-obs-unknown-%s-%s-%s" %
                    (as_of.get("source_frame_index"), category, token or ordinal),
                    "observed", as_of, env_id)
    c["actors"] = {"holder": holder, "receiver": None, "defenders": []}
    c["evidence_refs"] = [copy.deepcopy(bundle_ref)]
    c["text_template_id"] = "tpl.obs.unknown.v1"
    c["detail"] = {"category": category, "missing_reason": str(reason)}
    if category == "defense":
        c["allowed_phrases"] = ["防守位置证据缺失,无法判断防守是否到位(记 unknown,不猜)"]
    elif category == "receiver":
        c["allowed_phrases"] = ["无可用接球目标证据,不生成传球情景 claim(记 unknown,不猜)"]
    else:
        c["allowed_phrases"] = ["部分输入缺失:%s(记 unknown,不猜)" % reason]
    c["forbidden_phrases"] = list(FORBIDDEN_BASE) + ["猜测", "大概", "应该是"]
    c["display_policy"] = "hide"   # 记录型 claim:不入叙事,仅供审计/降级链路
    return c


_SCENARIO_PHRASES = {
    "robust_open": [
        "%s→%s 的传球走廊:假设组内全部可行情景下球先于防守到达",
        "窗口稳定开放(限定:仅在本假设组区间内成立)",
    ],
    "robust_closed": [
        "%s→%s 的传球走廊:假设组内全部情景下防守先到或接球不可同步",
        "窗口稳定关闭(限定:仅在本假设组区间内成立)",
    ],
    "indeterminate": [
        "%s→%s 的传球走廊:可行与不可行情景并存(本假设组)",
        "无法可靠判断这一秒窗口是否打开",
    ],
}
_SCENARIO_FORBIDDEN_EXTRA = {
    "robust_open": ["防守不及"],
    "robust_closed": ["空位"],
    "indeterminate": ["稳定开放", "稳定关闭", "肯定空位", "空位无疑", "防守来不及",
                      "最佳路线", "最佳传球"],
}


def _scenario_claim(env, env_id, bundle_ref, poss_id, defense_id):
    as_of = env.get("as_of") or {}
    actors = _actors_from_envelope(env)
    verdict = env.get("verdict")
    c = _base_claim("claim-scn-%s" % env_id, "scenario", as_of, env_id)
    c["actors"] = {
        "holder": actors["holder"], "receiver": actors["receiver"],
        "defenders": list(actors["defenders"]),
    }
    keep_types = ("worldstate", "corridor", "defender_set")
    c["evidence_refs"] = [copy.deepcopy(r) for r in (env.get("evidence_refs") or [])
                          if r.get("type") in keep_types] + [copy.deepcopy(bundle_ref)]
    c["dependency_claim_ids"] = [poss_id] + ([defense_id] if defense_id else [])
    c["assumptions"] = ["assumption:%s" % (env.get("assumption_spec_id") or "unknown-spec")]
    c["text_template_id"] = "tpl.scn.window_race.%s.v1" % verdict
    pair = (actors["holder"] or "?", actors["receiver"] or "?")
    c["allowed_phrases"] = [p % pair if "%s" in p else p for p in _SCENARIO_PHRASES[verdict]]
    c["forbidden_phrases"] = list(dict.fromkeys(
        FORBIDDEN_BASE + ("最佳路线", "最佳传球", "肯定空位", "空位无疑", "必成")
        + tuple(_SCENARIO_FORBIDDEN_EXTRA[verdict])))
    c["verdict"] = verdict
    c["corridor_margin_s"] = (env.get("outputs") or {}).get("corridor_margin_s")
    c["best_route_declared"] = bool(env.get("best_route_declared", False))
    c["assumption_spec_id"] = env.get("assumption_spec_id")
    c["limitations"] = list(env.get("missing_reasons") or [])
    c["allowed_visuals"] = ["corridor_band", "receiver_label", "defender_set_labels",
                            "window_bracket"]
    c["display_policy"] = "show" if verdict in ("robust_open", "robust_closed") else "show_with_limit"
    return c


def claims_from_envelope(env, bundle_ref):
    """单个 T3 envelope → claim 列表(顺序固定:possessor → defense/unknown → scenario)。

    规则(T4 派发令):
    - robust/indeterminate envelope → 1 条 kind=scenario 派生 claim
      (依赖:possessor 观察 claim + defender 观察 claim + assumption spec);
    - insufficient envelope → 不生成强 claim,只落 observed 层事实 claim
      (持球观察 + 缺失项 unknown 记录,原样保留 T3 missing_reason)。
    """
    env_id = env.get("envelope_id") or "env-unknown"
    verdict = env.get("verdict")
    claims = []

    world_refs = [r for r in (env.get("evidence_refs") or [])
                  if r.get("type") == "worldstate"]
    reasons = [str(r) for r in (env.get("missing_reasons") or [])]
    possessor_unavailable = any(
        r.startswith(("possessor_missing", "possessor_conf_", "holder_not_in_frame"))
        for r in reasons
    )
    candidate_holder, _ = parse_candidate(env.get("candidate_id", ""))
    possessor_unavailable = possessor_unavailable or not candidate_holder
    poss = None if possessor_unavailable or not world_refs else _possessor_claim(
        env, env_id, bundle_ref)
    if poss is not None:
        claims.append(poss)

    defense_ref = next((r for r in (env.get("evidence_refs") or [])
                        if r.get("type") == "defender_set"), None)
    defense = _defense_claim(env, env_id, bundle_ref, defense_ref) if defense_ref else None
    if defense is not None:
        claims.append(defense)

    if verdict == "insufficient":
        unknown_reasons = reasons or ([] if world_refs else ["evidence_missing"])
        for ordinal, reason in enumerate(unknown_reasons):
            claims.append(_unknown_claim(env, env_id, bundle_ref, reason, ordinal))
    elif verdict in _SCENARIO_PHRASES:
        if poss is not None and defense is not None:
            claims.append(_scenario_claim(
                env, env_id, bundle_ref, poss["claim_id"], defense["claim_id"]))
        elif poss is not None:
            claims.append(_unknown_claim(env, env_id, bundle_ref,
                                         "defender_evidence_missing"))
        else:
            claims.append(_unknown_claim(env, env_id, bundle_ref,
                                         "possessor_missing" if world_refs else "evidence_missing"))
    # 其余 verdict(unsupported_action 等):只保留观察层,不生成情景 claim
    return claims


# ---------------------------------------------------------------------------
# Graph 组装
# ---------------------------------------------------------------------------

def build_graph(bundle, source_ref=None):
    """window_race bundle(dict) → Claim Graph(dict)。纯函数,不改入参。

    source_ref: {"path": str, "sha256": str};缺省时指向冻结回合 sidecar 并实算 SHA。
    """
    if source_ref is None:
        p = DEFAULT_BUNDLE
        source_ref = {
            "path": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),
            "sha256": sha256_file(p) if p.exists() else None,
        }
    bundle_ref = {"type": "window_race_bundle",
                  "path": source_ref["path"], "sha256": source_ref["sha256"]}

    claims = []
    for env in bundle.get("envelopes", []) or []:
        claims.extend(claims_from_envelope(env, bundle_ref))

    claim_ids = [c["claim_id"] for c in claims]
    if len(claim_ids) != len(set(claim_ids)):
        duplicates = sorted({cid for cid in claim_ids if claim_ids.count(cid) > 1})
        raise ValueError("duplicate claim_id: %s" % ", ".join(duplicates))

    by_kind, by_status, by_display = {}, {}, {}
    for c in claims:
        by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1
        by_display[c["display_policy"]] = by_display.get(c["display_policy"], 0) + 1

    ws = bundle.get("worldstate_source") or {}
    episode_ref = copy.deepcopy(bundle.get("episode_ref") or {})
    graph = {
        "schema": GRAPH_SCHEMA,
        "producer": "claims/claim_graph.py %s" % ALGORITHM_VERSION,
        "algorithm_version": ALGORITHM_VERSION,
        "provenance": {
            # 注:不落 git_commit——本仓库多会话并行前进,graph 必须对固定输入
            # 逐字节可重放(V3 纪律,同 T3);commit 溯源在 withdrawal_report。
            "generated_from": {
                "bundle_schema": bundle.get("schema"),
                "bundle_algorithm_version": bundle.get("algorithm_version"),
                "worldstate_sha256": ws.get("sha256"),
            },
        },
        "episode_ref": episode_ref,
        "source_bundle": {"path": source_ref["path"], "sha256": source_ref["sha256"]},
        "official_layer": {
            "enabled": OFFICIAL_LAYER_ENABLED,
            "state": "disabled",
            "reason": "官方层本期关闭(T4 派发令:T7 typed join 未接入,official 类 claim 恒空)",
            "claim_count": 0,
        },
        "config": {
            "official_layer_enabled": OFFICIAL_LAYER_ENABLED,
            "unknown_policy": "insufficient envelope 只落 observed unknown 记录,不猜",
            "future_isolation": "本层禁止 outcome 类证据;claim 只绑定 [T0-2s,T0] 前缀证据",
        },
        "claims": claims,
        "quarantine": [],
        "summary": {
            "claim_count": len(claims),
            "envelope_count": len(bundle.get("envelopes", []) or []),
            "by_kind": by_kind,
            "by_status": by_status,
            "by_display_policy": by_display,
            "scenario_claim_ids": [c["claim_id"] for c in claims if c["kind"] == "scenario"],
            "unknown_record_count": sum(1 for c in claims
                                        if (c.get("detail") or {}).get("category")),
            "official_claim_count": sum(1 for c in claims if c["kind"] == "official"),
            "calibrated_probability": None,   # 恒 null(无校准证据,§2.1)
            "best_route_declared": False,
        },
        "state": "PASS",
        "remaining_gaps": [
            "T10 ResponseEnvelope 未接入(P1,依赖图虚线;接入后联合情景 claim 可加响应分支)",
            "官方层关闭:T7 typed join 未接入,official claim 恒空",
            "单应性缺失:走廊为像素退化档,秒数只在 pixel-broadcast-v1 假设组内可比(继承 T3)",
            "T5/T6 消费方(display:active claims → VisualSpec/CommentaryPlan)不在本卡范围",
        ],
    }
    return graph


# ---------------------------------------------------------------------------
# 撤回引擎(六类,§8)——withdraw 为纯函数,幂等
# ---------------------------------------------------------------------------

def _set_withdrawn(claim, reason):
    """撤回:保留首个 reason(幂等);撤回后一律不可展示。"""
    if claim["status"] == "withdrawn":
        return
    claim["status"] = "withdrawn"
    claim["withdrawal_reason"] = reason
    claim["display_policy"] = "hide"


def _set_degraded(claim, reason):
    if claim["status"] == "withdrawn":
        return
    claim["status"] = "degraded"
    claim["withdrawal_reason"] = reason
    if claim["display_policy"] == "show":
        claim["display_policy"] = "show_with_limit"


def _actor_ids(claim):
    ids = set()
    actors = claim.get("actors") or {}
    for key in ("holder", "receiver"):
        v = actors.get(key)
        if isinstance(v, str) and v:
            ids.add(v)
    d = actors.get("defenders")
    if isinstance(d, list):
        ids.update(x for x in d if isinstance(x, str))
    return ids


def _defender_ids(claim):
    d = (claim.get("actors") or {}).get("defenders")
    return set(x for x in (d or []) if isinstance(x, str))


def _id_role_map(claim):
    """masked track id → 角色词(点名改为角色,§8)。"""
    actors = claim.get("actors") or {}
    m = {}
    if isinstance(actors.get("holder"), str):
        m[actors["holder"]] = "持球人(角色)"
    if isinstance(actors.get("receiver"), str):
        m[actors["receiver"]] = "接球目标(角色)"
    for d in actors.get("defenders") or []:
        if isinstance(d, str):
            m[d] = "防守人(角色)"
    return m


_VISUAL_ROLE_SWAP = {
    "holder_label": "holder_role_label",
    "receiver_label": "receiver_role_label",
    "defender_set_labels": "defender_role_labels",
}


def _ablate_future_isolation(g, ab):
    """§8 行1:把 T0 后结果由命中换成投失。

    本管线(§2.2)禁止任何 claim 携带 outcome/T0 后证据 → 合法 graph 零撤回,
    T0 候选与排序等价;若存在违规的 outcome 依赖 claim(如上游回归),
    在此被撤回——绝不"因知道结果而改写当时最佳"。
    """
    outcome = ab.get("post_t0_outcome", "missed")
    for c in g["claims"]:
        if c["status"] == "withdrawn":
            continue
        depends_outcome = any(
            r.get("type") == "outcome" or r.get("post_t0") is True
            for r in (c.get("evidence_refs") or []))
        if depends_outcome:
            _set_withdrawn(
                c, "future_isolation:claim 依赖 T0 后结果(%s),违反 §2.2 双时间轴" % outcome)


def _ablate_corridor_evidence_removal(g, ab):
    """§8 行2:移除关键防守人的可靠位置/速度 → 截线结论 withdrawn。

    不应发生:仍播"防守来不及"——截线 claim 与防守观察 claim 一并撤回,
    撤回后 display=hide,下游(T5/T6)不可能再取用。
    """
    removed = set(ab.get("defender_track_ids") or [])
    if not removed:  # 缺省:移除全部防守集合证据
        for c in g["claims"]:
            removed |= _defender_ids(c)
    hit_claims = set()
    for c in g["claims"]:
        if c["status"] == "withdrawn":
            continue
        if _defender_ids(c) & removed:
            _set_withdrawn(
                c, "corridor_evidence_removal:关键防守人位置/速度证据被移除(%s)" % ",".join(sorted(removed)))
            hit_claims.add(c["claim_id"])
    for c in g["claims"]:
        if c["status"] == "withdrawn" or c.get("kind") != "scenario":
            continue
        if (_defender_ids(c) & removed) or (set(c.get("dependency_claim_ids") or []) & hit_claims):
            _set_withdrawn(c, "corridor_evidence_removal:截线结论的防守依赖被移除,不再可支撑")


def _ablate_geometry_invalidation(g, ab):
    """§8 行3:cut 后几何 H 失效 → 米制走廊与时间比较关闭。

    不应发生:跨 cut 沿用旧坐标——cut 之后的几何依赖 claim(带 assumption
    spec 或走廊证据)全部撤回;cut 之前的 claim 不受影响。
    """
    cut = float(ab["cut_at_s"])
    for c in g["claims"]:
        if c["status"] == "withdrawn":
            continue
        t0 = (c.get("as_of") or {}).get("source_t_s")
        if t0 is None or t0 < cut - _EPS:
            continue
        geometry_dependent = bool(c.get("assumptions")) or any(
            r.get("type") in ("corridor", "geometry")
            for r in (c.get("evidence_refs") or []))
        if geometry_dependent:
            _set_withdrawn(
                c, "geometry_invalidation:cut(t=%.3fs)后几何失效,米制走廊与时间比较关闭" % cut)


def _ablate_identity_masking(g, ab):
    """§8 行4:隐去无球人身份 → 点名改为角色或轨迹标识。

    不应发生:猜球员名——masked id 全部进入 forbidden_phrases;claim 不撤回
    (走廊/时间结论不依赖"是谁"),只降级 + 措辞/图层改角色。
    """
    masked = set(ab.get("mask_track_ids") or [])
    if not masked:
        raise ValueError("identity_masking 需要 mask_track_ids 参数")
    for c in g["claims"]:
        if c["status"] == "withdrawn":
            continue
        hit = _actor_ids(c) & masked
        if not hit:
            continue
        role_map = _id_role_map(c)
        phrases = []
        for p in c.get("allowed_phrases") or []:
            for tid in sorted(hit):
                p = p.replace(tid, role_map.get(tid, "未知角色(轨迹标识)"))
            phrases.append(p)
        c["allowed_phrases"] = phrases
        c["allowed_visuals"] = [_VISUAL_ROLE_SWAP.get(v, v)
                                for v in (c.get("allowed_visuals") or [])]
        c["forbidden_phrases"] = list(dict.fromkeys(
            list(c.get("forbidden_phrases") or []) + sorted(masked) + ["球员实名"]))
        _set_degraded(c, "identity_masking:无球人身份被遮蔽,点名改为角色/轨迹标识(%s)" % ",".join(sorted(hit)))


def _ablate_assumption_perturbation(g, ab):
    """§8 行5:扩大速度/反应范围至区间重叠 → "稳定开放"改为"无法可靠判断"。

    不应发生:保留最佳路线标签——扰动后所有匹配 claim 的"稳定开放/稳定关闭/
    最佳路线"短语一律移除;display 只降不升。
    """
    spec_id = ab.get("spec_id")
    ranges = ab.get("scenario_ranges") or PERTURB_RANGES_DEFAULT
    target = ("assumption:%s" % spec_id) if spec_id else None
    for c in g["claims"]:
        if c["status"] == "withdrawn" or c.get("kind") != "scenario":
            continue
        assumptions = c.get("assumptions") or []
        if target is not None and target not in assumptions:
            continue
        c["assumption_perturbed"] = {
            "spec_id": spec_id, "scenario_ranges": copy.deepcopy(ranges),
            "rule": "区间扩至重叠后结论不再稳定(§8)",
        }
        c["best_route_declared"] = False
        c["allowed_phrases"] = [
            p for p in (c.get("allowed_phrases") or [])
            if not any(bad in p for bad in ("稳定开放", "稳定关闭", "最佳路线", "最佳传球"))]
        if c.get("verdict") in ("robust_open", "robust_closed"):
            # robust 结论在扰动区间下不再成立 → 降为"无法可靠判断"
            c["verdict"] = "indeterminate"
            c["allowed_phrases"] = ["在扰动后的假设区间内,各情景结论不再一致",
                                    "无法可靠判断这一秒窗口是否打开"]
            c["forbidden_phrases"] = list(dict.fromkeys(
                list(c.get("forbidden_phrases") or [])
                + ["稳定开放", "稳定关闭", "最佳路线", "最佳传球"]))
            _set_degraded(c, "assumption_perturbation:假设区间扩大至重叠,robust 结论撤回为不可靠判断")
        else:
            # 本就 indeterminate:确保禁词齐全,不升级、不改判断
            c["forbidden_phrases"] = list(dict.fromkeys(
                list(c.get("forbidden_phrases") or [])
                + ["稳定开放", "稳定关闭", "最佳路线", "最佳传球"]))


def _ablate_official_join_ambiguity(g, ab):
    """§8 行6:两条同样可配的 packet 记录 → 官方层关闭、候选入 quarantine。

    不应发生:任选第一条显示——歧义 join 上的 official claim 全部撤回,
    quarantine.promoted 恒 None。ab["join_key"] 给定时只关闭绑定该 join 的
    official claim(其他 occurrence 的无歧义官方事实不受牵连);缺省=全局关闭。
    无 join 信息的 official claim 无法自证不受歧义影响,一并撤回(不猜)。
    """
    packets = sorted(set(ab.get("packet_ids") or []))
    join_key = ab.get("join_key")

    def _in_ambiguous_join(claim):
        if join_key is None:
            return True
        keys = [r.get("join_key") for r in (claim.get("evidence_refs") or [])]
        if not any(keys):
            return True   # 无 join 信息:无法自证无歧义,保守撤回
        return join_key in keys

    official_ids = []
    for c in g["claims"]:
        if c["status"] == "withdrawn" or c.get("kind") != "official":
            continue
        if not _in_ambiguous_join(c):
            continue
        _set_withdrawn(c, "official_join_ambiguity:官方 join 歧义,官方层关闭(§8)")
        official_ids.append(c["claim_id"])
    if packets or official_ids:
        q = g.setdefault("quarantine", [])
        qid = "quarantine-official-join-v1" + ("-%s" % join_key if join_key else "")
        if not any(e.get("quarantine_id") == qid for e in q):
            q.append({
                "quarantine_id": qid,
                "reason": "official_join_ambiguity:存在 >=2 条同样可配的官方 packet 记录,"
                          "官方层关闭,候选全部入隔离,不任选(§8)",
                "packet_ids": packets,
                "join_key": join_key,
                "related_claim_ids": official_ids,
                "promoted": None,
            })
    layer = g.setdefault("official_layer", {})
    layer["enabled"] = False
    if packets or official_ids:
        layer["state"] = "quarantined"
        layer["reason"] = "官方 join 歧义:官方层关闭,候选入 quarantine 待消歧"


_ABLATION_FNS = {
    "future_isolation": _ablate_future_isolation,
    "corridor_evidence_removal": _ablate_corridor_evidence_removal,
    "geometry_invalidation": _ablate_geometry_invalidation,
    "identity_masking": _ablate_identity_masking,
    "assumption_perturbation": _ablate_assumption_perturbation,
    "official_join_ambiguity": _ablate_official_join_ambiguity,
}

_ABLATION_DESCRIPTIONS = {
    "future_isolation": "把 T0 后实际结果由命中换成投失(§8 行1)",
    "corridor_evidence_removal": "移除关键防守人的可靠位置/速度证据(§8 行2)",
    "geometry_invalidation": "在 cut 后让几何 H 失效(§8 行3)",
    "identity_masking": "隐去无球人身份:接球目标与防守集合点名遮蔽(§8 行4)",
    "assumption_perturbation": "扩大速度/反应假设区间至重叠(§8 行5)",
    "official_join_ambiguity": "制造两条同样可配的官方 packet 记录(§8 行6)",
}


def withdraw(graph, ablation):
    """对 graph 应用一次 ablation,返回新 graph。

    纯函数:深拷贝、不改入参;同 (graph, ablation) 输入输出逐字节一致;
    重复应用同一 ablation 到达同一 fixpoint(幂等)。
    """
    ab = dict(ablation or {})
    ab_type = ab.get("type")
    if ab_type not in _ABLATION_FNS:
        raise ValueError("未知 ablation 类型: %r(可用: %s)" % (ab_type, ", ".join(ABLATION_TYPES)))
    g2 = copy.deepcopy(graph)
    _ABLATION_FNS[ab_type](g2, ab)
    return g2


# ---------------------------------------------------------------------------
# §8 必须发生/不应发生 核验
# ---------------------------------------------------------------------------

def _seq(g):
    return [(c["claim_id"], c["status"], c["display_policy"]) for c in g["claims"]]


def _active_ids(g):
    return sorted(c["claim_id"] for c in g["claims"] if c["status"] == "active")


def _claim_map(g):
    return {c["claim_id"]: c for c in g["claims"]}


def _check(ok, kind, text, note=""):
    return {"check": text, "kind": kind, "pass": bool(ok), "note": note}


def _checks_future_isolation(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    stable = [(cid, c["status"], c["display_policy"]) for cid, c in bmap.items()
              if not any(r.get("type") == "outcome" or r.get("post_t0") is True
                         for r in (c.get("evidence_refs") or []))]
    stable2 = [(cid, amap[cid]["status"], amap[cid]["display_policy"]) for cid, _, _ in stable]
    checks.append(_check(stable == stable2, "must",
                         "必须发生:T0 候选与排序等价(非 outcome claim 的序列与状态不变)",
                         "%d/%d 条 claim 不变" % (len(stable), len(bmap))))
    bad = [cid for cid, c in amap.items()
           if c["status"] == "active" and any(r.get("type") == "outcome" or r.get("post_t0") is True
                                              for r in (c.get("evidence_refs") or []))]
    checks.append(_check(not bad, "must_not",
                         "不应发生:任何 active claim 携带 T0 后结果证据(因结果改写'当时最佳')",
                         "违规=%s" % (bad or "无")))

    return checks

def _checks_corridor_evidence_removal(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    removed = set(ab.get("defender_track_ids") or [])
    if not removed:
        for c in baseline["claims"]:
            removed |= _defender_ids(c)
    targets = [c["claim_id"] for c in baseline["claims"]
               if (_defender_ids(c) & removed)
               or (c.get("kind") == "scenario"
                   and set(c.get("dependency_claim_ids") or [])
                   & {d["claim_id"] for d in baseline["claims"] if _defender_ids(d) & removed})]
    ok = all(amap[cid]["status"] == "withdrawn" for cid in targets) if targets else True
    checks.append(_check(ok, "must", "必须发生:截线/防守依赖 claim 降为 withdrawn",
                         "撤回=%s" % (withdrawn or "无")))
    leak = [c["claim_id"] for c in g2["claims"] if c["status"] == "active"
            and any("来不及" in p for p in (c.get("allowed_phrases") or []))]
    checks.append(_check(not leak, "must_not", "不应发生:仍可播'防守来不及'类断言",
                         "残留=%s" % (leak or "无")))

    return checks

def _is_geometry_claim(claim):
    return bool(claim.get("assumptions")) or any(
        ref.get("type") in ("corridor", "geometry")
        for ref in (claim.get("evidence_refs") or []))


def _geometry_claims_after(claims, cut):
    return [claim for claim in claims
            if _is_geometry_claim(claim)
            and (claim.get("as_of") or {}).get("source_t_s", 0) >= cut - _EPS]


def _geometry_claims_before(claims, cut):
    return [claim for claim in claims
            if _is_geometry_claim(claim)
            and (claim.get("as_of") or {}).get("source_t_s", 0) < cut - _EPS]


def _geometry_leaks(claims, cut):
    return [claim["claim_id"] for claim in claims
            if claim["status"] == "active"
            and (claim.get("as_of") or {}).get("source_t_s", 0) >= cut - _EPS
            and any(ref.get("type") in ("corridor", "geometry")
                    for ref in (claim.get("evidence_refs") or []))]


def _checks_geometry_invalidation(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    cut = float(ab["cut_at_s"])
    post = [claim["claim_id"] for claim in _geometry_claims_after(baseline["claims"], cut)]
    ok = all(amap[cid]["status"] == "withdrawn" for cid in post) if post else True
    checks.append(_check(ok, "must", "必须发生:cut 后米制走廊与时间比较关闭(几何依赖 claim withdrawn)",
                         "撤回=%s" % (withdrawn or "无")))
    pre = _geometry_claims_before(baseline["claims"], cut)
    if pre:
        ok2 = all(amap[c["claim_id"]]["status"] == c["status"] for c in pre)
        checks.append(_check(ok2, "must", "必须发生:cut 之前的 claim 不受影响",
                             "cut 前 geometry claim=%d 条" % len(pre)))
    leak = _geometry_leaks(g2["claims"], cut)
    checks.append(_check(not leak, "must_not", "不应发生:跨 cut 沿用旧坐标(cut 后 active claim 携带走廊证据)",
                         "违规=%s" % (leak or "无")))

    return checks

def _checks_identity_masking(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    masked = set(ab.get("mask_track_ids") or [])
    targets = [c for c in baseline["claims"] if _actor_ids(c) & masked
               and c["status"] != "withdrawn"]
    ok = all(amap[c["claim_id"]]["status"] == "degraded" for c in targets) if targets else True
    checks.append(_check(ok, "must", "必须发生:点名 claim 改为角色/轨迹标识(degraded,不猜不撤)",
                         "降级=%s" % (degraded or "无")))
    leak = [c["claim_id"] for c in g2["claims"] if c["status"] in ("active", "degraded")
            and any(tid in p for tid in masked for p in (c.get("allowed_phrases") or []))]
    checks.append(_check(not leak, "must_not", "不应发生:措辞/图层继续点名 masked 球员",
                         "残留=%s" % (leak or "无")))
    forb_ok = all(set(masked) <= set(amap[c["claim_id"]].get("forbidden_phrases") or [])
                  for c in targets)
    checks.append(_check(forb_ok, "must_not", "不应发生:猜球员名(masked id 已入 forbidden_phrases)",
                         "已钉死 %d 个 id" % len(masked)))

    return checks

def _matches_assumption(claim, target):
    return (claim.get("kind") == "scenario"
            and (target is None or target in (claim.get("assumptions") or [])))


def _robust_assumption_ids(claims, target):
    return [claim["claim_id"] for claim in claims
            if _matches_assumption(claim, target)
            and claim.get("verdict") in ("robust_open", "robust_closed")]


def _assumption_leaks(claims):
    return [claim["claim_id"] for claim in claims
            if claim["status"] in ("active", "degraded")
            and any(bad in phrase for phrase in (claim.get("allowed_phrases") or [])
                    for bad in ("稳定开放", "最佳路线", "最佳传球"))]


def _assumption_display_upgrades(claims, amap, target):
    return [claim["claim_id"] for claim in claims
            if _matches_assumption(claim, target)
            and claim["display_policy"] != "show"
            and amap[claim["claim_id"]]["display_policy"] == "show"]


def _checks_assumption_perturbation(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    target = ("assumption:%s" % ab.get("spec_id")) if ab.get("spec_id") else None
    robust = _robust_assumption_ids(baseline["claims"], target)
    ok = all(amap[cid]["status"] == "degraded"
             and any("无法可靠判断" in p for p in (amap[cid].get("allowed_phrases") or []))
             for cid in robust) if robust else True
    checks.append(_check(ok, "must", "必须发生:'稳定开放/稳定关闭'改为'无法可靠判断'(robust→degraded)",
                         "robust 命中=%s" % (robust or "无(基线本就无 robust 结论)")))
    leak = _assumption_leaks(g2["claims"])
    checks.append(_check(not leak, "must_not", "不应发生:保留'最佳路线/稳定开放'标签",
                         "残留=%s" % (leak or "无")))
    up = _assumption_display_upgrades(baseline["claims"], amap, target)
    checks.append(_check(not up, "must_not", "不应发生:扰动后 display 升级为 show",
                         "违规=%s" % (up or "无")))

    return checks

def _checks_official_join_ambiguity(baseline, g2, ab, bmap, amap, withdrawn, degraded):
    checks = []
    off = [c["claim_id"] for c in baseline["claims"] if c.get("kind") == "official"]
    ok = all(amap[cid]["status"] == "withdrawn" for cid in off) if off else True
    checks.append(_check(ok, "must", "必须发生:全部 official claim 撤回(官方层关闭)",
                         "official=%s" % (off or "无(本期官方层恒空)")))
    q = g2.get("quarantine") or []
    pkts = set(ab.get("packet_ids") or [])
    qhit = [e for e in q if pkts <= set(e.get("packet_ids") or [])] if pkts else q
    checks.append(_check(bool(qhit) or not pkts, "must",
                         "必须发生:歧义候选入 quarantine", "quarantine=%d 条" % len(q)))
    checks.append(_check(not g2["official_layer"]["enabled"], "must",
                         "必须发生:official_layer.enabled=False"))
    any_official_active = any(c["status"] == "active" and c.get("kind") == "official"
                              for c in g2["claims"])
    promoted = any(e.get("promoted") is not None for e in q)
    checks.append(_check(not any_official_active and not promoted, "must_not",
                         "不应发生:任选第一条歧义记录显示(promoted 恒 None)"))
    return checks

def _checks_for(baseline, g2, ab):
    t = ab["type"]
    bmap, amap = _claim_map(baseline), _claim_map(g2)
    changed = [cid for cid in bmap
               if (bmap[cid]["status"], bmap[cid]["display_policy"])
               != (amap[cid]["status"], amap[cid]["display_policy"])]
    withdrawn = sorted(cid for cid in changed if amap[cid]["status"] == "withdrawn")
    degraded = sorted(cid for cid in changed if amap[cid]["status"] == "degraded")
    handlers = {
        "future_isolation": _checks_future_isolation,
        "corridor_evidence_removal": _checks_corridor_evidence_removal,
        "geometry_invalidation": _checks_geometry_invalidation,
        "identity_masking": _checks_identity_masking,
        "assumption_perturbation": _checks_assumption_perturbation,
        "official_join_ambiguity": _checks_official_join_ambiguity,
    }
    handler = handlers.get(t)
    checks = handler(baseline, g2, ab, bmap, amap, withdrawn, degraded) if handler else []
    return checks, withdrawn, degraded

def run_ablation(baseline, ablation):
    """应用一次 ablation 并产出 §8 核验条目。返回 (new_graph, entry)。"""
    ab = dict(ablation)
    t = ab.get("type")
    if t not in _ABLATION_FNS:
        raise ValueError("未知 ablation 类型: %r" % (t,))
    g2 = withdraw(baseline, ab)
    checks, withdrawn, degraded = _checks_for(baseline, g2, ab)
    entry = {
        "ablation_id": t,
        "type": t,
        "description": ab.get("note") or _ABLATION_DESCRIPTIONS[t],
        "spec_ref": _ABLATION_DESCRIPTIONS[t],
        "params": {k: v for k, v in ab.items() if k not in ("type", "note")},
        "withdrawn_claim_ids": withdrawn,
        "degraded_claim_ids": degraded,
        "remaining_active_claims": _active_ids(g2),
        "checks": checks,
        "result": "PASS" if all(c["pass"] for c in checks) else "FAIL",
        "graph_sha256_after": sha256_obj(g2),
    }
    return g2, entry


# ---------------------------------------------------------------------------
# 冻结回合:默认六类 ablation 参数(全部确定性,可重放)
# ---------------------------------------------------------------------------

def default_ablations(graph):
    scen = next((c for c in graph["claims"] if c["kind"] == "scenario"), None)
    scen_t0 = (scen["as_of"] or {}).get("source_t_s") if scen else None
    defenders = list((scen or {}).get("actors", {}).get("defenders") or [])
    receiver = (scen or {}).get("actors", {}).get("receiver")
    masked = ([receiver] if receiver else []) + defenders
    all_t0 = sorted((c.get("as_of") or {}).get("source_t_s") or 0
                    for c in graph["claims"])
    earliest = min([t for t in all_t0 if t] or [0])
    cut = round((earliest + scen_t0) / 2.0, 3) if scen_t0 else 0.0
    return [
        {"type": "future_isolation", "post_t0_outcome": "missed", "t0_s": scen_t0,
         "note": "把 T0 后实际结果由命中换成投失(§8 行1)"},
        {"type": "corridor_evidence_removal", "defender_track_ids": defenders,
         "note": "移除走廊防守集合证据(§8 行2)"},
        {"type": "geometry_invalidation", "cut_at_s": cut,
         "note": "在 cut(t=%.3fs,首 T0 与情景 T0 中点)后让几何 H 失效(§8 行3)" % cut},
        {"type": "identity_masking", "mask_track_ids": masked,
         "note": "隐去无球人身份:接球目标+防守集合(§8 行4)"},
        {"type": "assumption_perturbation", "spec_id": "pixel-broadcast-v1",
         "scenario_ranges": copy.deepcopy(PERTURB_RANGES_DEFAULT),
         "note": "扩大速度/反应假设区间至重叠(§8 行5)"},
        {"type": "official_join_ambiguity", "packet_ids": ["pkt-A", "pkt-B"],
         "join_key": "occ-primary",
         "note": "制造两条同样可配的官方 packet 记录(§8 行6)"},
    ]


def run_all_ablations(graph, ablations=None):
    """跑全部六类撤回测试,产出 withdrawal_report(dict)。纯函数(不改入参)。"""
    ablations = ablations if ablations is not None else default_ablations(graph)
    started = _utcnow_iso()
    t_start = datetime.datetime.now(datetime.timezone.utc)
    baseline_sha = sha256_obj(graph)
    entries = []
    idem_pass, purity_pass = True, True
    for ab in ablations:
        g2, entry = run_ablation(graph, ab)
        # 幂等:对结果再应用一次同 ablation → 逐字节一致
        g3 = withdraw(g2, ab)
        if canonical_json(g3) != canonical_json(g2):
            idem_pass = False
            entry["result"] = "FAIL"
        # 纯度:withdraw 不改入参
        if sha256_obj(graph) != baseline_sha:
            purity_pass = False
        entries.append(entry)
    duration = (datetime.datetime.now(datetime.timezone.utc) - t_start).total_seconds()
    by_kind, by_status = {}, {}
    for c in graph["claims"]:
        by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
        by_status[c["status"]] = by_status.get(c["status"], 0) + 1
    report = {
        "schema": REPORT_SCHEMA,
        "producer": "claims/claim_graph.py %s" % ALGORITHM_VERSION,
        "algorithm_version": ALGORITHM_VERSION,
        "git_commit": _git_commit(),   # 14.3 Done 定义:commit 溯源在一次性证据产物
        "episode_ref": copy.deepcopy(graph.get("episode_ref") or {}),
        "source_bundle": copy.deepcopy(graph.get("source_bundle") or {}),
        "baseline": {
            "claim_graph_sha256": baseline_sha,
            "claim_count": len(graph["claims"]),
            "active_count": by_status.get("active", 0),
            "by_kind": by_kind,
            "official_claim_count": sum(1 for c in graph["claims"] if c["kind"] == "official"),
        },
        "ablations": entries,
        "idempotence": {"checked": True, "pass": idem_pass},
        "purity": {"checked": True, "pass": purity_pass},
        "result": "PASS" if (all(e["result"] == "PASS" for e in entries)
                             and idem_pass and purity_pass) else "FAIL",
        "started_utc": started,
        "finished_utc": _utcnow_iso(),
        "duration_s": round(duration, 3),
    }
    return report


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cmd_episode(args):
    bundle = _load_json(args.bundle)
    graph = build_graph(bundle)
    dump_json(args.out_claims, graph)
    report = run_all_ablations(graph)
    dump_json(args.out_report, report)
    s = graph["summary"]
    print("[claims] %d 条(kind=%s)" % (s["claim_count"], json.dumps(s["by_kind"], sort_keys=True)))
    for e in report["ablations"]:
        print("[ablation] %-26s → %-4s 撤回=%d 降级=%d 剩余active=%d"
              % (e["ablation_id"], e["result"], len(e["withdrawn_claim_ids"]),
                 len(e["degraded_claim_ids"]), len(e["remaining_active_claims"])))
    print("idempotence=%s purity=%s" % (report["idempotence"]["pass"], report["purity"]["pass"]))
    print("written: %s" % args.out_claims)
    print("written: %s" % args.out_report)
    return 0 if report["result"] == "PASS" else 1


def cmd_build(args):
    bundle = _load_json(args.bundle)
    graph = build_graph(bundle)
    dump_json(args.out, graph)
    print("[claims] %d 条 → %s" % (graph["summary"]["claim_count"], args.out))
    return 0


def cmd_withdraw(args):
    graph = _load_json(args.graph)
    ab = _load_json(args.ablation_file) if args.ablation_file else json.loads(args.ablation)
    g2 = withdraw(graph, ab)
    payload = {"ablation": ab, "graph_after": g2}
    out = args.out or (str(args.graph).rsplit(".", 1)[0] + ".after_ablation.json")
    dump_json(out, payload)
    changed = [(c["claim_id"], c["status"]) for c in g2["claims"]
               if (c["claim_id"], c["status"]) not in
               {(b["claim_id"], b["status"]) for b in graph["claims"]}]
    print("[ablation] %s → 变更 %d 条 claim 状态" % (ab.get("type"), len(changed)))
    for cid, st in changed:
        print("  %s → %s" % (cid, st))
    print("written: %s" % out)
    return 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Claim Graph / 六类撤回引擎(方案 §7/§8,T4)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ep = sub.add_parser("episode", help="冻结回合:5 envelope 全编织 + 六类撤回测试")
    p_ep.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    p_ep.add_argument("--out-claims", default=str(DEFAULT_CLAIMS_OUT))
    p_ep.add_argument("--out-report", default=str(DEFAULT_REPORT_OUT))

    p_b = sub.add_parser("build", help="从 window_race bundle 构建 claim graph(打印/写盘)")
    p_b.add_argument("--bundle", default=str(DEFAULT_BUNDLE))
    p_b.add_argument("--out", default=str(DEFAULT_CLAIMS_OUT))

    p_w = sub.add_parser("withdraw", help="对 graph 应用一次 ablation(纯函数)")
    p_w.add_argument("--graph", required=True)
    p_w.add_argument("--ablation", help='ablation JSON,如 {"type":"corridor_evidence_removal"}')
    p_w.add_argument("--ablation-file", help="或从 JSON 文件读 ablation")
    p_w.add_argument("--out", default=None)

    args = ap.parse_args(argv)
    if args.cmd == "episode":
        return cmd_episode(args)
    if args.cmd == "build":
        return cmd_build(args)
    return cmd_withdraw(args)


if __name__ == "__main__":
    sys.exit(main())
