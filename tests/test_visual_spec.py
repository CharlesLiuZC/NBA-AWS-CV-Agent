# -*- coding: utf-8 -*-
"""VisualSpec 合同测试(T5,V8 前置预注册;冠军方案 §9.2/§12.1,工程版 §12 V8)。

锁死五道门 + 结构合同:
  ① display_policy=hide 的 claim 零 layer(与非 active 一样不出现);
  ② 同屏 layer 类别 ≤4(V8);
  ③ forbidden_phrases 全局零命中(字幕/note),且无伪精确时间/概率数字;
  ④ occurrence 结构完整:4 段 play/freeze/rewind/resume + end card,23s 呈现轴闭合;
  ⑤ 同 spec 两次生成逐字节一致(重放 hash 纪律,与盘上冻结产物一致)。
另锁:indeterminate 不画先后结论;freeze 几何与 T3 px 退化档一致(走廊端点=WorldState 脚点)。
跑法: cd 仓库根 && python -m pytest tests/test_visual_spec.py -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from visual_spec import spec as vspec  # noqa: E402

GOLD_CLAIMS = ROOT / "claims" / "claim_graph.json"
GOLD_SPEC = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "visual_spec.json"
GOLD_MANIFEST = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "manifest.json"
GOLD_WINDOW_RACE = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "window_race.json"
GOLD_WORLDSTATE = (
    ROOT / "artifacts" / "runs" / "20261002-164143-0362da728ad6" / "worldstate_ball.jsonl"
)

# The production golden bundle is intentionally excluded by .gitignore because it
# contains local evidence/media.  Do not turn an absent evidence bundle into a
# collection error (or fabricate a passing fixture in CI); make the limitation
# explicit and run every contract below when the bundle is provisioned locally.
_GOLD_EVIDENCE_AVAILABLE = all(
    path.is_file()
    for path in (GOLD_SPEC, GOLD_MANIFEST, GOLD_WINDOW_RACE, GOLD_WORLDSTATE)
)
pytestmark = pytest.mark.skipif(
    not _GOLD_EVIDENCE_AVAILABLE,
    reason=(
        "visual-spec golden evidence bundle is not provisioned; "
        "provide artifacts/gold/episode_houdal_0201/{manifest.json,window_race.json,visual_spec.json} "
        "and artifacts/runs/20261002-164143-0362da728ad6/worldstate_ball.jsonl "
        "to run the frozen contract tests"
    ),
)


@pytest.fixture(scope="module")
def graph():
    return json.loads(GOLD_CLAIMS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def spec():
    return json.loads(GOLD_SPEC.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def forbidden(graph):
    return vspec._forbidden_union(graph)


def _all_layers(spec):
    for o in spec["occurrences"]:
        for l in o["layers"]:
            yield o, l


def _caption_texts(spec):
    out = []
    for _, l in _all_layers(spec):
        if l["type"] == "caption":
            out.append(l["text"])
    return out


# ── ① hide claim 零 layer ─────────────────────────────────────────────────

def test_hide_claim_zero_layer(spec, graph):
    """门控:display_policy=hide 的 claim 不产生任何 layer;非 active 同样零 layer。"""
    hide_ids = {c["claim_id"] for c in graph["claims"]
                if c.get("display_policy") == "hide"}
    assert hide_ids, "冻结回合应有 4 条 hide claim 作门控样本"
    for o, l in _all_layers(spec):
        assert l["claim_id"] not in hide_ids, \
            f"{o['occurrence_id']}/{l['layer_id']}: hide claim {l['claim_id']} 产生了 layer"
    # 纯函数直测:构造 hide/non-active claim,任何 ctx 下恒空
    base = next(c for c in graph["claims"] if c["claim_id"] == "claim-obs-defense-330389")
    for mutate in ({"display_policy": "hide"}, {"status": "withdrawn"}):
        claim = dict(base, **mutate)
        assert vspec.layers_for_claim(claim, {"occ_id": "occ2", "seq": 1}) == []
        assert vspec.layers_for_claim(claim, {"occ_id": "occ3", "seq": 1}) == []


# ── ② 同屏类别 ≤4 ─────────────────────────────────────────────────────────

def test_layer_categories_max4(spec):
    """V8: 每个 occurrence 同屏 layer 类别 ≤4,且类型在白名单内。"""
    for o in spec["occurrences"]:
        types = [l["type"] for l in o["layers"]]
        assert set(types) <= set(vspec.LAYER_TYPES), f"{o['occurrence_id']}: 非白名单类型"
        assert len(set(types)) <= vspec.MAX_CATEGORIES_PER_OCC, \
            f"{o['occurrence_id']}: 同屏类别 {sorted(set(types))} 超 {vspec.MAX_CATEGORIES_PER_OCC}"
    # layer_id 全局唯一(Renderer 寻址前提)
    ids = [l["layer_id"] for _, l in _all_layers(spec)]
    assert len(ids) == len(set(ids)), "layer_id 存在冲突"


# ── ③ forbidden 零出现 + 无伪精确/概率 ────────────────────────────────────

def test_forbidden_phrases_zero(spec, forbidden):
    """forbidden_phrases 全局禁:字幕与 note 类字段零命中;字幕无伪精确时间与概率数字。"""
    assert forbidden, "claim graph 应提供全局 forbidden 词表"
    blobs = list(_caption_texts(spec))
    for o in spec["occurrences"]:
        for l in o["layers"]:
            if l["type"] == "time_band":
                blobs.append(l["band"].get("basis", ""))
                blobs.append(l.get("visual_basis", ""))
    for text in blobs:
        for f in forbidden:
            assert f not in text, f"forbidden 命中 {f!r}: {text}"
        assert not vspec._RE_PSEUDO_PRECISION.search(text), f"伪精确时间: {text}"
        assert not vspec._RE_PROBABILITY.search(text), f"概率数字: {text}"
    # 概率字段恒空
    assert spec["summary"]["calibrated_probability"] is None


# ── ④ occurrence 结构完整 ─────────────────────────────────────────────────

def test_occurrence_structure_complete(spec):
    """4 段 occurrence(play/freeze/rewind/resume)+end card;呈现轴 0→23s 闭合。"""
    occs = spec["occurrences"]
    assert [o["presentation"] for o in occs] == ["play", "freeze", "rewind", "resume"]
    assert [o["occurrence_id"] for o in occs] == ["occ1", "occ2", "occ3", "occ4"]
    t0 = spec["episode_ref"]["t0_freeze_s"]
    # freeze = T0 单帧;rewind = T0 前回看 1s;occ4 复播从 T0 起向前
    assert occs[1]["source_t_range"] == [t0, t0]
    assert occs[2]["source_t_range"] == [pytest.approx(t0 - 1.0), t0]
    assert occs[3]["source_t_range"][0] == pytest.approx(t0)
    assert occs[3]["source_t_range"][1] > t0, "复播必须向 T0 后走(真实结果)"
    # 呈现时间轴闭合:0-3 / 3-14 / 14-18 / 18-22 + end card 22-23
    spans = [o["presentation_t_range"] for o in occs]
    assert spans == [[0.0, 3.0], [3.0, 14.0], [14.0, 18.0], [18.0, 22.0]]
    assert spec["end_card"]["presentation_t_range"] == [22.0, 23.0]
    assert spec["summary"]["presentation_duration_s"] == 23.0
    # 每段都有 layer;freeze 段为 §9.2 全量(角色+走廊+时间带+字幕)
    assert all(o["layers"] for o in occs)
    occ2_types = {l["type"] for l in occs[1]["layers"]}
    assert occ2_types == {"role_highlight", "corridor", "time_band", "caption"}
    # 复播段不携带任何 T0 后几何 anchors(future isolation)
    for o, l in _all_layers(spec):
        for a in l.get("anchors") or []:
            assert a["t_s"] <= t0 + 1e-9, \
                f"{o['occurrence_id']}/{l['layer_id']}: anchors 越过 T0(future isolation 破坏)"


# ── ⑤ 逐字节可重放 ────────────────────────────────────────────────────────

def test_byte_identical_regeneration(tmp_path, spec):
    """同输入两次生成逐字节一致,且与盘上冻结产物一致(Replay-hash 纪律)。"""
    b1 = vspec.write_spec(vspec.build_spec(GOLD_CLAIMS), tmp_path / "a.json").read_bytes()
    b2 = vspec.write_spec(vspec.build_spec(GOLD_CLAIMS), tmp_path / "b.json").read_bytes()
    assert b1 == b2, "两次生成不一致:存在非确定输出(时间戳/集合序/浮点噪声)"
    assert b1 == GOLD_SPEC.read_bytes(), \
        "重放与冻结产物不一致:盘上 visual_spec.json 与当前输入+代码不同步"


# ── 附加:indeterminate 话语纪律 + px 几何一致性 ──────────────────────────

def test_indeterminate_no_ordering_conclusion(spec):
    """不确定版:只画走廊与中性区间带,不画先后结论(§9.2 不确定版)。"""
    assert spec["primary_claim"]["verdict"] == "indeterminate"
    assert spec["summary"]["ordering_conclusion"] is False
    for _, l in _all_layers(spec):
        if l["type"] == "time_band":
            assert l["ordering_claim"] is False, \
                f"{l['layer_id']}: indeterminate 时间带带先后结论"
    for text in _caption_texts(spec):
        for kw in ("先到", "来不及", "稳定开放", "稳定关闭"):
            assert kw not in text, f"indeterminate 字幕含先后结论词 {kw!r}: {text}"


def test_freeze_geometry_matches_t3_pixel_basis(spec):
    """freeze 几何来源=WorldState 该帧 tracks(px 退化档):走廊首末点=持球者/接应点脚点。"""
    holder = receiver = None
    for _, l in _all_layers(spec):
        g = l.get("geometry", {})
        if l["claim_id"] == "claim-obs-possessor-330389" and "holder" in g:
            holder = g["holder"]
        if "receiver" in g:
            receiver = g["receiver"]
    assert holder and receiver
    corridor = next(l for _, l in _all_layers(spec) if l["type"] == "corridor")
    pts = corridor["geometry"]["points_px"]
    assert pts[0] == holder["foot_px"], "走廊起点≠持球者脚点:freeze 几何与 T3 px 档不一致"
    assert pts[-1] == receiver["foot_px"], "走廊终点≠接应点脚点"
    # 防守集合:freeze 只亮最近两名(§9.2),且来自 claim 防守集合的子集
    defense = next(l for _, l in _all_layers(spec)
                   if l["claim_id"] == "claim-obs-defense-330389")
    assert len(defense["geometry"]["defenders"]) == 2
    assert defense["geometry"]["defenders"][0]["distance_to_corridor_px"] <= \
        defense["geometry"]["defenders"][1]["distance_to_corridor_px"]
