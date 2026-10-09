# -*- coding: utf-8 -*-
"""viz_pack 契约测试 — 可视化包构建器(真实比赛产物→叠加器/前端包)。

覆盖契约不变量(方案 §3.1):
  I-1 球英尺坐标绝不映射像素;I-2 球权 unknown 不高亮;I-3 stale 行不入包;
  I-4 尾迹跨段隔离;I-5 徽标视觉双编码 + REHEARSAL 横幅;V8 字幕门控;
  manifest 确定性;包文件完整性(validate)。
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from viz_pack import plan as P  # noqa: E402
from viz_pack import raster as R  # noqa: E402
from viz_pack.contracts import (ContractError, foot_px, load_worldstate,  # noqa: E402
                                possessor_of)
from viz_pack.manifest import build_manifest, verify_manifest  # noqa: E402


# ── 夹具:与 state_builder 输出同构的最小 WorldState 行 ──────────────────────

def _pose(x, y):
    return {"ankle_l": {"xy": [x - 15, y + 50], "visible": True},
            "ankle_r": {"xy": [x + 15, y + 50], "visible": True},
            "hip_mid": {"xy": [x, y], "visible": True},
            "shoulder_mid": {"xy": [x, y - 40], "visible": True},
            "nose": {"xy": [x, y - 60], "visible": True}}


def _player(pid, tid, x, y, team="HOU", possession=False, pstate=None):
    d = {"player_id": pid, "team": team, "track_id": tid, "pose": _pose(x, y),
         "possession": possession, "pressure": {}, "orientation": {}}
    if pstate is not None:
        d["possession_state"] = pstate
    return d


def _row(t, players, ball=None, events=None, seg=None, source_frame=None, stale=None):
    row = {"frame_id": int(t * 100), "timestamp": t,
           "camera": {"shot_type": "broadcast_halfcourt"},
           "ball": ball or {"xy": None, "possessor": None, "source": "cv_track"},
           "players": players, "events": events or [], "phase_hint": "no_event_window"}
    if seg is not None or source_frame is not None:
        row["state_ref"] = {"run_id": "r", "seg_id": seg,
                            "source_frame_index": source_frame,
                            "source_t_s": t, "pts": None,
                            "builder_version": "test"}
    if stale is not None:
        row["stale"] = stale
    return row


# ── I-2 球权四态 ──

def test_i2_unknown_possession_not_highlighted():
    rows = [_row(10.0, [_player("track_7", 7, 100, 200, possession=True, pstate="unknown")],
                 ball={"xy": None, "possessor": "track_7", "possession_state": "unknown"})]
    plan = P.facts_plan(rows, {}, 25.0)
    markers = [l for st in plan["states"] for l in st["layers"] if l["kind"] == "marker"]
    assert markers, "marker 应存在"
    assert not any(m.get("possessor_ring") for m in markers), "unknown 球权不得高亮"
    assert plan["stats"]["possession_unknown_suppressed"] == 1


def test_i2_v1_boolean_possession_highlighted():
    rows = [_row(10.0, [_player("track_7", 7, 100, 200, possession=True)],
                 ball={"xy": None, "possessor": "track_7"})]
    plan = P.facts_plan(rows, {}, 25.0)
    markers = [l for st in plan["states"] for l in st["layers"] if l["kind"] == "marker"]
    assert any(m.get("possessor_ring") for m in markers), "v1 布尔真值=controlled 兼容高亮"


def test_i2_loose_not_highlighted():
    rows = [_row(10.0, [_player("track_7", 7, 100, 200)],
                 ball={"xy": None, "possessor": "track_7", "possession_state": "loose"})]
    plan = P.facts_plan(rows, {}, 25.0)
    markers = [l for st in plan["states"] for l in st["layers"] if l["kind"] == "marker"]
    assert not any(m.get("possessor_ring") for m in markers)


# ── I-1 球英尺坐标不进像素图层 ──

def test_i1_ball_court_feet_never_pixel_mapped():
    rows = [_row(10.0, [_player("track_7", 7, 100, 200)],
                 ball={"xy": [25.0, 5.25], "possessor": None, "source": "cv_track"})]
    plan = P.facts_plan(rows, {}, 25.0)
    kinds = {l["kind"] for st in plan["states"] for l in st["layers"]}
    assert "ball" not in kinds, "ball 层不存在(v1 球坐标为英尺,禁止像素映射)"


# ── I-3 stale 行丢弃 ──

def test_i3_stale_rows_dropped():
    tmp = Path(__file__).parent / "_tmp_ws.jsonl"
    rows = [_row(10.0, [_player("track_7", 7, 100, 200)]),
            _row(10.5, [_player("track_7", 7, 120, 210)], stale=True),
            _row(11.0, [_player("track_7", 7, 140, 220)])]
    tmp.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    loaded = load_worldstate(tmp)
    tmp.unlink()
    assert len(loaded) == 2 and loaded[0]["timestamp"] == 10.0


# ── I-4 尾迹跨段隔离 ──

def test_i4_tail_breaks_on_segment_change():
    rows = [_row(10.0 + i * 0.12, [_player("track_7", 7, 100 + i * 8, 200)],
                 seg=0, source_frame=250 + i * 3) for i in range(8)]
    rows += [_row(11.0 + i * 0.12, [_player("track_7", 7, 500 + i * 8, 210)],
                  seg=1, source_frame=275 + i * 3) for i in range(8)]
    plan = P.facts_plan(rows, {}, 25.0)
    for st in plan["states"]:
        for l in st["layers"]:
            if l["kind"] == "tail":
                xs = [p[0] for p in l["points_px"]]
                assert max(xs) - min(xs) < 420, "尾迹跨段连线(I-4 违规)"
    assert plan["stats"]["tail_bridges"] == 0


# ── V8:字幕行数与伪精确/概率门控 ──

def test_caption_gate_two_lines_and_no_probability():
    import re
    rows = [_row(10.0, [_player("track_7", 7, 100, 200)],
                 events=[{"id": "e1", "type": "make", "t": 10.0,
                          "actors": ["track_7"], "zone": "paint", "conf": 0.8}])]
    plan = P.facts_plan(rows, {}, 25.0)
    st = plan["states"][0]
    caps = [l for l in st["layers"] if l["kind"] == "caption"]
    assert len(caps) <= 2
    for c in caps:
        assert not re.search(r"\d+(\.\d+)?\s*%", c["text"]), "字幕含概率数字(V8 违规)"


# ── I-5 徽标双编码 + 横幅 ──

def test_i5_badge_shapes_distinct_and_rehearsal_banner():
    from PIL import Image
    st = {"layers": [
        {"kind": "marker", "badge": "O", "xy": [50, 50], "label": "a", "team": "HOU"},
        {"kind": "marker", "badge": "S", "xy": [150, 50], "label": "b", "team": "DAL"},
        {"kind": "caption", "badge": "O", "line": 1, "text": "测试字幕"},
    ]}
    img = R.raster_state(st, (320, 240), run_badge="REHEARSAL")
    assert isinstance(img, Image.Image) and img.mode == "RGBA"
    px = img.load()
    assert px[10, 10][3] > 0, "REHEARSAL 横幅应烧入图层(I-5)"
    # 两个徽标形状不同 → 非零像素图案不同
    a = img.crop((45, 45, 56, 56)).tobytes()
    b = img.crop((145, 45, 156, 56)).tobytes()
    assert a != b


# ── 撤回/隐藏 claim 门控(hero 模式) ──

def _spec_with_layer(claim_id="c1", status="active", policy="show"):
    return {
        "schema": "visual_spec/v1", "spec_id": "vs-test",
        "gates": {"v8_validate_result": {"state": "PASS", "problems": []}},
        "occurrences": [{
            "occurrence_id": "occ2", "presentation": "freeze",
            "presentation_t_range": [3.0, 14.0], "source_t_range": [10.0, 10.0],
            "playback": "freeze_frame",
            "layers": [{"type": "role_highlight", "layer_id": "occ2-L1",
                        "claim_id": claim_id, "badge": "O",
                        "geometry": {"holder": {"track_id": 7, "foot_px": [100, 200]}},
                        "visual_basis": "test"}],
            "beats": [],
        }],
        "end_card": {"presentation_t_range": [22.0, 23.0], "badges": {"O": 1},
                     "product_line": "球先到，还是防守先到？"},
    }


@pytest.mark.parametrize("status,policy,expect_layer", [
    ("active", "show", True),
    ("active", "hide", False),
    ("withdrawn", "show", False),
    ("superseded", "show", False),
])
def test_withdrawn_and_hidden_claims_gated(status, policy, expect_layer):
    spec = _spec_with_layer(status=status, policy=policy)
    claims = {"claims": [{"claim_id": "c1", "status": status, "display_policy": policy}]}
    plan = P.spec_plan(spec, claims)
    n = sum(1 for st in plan["states"] for l in st["layers"]
            if l["claim_id"] == "c1" and st["state_id"] != "endcard")
    assert (n > 0) == expect_layer
    assert plan["stats"]["gated_layers"] == (0 if expect_layer else 1)


# ── manifest 确定性 + 包完整性 ──

def _build_min_pack(tmp_path):
    rows = [_row(10.0 + i * 0.5, [_player("track_7", 7, 100 + i * 10, 200)],
                 seg=0, source_frame=250 + i * 12) for i in range(4)]
    plan = P.facts_plan(rows, {}, 25.0, 640, 360)
    pack = tmp_path / "pack"
    R.rasterize(plan, pack, (640, 360), "REHEARSAL")
    R.write_filter_graph(pack, "src.mp4")
    ws = tmp_path / "worldstate.jsonl"
    ws.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    manifest = build_manifest(
        mode="facts", pack_dir=pack,
        identity={"run_id": "r1", "run_badge": "REHEARSAL"},
        inputs={"worldstate.jsonl": ws},
        plan_summary=plan["summary"], claims_gate={"total": 0, "visible": 0, "gated": 0},
        stats=plan["stats"], gates={"v8": None, "claims_visibility": True},
        size=[640, 360], fps=25.0)
    return pack, manifest, plan


def test_manifest_deterministic_bytes(tmp_path):
    p1, m1, _ = _build_min_pack(tmp_path / "a")
    p2, m2, _ = _build_min_pack(tmp_path / "b")
    b1 = (p1 / "manifest.json").read_bytes()
    b2 = (p2 / "manifest.json").read_bytes()
    assert b1 == b2, "同输入 manifest 必须逐字节一致(确定性纪律)"


def test_pack_files_and_validate(tmp_path):
    pack, manifest, plan = _build_min_pack(tmp_path)
    assert (pack / "overlay" / "playlist.ffconcat").exists()
    assert (pack / "overlay" / "filter_graph.txt").exists()
    assert (pack / "overlay" / "index.csv").exists()
    pngs = sorted((pack / "overlay").glob("f*.png"))
    assert len(pngs) == plan["summary"]["state_count"]
    ok, problems = verify_manifest(pack)
    assert ok, problems
    # ffconcat 结构
    lines = (pack / "overlay" / "playlist.ffconcat").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "ffconcat version 1.0"
    assert sum(1 for l in lines if l.startswith("file")) == len(pngs) + 1  # 末行重复


def test_ffconcat_references_existing_files(tmp_path):
    pack, _, _ = _build_min_pack(tmp_path)
    for line in (pack / "overlay" / "playlist.ffconcat").read_text(
            encoding="utf-8").splitlines():
        if line.startswith("file "):
            f = line.split("'")[1]
            assert (pack / "overlay" / f).exists(), f


def test_overall_gate_failclose_on_v8_fail(tmp_path):
    spec = _spec_with_layer()
    spec["gates"]["v8_validate_result"]["state"] = "FAIL"
    spec["gates"]["v8_validate_result"]["problems"] = ["字幕伪精确时间: 0.37s"]
    plan = P.spec_plan(spec, None)
    pack = tmp_path / "heropack"
    R.rasterize(plan, pack, (640, 360), "REHEARSAL")
    spec_path = tmp_path / "visual_spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    m = build_manifest(mode="hero", pack_dir=pack,
                       identity={"spec_id": "vs-test"},
                       inputs={"visual_spec.json": spec_path},
                       plan_summary=plan["summary"],
                       claims_gate={"total": 0, "visible": 0, "gated": 0},
                       stats=plan["stats"], gates={"v8": "FAIL", "claims_visibility": True},
                       size=[640, 360], fps=25.0)
    assert m["gates"]["overall"] == "FAIL", "V8 未过 → overall 必须 FAIL(fail-close)"


def test_facts_mode_overall_is_facts_only(tmp_path):
    pack, m, _ = _build_min_pack(tmp_path)
    assert m["gates"]["overall"] == "FACTS_ONLY"
    assert m["invariants"]["i1_ball_no_px_mapping"] is True
    assert m["invariants"]["i4_tail_bridges"] == 0


# ── contracts 边界 ──

def test_foot_none_when_ankle_invisible():
    p = _player("track_7", 7, 100, 200)
    p["pose"]["ankle_l"]["visible"] = False
    assert foot_px(p) is None


def test_possessor_discipline_matrix():
    ball_unknown = {"possessor": "t", "possession_state": "unknown"}
    assert possessor_of({"ball": ball_unknown}) is None
    ball_ctrl = {"possessor": "t", "possession_state": "controlled"}
    assert possessor_of({"ball": ball_ctrl}) == "t"
    ball_v1 = {"possessor": "t", "possession": True}
    assert possessor_of({"ball": ball_v1}) == "t"
    ball_v1_false = {"possessor": "t", "possession": False}
    assert possessor_of({"ball": ball_v1_false}) is None
    assert possessor_of({"ball": {"possessor": None}}) is None


def test_load_worldstate_rejects_empty(tmp_path):
    p = tmp_path / "ws.jsonl"
    p.write_text("", encoding="utf-8")
    with pytest.raises(ContractError):
        load_worldstate(p)
