# -*- coding: utf-8 -*-
"""world_model 单元测试(手册 §14 tests 要求)
覆盖: schema 契约(缺失字段=null 不编造)/state_builder 产物健全性/attention_cone 数学/
      player_agent 门控与策略/ball_possession 过滤/graph 边健全性
跑法: cd 仓库根 && python -m pytest tests/test_world_model.py -q"""
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from schema import FrameState, PlayerState  # noqa: E402
from state_builder import build  # noqa: E402
from attention_cone import cone_for  # noqa: E402
from player_agent import observation, rule_policy, decide  # noqa: E402

RUN = ROOT / "artifacts" / "runs" / "20261002-164143-0362da728ad6"


# ── schema 契约 ──

def test_framestate_defaults_no_fabrication():
    """缺数据必须 None/unknown,禁止编造(I-2/纪律#2)"""
    fs = FrameState(frame_id=1, timestamp=1.0)
    d = fs.model_dump()
    assert d["game"]["source"] == "unknown"
    assert d["game"]["quarter"] is None
    assert d["ball"]["xy"] is None
    assert d["official_stats"]["source"] == "none"


def test_playerstate_roundtrip():
    p = PlayerState(player_id="DAL_05", team="DAL", court_xy=(18.4, 6.2), speed=4.1)
    d = json.loads(p.model_dump_json())
    assert d["court_xy"] == [18.4, 6.2]
    assert PlayerState(**d).court_xy == (18.4, 6.2)


# ── attention_cone 数学 ──

def _mk_player(nose, shoulder, hip):
    return {"pose": {"nose": {"xy": nose}, "shoulder_mid": {"xy": shoulder},
                     "hip_mid": {"xy": hip}}}


def test_cone_direction_right():
    # 头在肩右侧(y 向下屏幕系) → 朝右 ≈ 0°
    c = cone_for(_mk_player((200, 100), (100, 100), (100, 200)))
    assert c and (c["center_deg"] <= 45 or c["center_deg"] >= 315)


def test_cone_confidence_honest():
    full = cone_for(_mk_player((200, 100), (100, 100), (100, 200)))
    partial = cone_for(_mk_player((200, 100), (100, 100), None))
    assert full["confidence"] == 0.6 and partial["confidence"] == 0.3
    none = cone_for(_mk_player((None, None), None, None))
    assert none is None


# ── player_agent 门控与策略 ──

def _fs(players, ball_conf=0.7, ball_xy=(100, 100), holder=None):
    return {"players": players,
            "ball": {"source": "orange_blob", "xy": list(ball_xy),
                     "confidence": ball_conf, "possessor": holder}}


def test_gate_blocks_stale_ball():
    fs = _fs([], ball_conf=0.2)
    r = decide(fs, "x")
    assert r["skip"].startswith("ball_not_fresh")


def test_gate_blocks_non_possessor():
    p = PlayerState(player_id="a", team="DAL", possession=False).model_dump()
    r = decide(_fs([p], holder="b"), "a")
    assert r["skip"] == "not_possessor"


def test_policy_low_pressure_prefers_shoot():
    me = PlayerState(player_id="a", team="DAL", possession=True,
                     pose={"hip_mid": {"xy": (0, 0)}}).model_dump()
    opp = PlayerState(player_id="b", team="HOU",
                      pose={"hip_mid": {"xy": (600, 0)}}).model_dump()  # 远,低压
    obs = observation(_fs([me, opp], holder="a"), "a")
    pol = rule_policy(obs)
    top = pol["top3"][0][0]
    assert top in ("shoot", "drive")


# ── value_block(DV 接入 decide) ──

def test_decide_includes_value_block():
    me = PlayerState(player_id="a", team="DAL", possession=True,
                     pose={"hip_mid": {"xy": (0, 0)}}).model_dump()
    m1 = PlayerState(player_id="m1", team="DAL", pose={"hip_mid": {"xy": (200, 0)}},
                     pressure={"open_px": 500.0}).model_dump()
    m2 = PlayerState(player_id="m2", team="DAL", pose={"hip_mid": {"xy": (400, 0)}},
                     pressure={"open_px": 100.0}).model_dump()
    opp = PlayerState(player_id="b", team="HOU",
                      pose={"hip_mid": {"xy": (80, 0)}},
                      pressure={"pressure_score": 0.9}).model_dump()
    r = decide(_fs([me, m1, m2, opp], holder="a"), "a")
    v = r["value"]
    assert v["best_pass"]["target"] == "m1", "open_px 更大的队友应为最佳传球目标"
    assert v["dv"] is not None, "≥2 候选时 DV 必须可算"
    assert v["gravity"] == "N/A" and v["xfg"].startswith("N/A")


def test_value_block_no_mates_honest():
    me = PlayerState(player_id="a", team="DAL", possession=True,
                     pose={"hip_mid": {"xy": (0, 0)}}).model_dump()
    opp = PlayerState(player_id="b", team="HOU",
                      pose={"hip_mid": {"xy": (80, 0)}}).model_dump()
    r = decide(_fs([me, opp], holder="a"), "a")
    assert r["value"]["dv"] is None and r["value"]["best_pass"] is None


def test_observation_carries_open_px():
    me = PlayerState(player_id="a", team="DAL", possession=True,
                     pose={"hip_mid": {"xy": (0, 0)}}).model_dump()
    m1 = PlayerState(player_id="m1", team="DAL", pose={"hip_mid": {"xy": (200, 0)}},
                     pressure={"open_px": 320.5}).model_dump()
    obs = observation(_fs([me, m1], holder="a"), "a")
    assert obs["visible_teammates"][0]["open_px"] == 320.5


# ── state_builder / graph 产物健全性(若产物存在) ──

def test_worldstate_product_sanity():
    f = RUN / "worldstate_ball.jsonl"
    if not f.exists():
        pytest.skip("产物未生成")
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert rows, "worldstate 不得为空"
    for r in rows[:50]:
        assert "players" in r and "ball" in r and "timestamp" in r
        for p in r["players"]:
            assert p["player_id"].startswith("track_")
            assert p["team"] in ("DAL", "HOU", "REF", "unknown")
            assert not p["player_id"].startswith("track_-"), "负 id 占位符必须被过滤"
    holders = {r["ball"].get("possessor") for r in rows} - {None}
    assert not any(h.startswith("track_-") for h in holders)


def test_graph_edges_sanity():
    f = RUN / "worldstate_graph.jsonl"
    if not f.exists():
        pytest.skip("产物未生成")
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines()[:20] if l.strip()]
    for r in rows:
        for e in r.get("edges", []):
            assert e["dist_px"] >= 0
            if e.get("marking"):
                assert not e["same_team"]
