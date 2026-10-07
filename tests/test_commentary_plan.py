# -*- coding: utf-8 -*-
"""CommentaryPlan 合同测试(T6 接线,ClaimGate 接字幕/视觉/音频;方案 §7.3/§9.2)。

锁死五道门 + 接线合同:
  ① withdrawn/hide claim 零解说句(corridor 撤回联动 + 手工 withdrawn);
  ② 每句有 claim_id 且 claim active/degraded,line.status 跟随 claim;
  ③ forbidden 全局禁 + T6 数字守门 v2 双过(含负对照:无源数字必被拦);
  ④ occurrence 对齐 visual_spec 逐段一致(claim_id ∈ 该段 layers;时间窗 ⊆ 段区间;
     同段正文 ≤2 行);
  ⑤ 重放一致:同输入两次生成逐字节一致,且 ≡ 盘上冻结产物。
另锁:indeterminate 措辞=方案 §9.2 不确定版模板(≡ T6 variants[indeterminate][0]);
Narrative Budget 一结论两证据一限定;end card 静默;安全模板降级路径;T6 固定句接线。
跑法: cd 仓库根 && python -m pytest tests/test_commentary_plan.py -q
"""
import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from narration import commentary_plan as cplan  # noqa: E402
from claims import claim_graph  # noqa: E402
from agent.commentator.hero import templates as t6_templates  # noqa: E402
from agent.commentator.hero import variants as t6_variants  # noqa: E402

GOLD_CLAIMS = ROOT / "claims" / "claim_graph.json"
GOLD_SPEC = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "visual_spec.json"
GOLD_PLAN = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "commentary_plan.json"

# The visual spec and replay plan are generated acceptance evidence.  They
# intentionally stay out of git with the rest of ``artifacts/*`` (see
# ``.gitignore``), so a clean checkout cannot satisfy the replay-only tests.
# Keep the absence explicit: CI reports the tests as skipped instead of
# failing during fixture collection, while local gold runs still execute every
# assertion when both files are present.
pytestmark = pytest.mark.skipif(
    not (GOLD_SPEC.is_file() and GOLD_PLAN.is_file()),
    reason="generated episode visual_spec/commentary_plan artifacts are not present in this checkout",
)


@pytest.fixture(scope="module")
def graph():
    return json.loads(GOLD_CLAIMS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def vspec():
    return json.loads(GOLD_SPEC.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def plan():
    return json.loads(GOLD_PLAN.read_text(encoding="utf-8"))


def _write_graph(tmp_path, g):
    p = tmp_path / "claim_graph.json"
    p.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    return p


# ── ① withdrawn / hide claim 零解说句 ─────────────────────────────────────

def test_withdrawn_claim_zero_lines(tmp_path, graph):
    """门控①:withdrawn claim 不产生任何解说句(corridor 撤回联动 scenario+defense)。"""
    g2 = claim_graph.withdraw(graph, {"type": "corridor_evidence_removal"})
    withdrawn_ids = {c["claim_id"] for c in g2["claims"] if c["status"] == "withdrawn"}
    assert withdrawn_ids, "corridor 撤回应命中 scenario+defense claim"
    plan2 = cplan.build_plan(_write_graph(tmp_path, g2), GOLD_SPEC)
    assert not plan2["gates"]["claimgate_validate_result"]["problems"]
    leaked = [l for l in plan2["lines"] if l["claim_id"] in withdrawn_ids]
    assert not leaked, f"withdrawn claim 泄漏解说句: {leaked}"
    # verdict/stability 句随 scenario 撤回消失;rewind 复述降级回 possessor 观察
    assert {l["budget_role"] for l in plan2["lines"]} <= {"framing", "evidence", "close"}
    texts = [l["text"] for l in plan2["lines"]]
    assert any("持球" in t for t in texts), "defense 撤回后应回落复述持球观察"


def test_all_withdrawn_zero_lines(tmp_path, graph):
    """门控①极限: 全部 claim withdrawn → 零句(不硬讲)。"""
    g2 = copy.deepcopy(graph)
    for c in g2["claims"]:
        c["status"] = "withdrawn"
    plan2 = cplan.build_plan(_write_graph(tmp_path, g2), GOLD_SPEC)
    assert plan2["lines"] == []
    assert not plan2["gates"]["claimgate_validate_result"]["problems"]


def test_hide_claim_zero_lines(plan, graph):
    """门控①:display_policy=hide 的 claim(4 条 unknown 记录)零句。"""
    hide_ids = {c["claim_id"] for c in graph["claims"] if c["display_policy"] == "hide"}
    assert hide_ids, "冻结回合应有 4 条 hide claim 作门控样本"
    for l in plan["lines"]:
        assert l["claim_id"] not in hide_ids


# ── ② 每句 claim_id 存在且 claim active;status 跟随 ────────────────────────

def test_every_line_claim_active(plan, graph):
    """门控②:每句有 claim_id;claim 存在、status ∈ {active,degraded};line.status 跟随。"""
    assert plan["lines"], "冻结回合解说计划应为 5 句"
    by_id = {c["claim_id"]: c for c in graph["claims"]}
    for l in plan["lines"]:
        assert l.get("claim_id"), f"{l.get('plan_id')} 缺 claim_id"
        c = by_id.get(l["claim_id"])
        assert c is not None, f"{l['plan_id']} 引用未知 claim"
        assert c["status"] in ("active", "degraded")
        assert l["status"] == c["status"], f"{l['plan_id']} status 未跟随 claim"


def test_degraded_status_follows_claim(tmp_path, graph):
    """identity_masking 撤回联动:命中 claim 降级为 degraded,解说句 status 跟随降级;
    被遮蔽 id 不再点名(持球人未被遮蔽,保留点名属预期)。"""
    masked = ["track_388", "track_468", "track_407", "track_486"]
    g2 = claim_graph.withdraw(graph, {"type": "identity_masking", "mask_track_ids": masked})
    degraded_ids = {c["claim_id"] for c in g2["claims"] if c["status"] == "degraded"}
    assert degraded_ids, "identity_masking 应降级 scenario+defense claim"
    plan2 = cplan.build_plan(_write_graph(tmp_path, g2), GOLD_SPEC)
    assert not plan2["gates"]["claimgate_validate_result"]["problems"]
    for l in plan2["lines"]:
        if l["claim_id"] in degraded_ids:
            assert l["status"] == "degraded"
            for tid in masked:
                assert tid not in l["text"], f"masked id {tid} 仍在解说句: {l['text']}"


# ── ③ forbidden / 数字守门 v2 双过 ────────────────────────────────────────

def test_forbidden_and_numbers_gate_double_pass(plan, graph):
    """门控③:forbidden 全局禁 + T6 gatekeeper 数字守门 v2 双过;numbers[] 回链 claim。"""
    by_id = {c["claim_id"]: c for c in graph["claims"]}
    forb = set(cplan.forbidden_union(graph))
    assert forb, "claim graph 应提供全局 forbidden 词表"
    for l in plan["lines"]:
        for blob in (l["text"], l.get("qualification") or ""):
            for f in forb:
                assert f not in blob, f"{l['plan_id']}: forbidden 命中 {f!r}: {blob}"
        allowed = cplan.claim_phrase_numbers(by_id[l["claim_id"]])
        r = cplan.gate_line_v2(l["text"], allowed)
        assert r.ok, f"{l['plan_id']}: 数字守门 v2 拦截: {r.reason}"
        assert cplan.text_numbers(l["text"]) == list(l["numbers"]), l["plan_id"]
        for n in l["numbers"]:
            assert round(float(n), 2) in allowed, f"{l['plan_id']}: 数字 {n} 无源"


def test_numbers_gate_negative_control(plan):
    """负对照: 无源数字(伪精确 0.37s / 编造 9.5)必被守门器拦截。"""
    allowed = {419.0, 388.0}
    for poison in ("走廊裕度大约 0.37s", "提速到 9.5 之后"):
        r = cplan.gate_line_v2(poison, allowed)
        assert not r.ok, f"无源数字未被拦截: {poison}"


def test_validator_catches_forbidden_and_withdrawn(plan, graph):
    """validate_plan 终检负对照: 篡改一句(forbidden 词/withdrawn claim)必须报问题。"""
    p2 = copy.deepcopy(plan)
    p2["lines"][0]["text"] = "这一传的概率为 90%,防守来不及"
    problems = cplan.validate_plan(p2, graph, json.loads(GOLD_SPEC.read_text(encoding="utf-8")))
    assert problems, "forbidden/概率词未被终检捕获"
    p3 = copy.deepcopy(plan)
    p3["lines"][1]["claim_id"] = "claim-obs-unknown-331649-defense"  # hide claim
    problems3 = cplan.validate_plan(p3, graph, json.loads(GOLD_SPEC.read_text(encoding="utf-8")))
    assert any("hide" in x or "withdrawn" in x for x in problems3)


# ── ④ occurrence 对齐(与 visual_spec 逐段一致) ────────────────────────────

def test_occurrence_alignment(plan, vspec):
    """门控④/⑤: 每句落在 visual_spec 对应段内,claim_id ∈ 该段 layers,同段正文 ≤2。"""
    occs = {o["occurrence_id"]: o for o in vspec["occurrences"]}
    assert [o["presentation"] for o in vspec["occurrences"]] == ["play", "freeze", "rewind", "resume"]
    per_occ = {}
    for l in plan["lines"]:
        o = occs.get(l["occurrence_id"])
        assert o is not None, f"{l['plan_id']} occurrence 未对齐"
        lo, hi = o["presentation_t_range"]
        assert lo <= l["start_s"] < l["end_s"] <= hi, \
            f"{l['plan_id']} 时间窗 [{l['start_s']},{l['end_s']}] 越出 {o['occurrence_id']} {o['presentation_t_range']}"
        assert l["claim_id"] in {x["claim_id"] for x in o["layers"]}, \
            f"{l['plan_id']} claim 不在该段 layers"
        for ref in l.get("layer_refs") or []:
            assert ref in {x["layer_id"] for x in o["layers"]}, f"{l['plan_id']} layer_ref 失效"
        per_occ[l["occurrence_id"]] = per_occ.get(l["occurrence_id"], 0) + 1
    assert max(per_occ.values()) <= cplan.MAX_BODY_LINES_PER_OCC, "同段正文 >2 行"
    assert per_occ == plan["summary"]["by_occurrence"], "summary.by_occurrence 与实际不符"


# ── ⑤ 重放一致(逐字节) ────────────────────────────────────────────────────

def test_byte_identical_regeneration(tmp_path):
    """门控⑤: 同输入两次生成逐字节一致,且 ≡ 盘上冻结产物(Replay-hash 纪律)。"""
    b1 = cplan.write_plan(cplan.build_plan(GOLD_CLAIMS, GOLD_SPEC), tmp_path / "a.json").read_bytes()
    b2 = cplan.write_plan(cplan.build_plan(GOLD_CLAIMS, GOLD_SPEC), tmp_path / "b.json").read_bytes()
    assert b1 == b2, "两次生成不一致:存在非确定输出"
    assert b1 == GOLD_PLAN.read_bytes(), "重放与冻结产物不一致:盘上 commentary_plan.json 需重新生成"


# ── 接线合同: indeterminate 措辞 / Narrative Budget / 安全模板 / T6 固定句 ──

def test_indeterminate_wording_spec9_2(plan):
    """⑦: verdict 主句 ≡ T6 variants[indeterminate][0](§9.2 不确定版模板的工程化
    变体,与 §9.2 原文差一'的'字——T6 头注声明骨架=§9.2,以 T6 语料为唯一事实源);
    语义锚点与 §9.2 一致;qualification 带'无法可靠判断'。"""
    verdict_lines = [l for l in plan["lines"] if l.get("verdict") == "indeterminate"]
    assert len(verdict_lines) == 1
    v = verdict_lines[0]
    assert v["text"] == t6_variants.VARIANTS["indeterminate"][0]["text"]
    for anchor in ("停一下", "位置证据支持这条路线", "区间重叠", "无法可靠宣布最佳选择"):
        assert anchor in v["text"], f"§9.2 语义锚点缺失: {anchor}"
    assert cplan.QUAL_INDETERMINATE in (v.get("qualification") or "")
    for l in plan["lines"]:
        if l["budget_role"] in ("conclusion", "evidence") and "scn" in l["claim_id"]:
            assert l.get("qualification"), "scenario 句缺必要限定"


def test_narrative_budget_one_conclusion_two_evidence(plan):
    """§7.3 Narrative Budget: 一结论、两证据、一限定(+首尾框架句)。"""
    roles = plan["narrative_budget"]["by_role"]
    assert roles["conclusion"] == 1
    assert roles["evidence"] == 2
    assert roles["framing"] == 1 and roles["close"] == 1
    assert plan["summary"]["calibrated_probability"] is None


def test_end_card_silent(plan):
    """§9.2 22-23s end card: 无需继续说话(无句越入静默区)。"""
    assert plan["summary"]["silent_end_card"] is True
    for l in plan["lines"]:
        assert l["end_s"] <= plan["timeline"]["end_card"]["presentation_t_range"][0] + 1e-9
    assert plan["timeline"]["presentation_duration_s"] == 23.0


def test_safe_template_fallback(tmp_path, graph):
    """无匹配 → 安全模板'此处显示【派生结论】，证据见抽屉。'(dispatch 契约)。"""
    g2 = copy.deepcopy(graph)
    scen = next(c for c in g2["claims"] if c["kind"] == "scenario")
    scen["verdict"] = "unsupported_action"   # T6 变体库无此 verdict
    plan2 = cplan.build_plan(_write_graph(tmp_path, g2), GOLD_SPEC)
    verdict_line = next(l for l in plan2["lines"] if l["budget_role"] == "conclusion")
    assert verdict_line["text"] == cplan.SAFE_TEXT
    assert verdict_line["source"] == "safe_template"
    assert not plan2["gates"]["claimgate_validate_result"]["problems"]


def test_t6_fixed_lines_wiring(plan):
    """opener/resume 句 ≡ agent/commentator/hero/templates 渲染字面(接线锁定)。"""
    base = {"claim_id": "_t6", "slots": {}, "identity_confident": False}
    opener = t6_templates.render_hero_lines(dict(base, verdict="indeterminate"), 0)[0].text
    resume = t6_templates.render_hero_lines(dict(base, verdict="robust_open"), 0)[2].text
    texts = {l["budget_role"]: l["text"] for l in plan["lines"]}
    assert texts["framing"] == opener
    assert texts["close"] == resume
    assert resume == "这是当时可行性的解释，结果由比赛完成。"
