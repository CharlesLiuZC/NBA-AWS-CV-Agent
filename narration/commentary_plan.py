# -*- coding: utf-8 -*-
"""CommentaryPlan 生成器 — T6 接线(七步实施顺序令第②步:ClaimGate 接字幕/视觉/音频)。

消费(全部只读,不改其内部):
  - claims/claim_graph.json                      (T4 Claim Ledger,唯一 claim 事实源)
  - artifacts/gold/episode_houdal_0201/visual_spec.json (T5 画面编译产物,occurrence 对齐基准)
  - agent/commentator/hero/{templates,variants,gatekeeper} (T6 素材:固定句/变体库/数字守门 v2)

产出: CommentaryPlan(23s 完整解说计划,方案 §9.2 逐段解说职责 + §7.3 Narrative Budget
"一结论、两证据、一限定")。每行 plan 记录:
  {plan_id, occurrence_id, claim_id, text, qualification, start_s, end_s,
   numbers[], status} + 溯源字段(discourse/source/layer_refs/budget_role)。

门控(ClaimGate,违反任何一条 → gates.state=FAIL,CLI exit 1):
  ① display_policy=hide 或 status=withdrawn 的 claim → 零解说句(与非 active 同);
  ② forbidden_phrases 全局禁(text/qualification 全字段零命中);
  ③ 数字守门: 复用 T6 gatekeeper.gate_numbers_v2 做终检;白名单=claim.allowed_phrases
     中出现的数字(dispatch 契约:仅允许出现在 claim 里的数字,空=无数字);
  ④ 同 occurrence 正文 ≤2 行(与 visual_spec caption 门一致);
  ⑤ occurrence 对齐: 每句 claim_id ∈ 该段 layers 的 claim_id 集合,
     start_s/end_s ⊆ 该段 presentation_t_range(与 visual_spec 逐段一致);
  ⑥ 零概率数字/伪精确时间;calibrated_probability 恒 null;
  ⑦ indeterminate: 解说必含"无法可靠判断"(§9.2 不确定版模板措辞)。

text 选取(确定性): claim.allowed_phrases(逐字)+ T6 变体库(verdict→variants[0],
经 render_hero_lines 渲染管线取得,与 T6 语料逐字一致)+ T6 固定句(opener/resume);
无匹配 → 安全模板"此处显示【派生结论】，证据见抽屉。"

纪律: 纯函数+CLI;输出逐字节确定(无时间戳,键序固定),同输入重放 hash 一致;
不写 WorldState(唯一 writer 仍是 world_model/state_builder.py);不读 tracks/CSV/API。
跑法:
  python narration/commentary_plan.py build    [--claims P] [--visual-spec P] [--out P]
  python narration/commentary_plan.py validate --plan P [--claims P] [--visual-spec P]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.commentator.hero import gatekeeper as _gatekeeper   # noqa: E402
from agent.commentator.hero import templates as _t6_templates  # noqa: E402

DEFAULT_CLAIMS = ROOT / "claims" / "claim_graph.json"
DEFAULT_SPEC = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "visual_spec.json"
DEFAULT_OUT = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "commentary_plan.json"

SCHEMA = "commentary_plan/v1"
ALGORITHM_VERSION = "commentary-plan-v1"
PRESENTATION_DURATION_S = 23.0
MAX_BODY_LINES_PER_OCC = 2   # 与 visual_spec V8 caption 门同值(两行正文)

# 安全模板: 无匹配时的降级句(dispatch 契约原文;构造性无数字/无 forbidden)
SAFE_TEXT = "此处显示【派生结论】，证据见抽屉。"
# indeterminate 必带限定(方案 §9.2 不确定版模板措辞)
QUAL_INDETERMINATE = "无法可靠判断这一秒窗口是否打开"

_NUM_PAT = re.compile(r"\d+(?:\.\d+)?")
_RE_PSEUDO_PRECISION = re.compile(r"\d+\.\d+\s*s\b")   # 0.37s 类伪精确时间
_RE_PROBABILITY = re.compile(r"\d+(\.\d+)?\s*%")

# 句位表(§9.2 逐段解说职责;presentation 键对齐 visual_spec 的 4 段):
#   (presentation, duty, budget_role, 时间窗(presentation 秒), discourse)
#   - opener             0-3s   play   建立真实比赛,不读指标(§9.2 行1)
#   - verdict            3-10s  freeze 结论=三值 verdict 之一(含 3-5s "停一下"框架,
#                                  §9.2 行2/3 合并为一句,满足两行正文门)
#   - stability_evidence 10-14s freeze 本组假设扰动下的稳定性,不报伪精确概率(§9.2 行4)
#   - restated_evidence  14-18s rewind P0 只复述该 claim 的一条可回源证据(§9.2 行5)
#   - resume             18-22s resume "这是当时可行性的解释,结果由比赛完成"(§9.2 行6)
#   22-23s end card: 无需继续说话(不入句位表)
DUTIES = (
    ("play",   "opener",             "framing",    (0.3, 2.9),  "O"),
    ("freeze", "verdict",            "conclusion", (3.0, 9.8),  None),  # discourse 按 claim kind
    ("freeze", "stability_evidence", "evidence",   (10.0, 14.0), None),
    ("rewind", "restated_evidence",  "evidence",   (14.2, 17.8), "O"),
    ("resume", "resume",             "close",      (18.2, 21.8), "O"),
)

_TPL_POSSENSOR = "tpl.obs.possessor.v1"
_TPL_DEFENSE = "tpl.obs.defense_set.v1"


# ── 小工具(全部确定性) ──────────────────────────────────────────────────────

def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _load_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _norm_num(v: float):
    """3303.89 → 3303.89;419.0 → 419(可读性,守门器比较用 float 语义不受影响)。"""
    return int(v) if float(v).is_integer() else round(float(v), 2)


def text_numbers(text: str) -> list:
    """句中出现的全部数字(含 T0 的 0),归一并升序。"""
    return sorted({_norm_num(float(m.group(0))) for m in _NUM_PAT.finditer(text)})


def claim_phrase_numbers(claim: dict) -> set:
    """claim 数字白名单 = allowed_phrases 中出现的全部数字(dispatch 契约)。

    只取 allowed_phrases(可说出的话术),不取 corridor_margin_s/frame_id 等
    内部数值——它们不在白名单里,出现在解说中即被守门器拦截(伪精确时间防线)。
    """
    nums = set()
    for p in claim.get("allowed_phrases") or []:
        for m in _NUM_PAT.finditer(p):
            nums.add(round(float(m.group(0)), 2))
    return nums


def gate_line_v2(text: str, allowed_numbers) -> "object":
    """T6 数字守门 v2 终检(复用 agent/commentator/hero/gatekeeper,不改其内部)。

    守门器白名单经 evidence 代理注入: clock_s 槽装载 claim.allowed_phrases 数字
    (本层契约白名单),仅作回链校验载体;v2 全链(违禁措辞/节次/比分归因/run/
    数字白名单)照常执行。
    """
    proxy = {"evidence": {"clock_s": sorted(allowed_numbers)}}
    return _gatekeeper.gate_numbers_v2(text, proxy)


def forbidden_union(graph: dict) -> list:
    phrases = set()
    for c in graph.get("claims") or []:
        phrases.update(c.get("forbidden_phrases") or [])
    return sorted(phrases)


def _t6_static_texts(verdict: str) -> dict:
    """只读调用 T6 渲染管线,取固定句与 verdict 主句(与 T6 语料逐字一致)。

    - opener: render_hero_lines 第 1 句(任意 verdict 同文);
    - resume: robust 渲染的第 3 句(§9.2 18-22s 收束句;meta 句不含窗口结论,
      对全部 verdict 通用,T6 仅在 robust 分支携带该句,此处按同一管线取字面);
    - verdict_texts: 各 verdict 的 variants[0] 主句(经 render 走 format 填槽)。
    """
    base = {"claim_id": "_t6", "slots": {}, "identity_confident": False}
    opener = None
    verdict_texts = {}
    for v in ("robust_open", "robust_closed", "indeterminate", "insufficient"):
        lines = _t6_templates.render_hero_lines(dict(base, verdict=v), style_idx=0)
        if opener is None:
            opener = lines[0].text
        verdict_texts[v] = lines[1].text if len(lines) > 1 else None
    robust = _t6_templates.render_hero_lines(dict(base, verdict="robust_open"), style_idx=0)
    resume = robust[2].text if len(robust) > 2 else None
    return {"opener": opener, "resume": resume, "verdict_texts": verdict_texts}


# ── 角色定位(从 graph+spec 推导,不硬编码 claim_id) ─────────────────────────

def _find_by_tpl(graph, tpl_prefix, scope_ids):
    for c in graph["claims"]:
        if c["claim_id"] in scope_ids and str(c.get("text_template_id") or "").startswith(tpl_prefix):
            return c["claim_id"]
    return None


def _occ_claim_ids(occ: dict) -> list:
    """该 occurrence 的 layer claim 序列(按 layer 顺序去重)。"""
    ids = []
    for l in occ.get("layers") or []:
        cid = l.get("claim_id")
        if cid and cid not in ids:
            ids.append(cid)
    return ids


def _caption_claim_ids(occ: dict) -> list:
    ids = []
    for l in occ.get("layers") or []:
        if l.get("type") == "caption" and l.get("claim_id") not in ids:
            ids.append(l["claim_id"])
    return ids


def _layer_refs(occ: dict, claim_id: str) -> list:
    return [l["layer_id"] for l in occ.get("layers") or [] if l.get("claim_id") == claim_id]


# ── 门控可用性 ──────────────────────────────────────────────────────────────

def _speakable(claim: dict) -> bool:
    """① 门控:hide/withdrawn/非 active-degraded → 不可解说(零句)。"""
    if not claim:
        return False
    if claim.get("display_policy") == "hide":
        return False
    if claim.get("status") not in ("active", "degraded"):
        return False
    return True


def _select_text(duty: str, claim: dict, t6: dict):
    """text 选取: allowed_phrases 逐字 > T6 变体/固定句 > 安全模板。

    返回 (text, source);确定性:变体恒取 variants[0](标准版/首选项)。
    """
    if duty == "opener":
        return (t6["opener"], "t6.templates.opener") if t6["opener"] else (SAFE_TEXT, "safe_template")
    if duty == "resume":
        return (t6["resume"], "t6.templates.resume(§9.2 18-22s)") if t6["resume"] else (SAFE_TEXT, "safe_template")
    if duty == "verdict":
        v = claim.get("verdict")
        txt = t6["verdict_texts"].get(v)
        if txt:
            return txt, "t6.variants[%s][0]" % v
        return SAFE_TEXT, "safe_template"
    # evidence 类句位: claim allowed_phrases 逐字(与 visual_spec caption 同源)
    phrases = claim.get("allowed_phrases") or []
    if phrases:
        return phrases[0], "claim.allowed_phrases[0]"
    return SAFE_TEXT, "safe_template"


def _qualification(claim: dict):
    """必要限定: scenario claim 必带假设组限定;indeterminate 追加"无法可靠判断"。"""
    if not claim or claim.get("kind") != "scenario":
        return None
    spec_id = claim.get("assumption_spec_id") or "unknown-spec"
    q = "限定:仅在假设组 %s 的区间内成立" % spec_id
    if claim.get("verdict") == "indeterminate":
        q = q + ";" + QUAL_INDETERMINATE
    return q


def _discourse(claim: dict) -> str:
    """话语纪律(§2.1): observed=O / scenario=S / official=F / derived=D。"""
    return {"observed": "O", "scenario": "S", "official": "F", "derived": "D"}.get(
        claim.get("kind"), "D")


# ── 主构建(纯函数) ─────────────────────────────────────────────────────────

def _plan_context(graph, spec):
    claims_by_id = {claim["claim_id"]: claim for claim in graph.get("claims") or []}
    occurrences = spec.get("occurrences") or []
    occ_by_pres = {occ.get("presentation"): occ for occ in occurrences}
    primary_id = (spec.get("primary_claim") or {}).get("claim_id")
    scope_ids = set(((spec.get("end_card") or {}).get("claim_trace") or {}).get("scope_claim_ids") or [])
    possessor_id = _find_by_tpl(graph, _TPL_POSSENSOR, scope_ids)
    defense_id = _find_by_tpl(graph, _TPL_DEFENSE, scope_ids)
    scenario_id = primary_id if primary_id in claims_by_id else None
    t6 = _t6_static_texts((claims_by_id.get(scenario_id) or {}).get("verdict"))
    return claims_by_id, occ_by_pres, scope_ids, possessor_id, defense_id, scenario_id, t6


def _duty_claim_candidates(context, pres, duty):
    claims_by_id, occ_by_pres, scope_ids, possessor_id, defense_id, scenario_id, _ = context
    occurrence = occ_by_pres.get(pres) or {}
    in_occ = _occ_claim_ids(occurrence)
    if duty == "verdict":
        chain = [scenario_id]
    elif duty == "stability_evidence":
        chain = _caption_claim_ids(occurrence) or [scenario_id]
    elif duty == "restated_evidence":
        captions = _caption_claim_ids(occurrence)
        chain = captions + [claim_id for claim_id in (defense_id, possessor_id)
                            if claim_id and claim_id not in captions]
    else:
        chain = [possessor_id] + [claim_id for claim_id in in_occ
                                  if claim_id and claim_id != scenario_id
                                  and claims_by_id.get(claim_id, {}).get("kind") == "observed"]
    return [claim_id for claim_id in chain if claim_id and claim_id in in_occ], occurrence


def _build_plan_lines(graph, spec):
    context = _plan_context(graph, spec)
    claims_by_id, occ_by_pres, _, _, _, _, t6 = context
    lines, gated_drop = [], []
    sequence = 0
    for pres, duty, role, (t0, t1), fixed_disc in DUTIES:
        occurrence = occ_by_pres.get(pres)
        if occurrence is None:
            continue
        candidates, _ = _duty_claim_candidates(context, pres, duty)
        picked = next((claim_id for claim_id in candidates
                       if _speakable(claims_by_id.get(claim_id))), None)
        if picked is None:
            gated_drop.append({"occurrence_id": occurrence.get("occurrence_id"), "duty": duty,
                               "reason": "无可解说 claim(门控①或occurrence对齐⑤筛空)"})
            continue
        claim = claims_by_id[picked]
        text, source = _select_text(duty, claim, t6)
        rng = occurrence.get("presentation_t_range") or [0.0, 0.0]
        sequence += 1
        lines.append({
            "plan_id": "cpl-%03d" % sequence,
            "occurrence_id": occurrence.get("occurrence_id"),
            "presentation": pres,
            "claim_id": picked,
            "text": text,
            "qualification": _qualification(claim),
            "start_s": round(max(t0, float(rng[0])), 2),
            "end_s": round(min(t1, float(rng[1])), 2),
            "numbers": text_numbers(text),
            "status": claim.get("status"),
            "discourse": fixed_disc or _discourse(claim),
            "verdict": claim.get("verdict") if duty == "verdict" else None,
            "source": source,
            "layer_refs": _layer_refs(occurrence, picked),
            "budget_role": role,
        })
    lines.sort(key=lambda line: (line["start_s"], line["plan_id"]))
    return lines, gated_drop, context


def _line_summary(lines):
    by_occ, by_disc, by_status, coverage = {}, {}, {}, {}
    for line in lines:
        by_occ[line["occurrence_id"]] = by_occ.get(line["occurrence_id"], 0) + 1
        by_disc[line["discourse"]] = by_disc.get(line["discourse"], 0) + 1
        by_status[line["status"]] = by_status.get(line["status"], 0) + 1
        coverage[line["claim_id"]] = coverage.get(line["claim_id"], 0) + 1
    return by_occ, by_disc, by_status, coverage


def _gated_claim_ids(graph, scope_ids):
    hide_ids = [claim["claim_id"] for claim in graph["claims"]
                if claim.get("display_policy") == "hide"]
    inactive_ids = [claim["claim_id"] for claim in graph["claims"]
                    if claim.get("status") not in ("active", "degraded")]
    out_of_scope = sorted(
        claim["claim_id"] for claim in graph["claims"]
        if claim["claim_id"] not in scope_ids and _speakable(claim))
    return hide_ids, inactive_ids, out_of_scope


def build_plan(claims_path=DEFAULT_CLAIMS, visual_spec_path=DEFAULT_SPEC) -> dict:
    claims_path, visual_spec_path = Path(claims_path), Path(visual_spec_path)
    graph = _load_json(claims_path)
    spec = _load_json(visual_spec_path)
    lines, gated_drop, context = _build_plan_lines(graph, spec)
    _, _, scope_ids, _, _, _, _ = context
    hide_ids, inactive_ids, out_of_scope = _gated_claim_ids(graph, scope_ids)
    by_occ, by_disc, by_status, coverage = _line_summary(lines)

    claims_sha, spec_sha = _sha256_file(claims_path), _sha256_file(visual_spec_path)
    plan = {
        "schema": SCHEMA,
        "plan_id": "cp-%s" % hashlib.sha256(
            ("%s|%s|%s" % (claims_sha, spec_sha, ALGORITHM_VERSION)).encode("utf-8")).hexdigest()[:16],
        "producer": "narration/commentary_plan.py %s" % ALGORITHM_VERSION,
        "algorithm_version": ALGORITHM_VERSION,
        "episode_ref": spec.get("episode_ref") or graph.get("episode_ref") or {},
        "sources": {
            "claims_path": _rel(claims_path), "claims_sha256": claims_sha,
            "visual_spec_path": _rel(visual_spec_path), "visual_spec_sha256": spec_sha,
            "window_race_path": (graph.get("source_bundle") or {}).get("path"),
            "window_race_sha256": (graph.get("source_bundle") or {}).get("sha256"),
        },
        "primary_claim": spec.get("primary_claim") or {},
        "narrative_budget": {
            "ref": "方案 §7.3:15-25s Hero 只允许一结论、两证据、一限定",
            "by_role": {r: sum(1 for l in lines if l["budget_role"] == r)
                        for r in ("framing", "conclusion", "evidence", "close")},
            "qualification_rule": "scenario claim 句必带限定;indeterminate 追加'无法可靠判断'",
        },
        "timeline": {
            "presentation_duration_s": PRESENTATION_DURATION_S,
            "end_card": {"presentation_t_range": (spec.get("end_card") or {}).get(
                "presentation_t_range") or [22.0, 23.0], "speech": None},
        },
        "lines": lines,
        "summary": {
            "line_count": len(lines),
            "by_occurrence": dict(sorted(by_occ.items())),
            "by_discourse": dict(sorted(by_disc.items())),
            "by_status": dict(sorted(by_status.items())),
            "body_lines_max_per_occurrence": max(by_occ.values()) if by_occ else 0,
            "scope_claim_ids": sorted(scope_ids),
            "narrated_claim_ids": sorted(coverage),
            "claim_coverage": dict(sorted(coverage.items())),
            "silent_end_card": True,
            "calibrated_probability": None,
            "gated": {
                "hide_claim_ids": sorted(hide_ids),
                "inactive_claim_ids": sorted(inactive_ids),
                "out_of_scope_speakable_claim_ids": out_of_scope,
                "dropped_duties": gated_drop,
            },
        },
        "gates": {
            "claimgate_preregistration": {
                "hide_or_withdrawn_zero_lines": "PASS",
                "forbidden_phrases_global": forbidden_union(graph),
                "numbers_gate": "agent/commentator/hero/gatekeeper.gate_numbers_v2(白名单=claim.allowed_phrases 数字)",
                "body_lines_max_per_occurrence": MAX_BODY_LINES_PER_OCC,
                "occurrence_alignment": "claim_id ∈ occurrence layers 且 时间窗 ⊆ presentation_t_range(与 visual_spec 逐段一致)",
                "no_probability_numbers": True,
                "indeterminate_wording": "§9.2 不确定版模板的 T6 工程化变体"
                                         "(=variants[indeterminate][0];与 §9.2 原文差一'的'字,"
                                         "句式骨架/语义一致,以 T6 语料为唯一解说事实源,未改 T6 内部)",
                "deterministic_bytes": "由 tests/test_commentary_plan.py 锁定",
            },
        },
    }
    problems = validate_plan(plan, graph, spec)
    plan["gates"]["claimgate_validate_result"] = {
        "state": "PASS" if not problems else "FAIL",
        "problems": problems,
    }
    return plan


def _rel(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


# ── 校验(ClaimGate 终检,构建时与 validate CLI 共用) ─────────────────────────

def _validate_text_fields(line, forbidden):
    problems = []
    pid = line.get("plan_id", "?")
    for blob_name, blob in (("text", line.get("text") or ""),
                            ("qualification", line.get("qualification") or "")):
        for phrase in forbidden:
            if phrase and phrase in blob:
                problems.append(f"{pid}: forbidden 命中 {phrase!r} in {blob_name}")
        if _RE_PROBABILITY.search(blob):
            problems.append(f"{pid}: {blob_name} 含概率数字: {blob}")
        if _RE_PSEUDO_PRECISION.search(blob):
            problems.append(f"{pid}: {blob_name} 伪精确时间: {blob}")
    return problems


def _validate_claim_fields(line, claim):
    pid, cid = line.get("plan_id", "?"), line.get("claim_id")
    if claim is None:
        return [f"{pid}: 引用未知 claim {cid}"], False
    problems = []
    if claim.get("display_policy") == "hide":
        problems.append(f"{pid}: hide claim {cid} 产生了解说句(门控①)")
    if claim.get("status") == "withdrawn":
        problems.append(f"{pid}: withdrawn claim {cid} 产生了解说句(门控①)")
    if claim.get("status") not in ("active", "degraded"):
        problems.append(f"{pid}: claim {cid} status={claim.get('status')} 不可解说")
    if line.get("status") != claim.get("status"):
        problems.append(f"{pid}: status {line.get('status')} != claim status {claim.get('status')}")
    return problems, True


def _validate_numbers(line, claim):
    problems = []
    pid, text = line.get("plan_id", "?"), line.get("text") or ""
    allowed = claim_phrase_numbers(claim)
    gate = gate_line_v2(text, allowed)
    if not gate.ok:
        problems.append(f"{pid}: 数字守门 v2 拦截: {gate.reason}")
    if text_numbers(text) != list(line.get("numbers") or []):
        problems.append(f"{pid}: numbers 字段与 text 实际数字不一致")
    for number in line.get("numbers") or []:
        if round(float(number), 2) not in allowed:
            problems.append(f"{pid}: 数字 {number} 不在 claim.allowed_phrases 白名单")
    return problems


def _validate_occurrence(line, claim, occurrences):
    pid, cid = line.get("plan_id", "?"), line.get("claim_id")
    occurrence_id = line.get("occurrence_id")
    occurrence = occurrences.get(occurrence_id)
    if occurrence is None:
        return [f"{pid}: occurrence_id {occurrence_id} 不在 visual_spec"], None
    problems = []
    rng = occurrence.get("presentation_t_range") or [0.0, 0.0]
    if not (float(rng[0]) - 1e-9 <= float(line["start_s"])
            and float(line["end_s"]) <= float(rng[1]) + 1e-9
            and line["start_s"] < line["end_s"]):
        problems.append(f"{pid}: 时间窗 [{line['start_s']},{line['end_s']}] 越出 {rng}")
    occurrence_claims = {item.get("claim_id") for item in occurrence.get("layers") or []}
    if cid not in occurrence_claims:
        problems.append(f"{pid}: claim {cid} 不在该 occurrence layers(对齐⑤)")
    return problems, occurrence_id


def _validate_semantics(line, claim):
    pid, text, qualification = line.get("plan_id", "?"), line.get("text") or "", line.get("qualification")
    problems = []
    if claim.get("kind") == "scenario" and claim.get("verdict") == "indeterminate":
        if QUAL_INDETERMINATE not in text and QUAL_INDETERMINATE not in (qualification or ""):
            problems.append(f"{pid}: indeterminate 句缺'无法可靠判断'限定(门控⑦)")
    if claim.get("kind") == "scenario" and not qualification:
        problems.append(f"{pid}: scenario 句缺必要限定(qualification)")
    return problems


def _validate_line(line, claims_by_id, occurrences, forbidden):
    problems = _validate_text_fields(line, forbidden)
    claim = claims_by_id.get(line.get("claim_id"))
    claim_problems, present = _validate_claim_fields(line, claim)
    problems.extend(claim_problems)
    if not present:
        return problems, None
    problems.extend(_validate_numbers(line, claim))
    occurrence_problems, occurrence_id = _validate_occurrence(line, claim, occurrences)
    problems.extend(occurrence_problems)
    if occurrence_id is not None:
        problems.extend(_validate_semantics(line, claim))
    return problems, occurrence_id


def validate_plan(plan: dict, graph: dict, spec: dict) -> list:
    """返回问题清单(空=全过)。①-⑦ 全量复核,不信任构建过程。"""
    problems = []
    claims_by_id = {c["claim_id"]: c for c in graph.get("claims") or []}
    occurrences = {o.get("occurrence_id"): o for o in spec.get("occurrences") or []}
    forbidden = set(forbidden_union(graph))
    per_occ = {}
    for line in plan.get("lines") or []:
        line_problems, occurrence_id = _validate_line(line, claims_by_id, occurrences, forbidden)
        problems.extend(line_problems)
        if occurrence_id is not None:
            per_occ[occurrence_id] = per_occ.get(occurrence_id, 0) + 1
    for occurrence_id, count in sorted(per_occ.items()):
        if count > MAX_BODY_LINES_PER_OCC:
            problems.append(f"{occurrence_id}: 正文 {count} 行 > {MAX_BODY_LINES_PER_OCC}(门控④)")
    end_rng = ((plan.get("timeline") or {}).get("end_card") or {}).get("presentation_t_range") or [22.0, 23.0]
    for line in plan.get("lines") or []:
        if float(line["end_s"]) > float(end_rng[0]) + 1e-9:
            problems.append(f"{line.get('plan_id')}: 越入 end card 静默区")
    if plan.get("summary", {}).get("calibrated_probability") is not None:
        problems.append("calibrated_probability 必须恒 null")
    ids = [line.get("plan_id") for line in plan.get("lines") or []]
    if len(ids) != len(set(ids)):
        problems.append("plan_id 存在冲突")
    return problems


# ── 写盘(逐字节确定)与 CLI ─────────────────────────────────────────────────

def write_plan(plan: dict, out_path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    out_path.write_bytes(text.encode("utf-8"))
    return out_path


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="CommentaryPlan 生成器(T6 接线,ClaimGate 接解说)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_b = sub.add_parser("build", help="消费 claim_graph+visual_spec → commentary_plan.json")
    p_b.add_argument("--claims", default=str(DEFAULT_CLAIMS))
    p_b.add_argument("--visual-spec", default=str(DEFAULT_SPEC))
    p_b.add_argument("--out", default=str(DEFAULT_OUT))
    p_v = sub.add_parser("validate", help="校验已生成的 commentary_plan.json")
    p_v.add_argument("--plan", default=str(DEFAULT_OUT))
    p_v.add_argument("--claims", default=str(DEFAULT_CLAIMS))
    p_v.add_argument("--visual-spec", default=str(DEFAULT_SPEC))
    args = ap.parse_args(argv)

    if args.cmd == "build":
        plan = build_plan(Path(args.claims), Path(args.visual_spec))
        state = plan["gates"]["claimgate_validate_result"]["state"]
        write_plan(plan, Path(args.out))
        s = plan["summary"]
        print("[plan] %s %d 句(by_occ=%s)" % (plan["plan_id"], s["line_count"],
                                              json.dumps(s["by_occurrence"], sort_keys=True)))
        for l in plan["lines"]:
            print("  %s %s[%s,%s] %s %s | %s" % (l["plan_id"], l["occurrence_id"], l["start_s"],
                                                 l["end_s"], l["claim_id"], l["status"], l["text"]))
        g = s["gated"]
        print("[gate] hide=%d inactive=%d out_of_scope=%d dropped=%d" % (
            len(g["hide_claim_ids"]), len(g["inactive_claim_ids"]),
            len(g["out_of_scope_speakable_claim_ids"]), len(g["dropped_duties"])))
        print("[gate] claimgate_validate_result=%s" % state)
        print("written: %s" % args.out)
        return 0 if state == "PASS" else 1

    plan = _load_json(args.plan)
    problems = validate_plan(plan, _load_json(args.claims), _load_json(args.visual_spec))
    print("[validate] %s problems=%d" % (args.plan, len(problems)))
    for p in problems:
        print("  - %s" % p)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
