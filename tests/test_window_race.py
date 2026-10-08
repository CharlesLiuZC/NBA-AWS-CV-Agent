# -*- coding: utf-8 -*-
"""WindowRace 合同测试(T3,V3/V4 验收门)。

覆盖派发令五件 + 两类撤回(方案 §8):
  ① 同输入+config 两次运行输出 JSON 逐字节一致(V3 replay hash)
  ② 区间重叠例 → indeterminate 且"最佳路线"字段=0(不宣布最佳)
  ③ insufficient 路径(缺 possessor)
  ④ future isolation:改 T0 之后的帧数据,T0 输入不变则输出不变(§2.2)
  ⑤ verdict 三值(五枚举)合法性 + §5.3 输出合同字段齐全
  + corridor evidence removal:移除唯一防守人 → 截线结论撤回(insufficient)
  + assumption perturbation:扩大防守速度范围 → robust_open 撤回为 indeterminate
跑法: cd 仓库根 && python -m pytest tests/test_window_race.py -q
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "counterfactual"))

import window_race as wr  # noqa: E402

RUN_WS = ROOT / "artifacts" / "runs" / "20261002-164143-0362da728ad6" / "worldstate_ball.jsonl"
GOLD_OUT = ROOT / "artifacts" / "gold" / "episode_houdal_0201" / "window_race.json"

VERDICT_ENUM = {"robust_open", "robust_closed", "indeterminate", "insufficient", "unsupported_action"}
CONTRACT_OUTPUT_KEYS = {
    "release_s", "flight_s", "receiver_arrival_s", "receiver_sync_margin_s",
    "catch_control_delay_s", "finish_s", "corridor_margin_s", "receive_margin_s",
    "finish_margin_s", "budget_margin_s",
}
CONTRACT_ENVELOPE_KEYS = {
    "envelope_id", "as_of", "candidate_id", "assumption_ranges", "outputs", "verdict",
    "stable_under", "evidence_refs", "missing_reasons", "relative_score",
    "calibrated_probability",
}


# ── 测试物料 ──────────────────────────────────────────────────────────────

def mk_player(tid, team, x, y):
    """踝点对称 → 脚点=踝中点=(x,y)。"""
    return {"player_id": tid, "team": team, "court_xy": None,
            "pose": {"ankle_l": {"xy": [x - 14.0, y], "visible": True},
                     "ankle_r": {"xy": [x + 14.0, y], "visible": True}}}


def mk_frames(defender_xy=(500.0, 460.0), target_xy=(700.0, 100.0),
              possessor="HOU_1", conf=0.67, t0=2.0, n_post=3):
    """t∈[0.0,2.0] 前缀 + t0 之后 n_post 帧(future isolation 测试用)。"""
    frames = []
    for i in range(11):
        frames.append({
            "frame_id": 100 + i, "timestamp": round(i * 0.2, 3),
            "ball": {"possessor": possessor, "confidence": conf, "xy": [105.0, 105.0]},
            "players": [mk_player("HOU_1", "HOU", 100, 100),
                        mk_player("HOU_2", "HOU", *target_xy),
                        mk_player("DAL_1", "DAL", *defender_xy)],
        })
    for j in range(n_post):  # T0 之后:正常引擎必须无视
        frames.append({
            "frame_id": 200 + j, "timestamp": round(2.2 + j * 0.2, 3),
            "ball": {"possessor": "HOU_2", "confidence": 1.0, "xy": [700.0, 100.0]},
            "players": [mk_player("HOU_2", "HOU", 700, 100),
                        mk_player("DAL_1", "DAL", 400, 100)],  # 防守人扑到走廊上
        })
    return frames


# 测试专用假设规格(注册进引擎;与生产 pixel-broadcast-v1 同一机制)
def _register_test_specs():
    base = wr.ASSUMPTION_SPECS["pixel-broadcast-v1"]
    wr.ASSUMPTION_SPECS["test-open-v1"] = dict(
        base, spec_id="test-open-v1",
        scenario_ranges={"release_delay_s": [0.2, 0.3], "pass_speed_px_s": [800.0, 1200.0],
                         "receiver_move_time_s": [0.1, 0.2], "catch_control_delay_s": [0.1, 0.2],
                         "defender_reaction_s": [0.15, 0.25], "defender_vmax_px_s": [300.0, 500.0]})
    wr.ASSUMPTION_SPECS["test-closed-v1"] = dict(
        base, spec_id="test-closed-v1", scenario_ranges=dict(base["scenario_ranges"]))
    # 假设扰动:把防守速度上限从 500 扩到 3000(区间重叠)
    wr.ASSUMPTION_SPECS["test-perturb-v1"] = dict(
        base, spec_id="test-perturb-v1",
        scenario_ranges={"release_delay_s": [0.2, 0.3], "pass_speed_px_s": [800.0, 1200.0],
                         "receiver_move_time_s": [0.1, 0.2], "catch_control_delay_s": [0.1, 0.2],
                         "defender_reaction_s": [0.15, 0.25], "defender_vmax_px_s": [300.0, 3000.0]})


_register_test_specs()


def _ser(env):
    return json.dumps(env, ensure_ascii=False, sort_keys=True, indent=2)


def test_verdict_reducer_handles_empty_and_missing_evidence_boundaries():
    """The reducer must abstain when no scenarios or required margins exist."""
    guard = wr.GUARD_BAND_S_DEFAULT
    assert wr._classify_verdict(0, 0, {}, guard)[0] == "indeterminate"
    assert wr._classify_verdict(
        0, 1, {"corridor_margin_s": None}, guard
    )[0] == "robust_closed"
    assert wr._classify_verdict(
        1, 1,
        {"corridor_margin_s": None, "receive_margin_s": [1.0, 1.0]},
        guard,
    )[0] == "indeterminate"


# ── ① 确定性:同输入+config 两次运行逐字节一致 ────────────────────────────

def test_deterministic_replay_hash(tmp_path):
    frames = mk_frames()
    cfg = wr.default_config()
    env1 = wr.envelope_from_frames(frames, 2.0, cfg)
    env2 = wr.envelope_from_frames(frames, 2.0, cfg)
    s1, s2 = _ser(env1), _ser(env2)
    assert hashlib.sha256(s1.encode()).hexdigest() == hashlib.sha256(s2.encode()).hexdigest()
    # 写盘通道同样逐字节一致(V3 replay hash)
    p1, p2 = tmp_path / "a.json", tmp_path / "b.json"
    wr.dump_json(p1, env1)
    wr.dump_json(p2, env2)
    assert p1.read_bytes() == p2.read_bytes()
    # 无时钟/无随机:两次 envelope_id 一致
    assert env1["envelope_id"] == env2["envelope_id"]


# ── ② 区间重叠 → indeterminate,不宣布最佳路线 ───────────────────────────

def test_overlap_yields_indeterminate_no_best_route():
    """防守在中距离:快球情景防守追不上、慢球情景截线更早 → margin 区间跨零。"""
    env = wr.envelope_from_frames(mk_frames((500.0, 460.0)), 2.0, wr.default_config())
    assert env["verdict"] == "indeterminate"
    assert env["verdict"] not in ("robust_open", "robust_closed")
    # "最佳路线"字段必须为 0/false
    assert env["best_route_declared"] in (False, 0)
    assert not env["best_route_declared"]
    corr = env["outputs"]["corridor_margin_s"]
    assert corr[0] < 0 < corr[1], "构造例必须真的区间重叠"
    assert env["stable_under"] is None
    assert env["relative_score"] is None
    assert env["calibrated_probability"] is None


# ── ③ insufficient:缺 possessor ──────────────────────────────────────────

def test_insufficient_when_possessor_missing():
    frames = mk_frames()
    for f in frames:
        f["ball"]["possessor"] = None
    env = wr.envelope_from_frames(frames, 2.0, wr.default_config())
    assert env["verdict"] == "insufficient"
    assert any("possessor_missing" in m for m in env["missing_reasons"])
    assert all(v is None for v in env["outputs"].values())


def test_insufficient_when_conf_below_threshold():
    env = wr.envelope_from_frames(mk_frames(conf=0.33), 2.0, wr.default_config())
    assert env["verdict"] == "insufficient"
    assert any("possessor_conf_below_min" in m for m in env["missing_reasons"])


# ── ④ future isolation:T0 之后的帧改写不改变输出 ─────────────────────────

def test_future_isolation_post_t0_irrelevant():
    frames_a = mk_frames(n_post=3)
    env_a = wr.envelope_from_frames(frames_a, 2.0, wr.default_config())
    # 改 T0 之后:防守人瞬移上走廊 + 球权易主 + 追加新帧
    frames_b = mk_frames(n_post=6)
    for f in frames_b:
        if f["timestamp"] > 2.0:
            f["players"] = [p for p in f["players"] if p["team"] != "DAL"] + [
                mk_player("DAL_1", "DAL", 400.0, 100.0)]
            f["ball"]["possessor"] = "HOU_2"
            f["ball"]["confidence"] = 1.0
    env_b = wr.envelope_from_frames(frames_b, 2.0, wr.default_config())
    assert _ser(env_a) == _ser(env_b)
    # 删光 T0 之后所有帧 → 输出仍不变
    frames_c = [f for f in frames_a if f["timestamp"] <= 2.0]
    env_c = wr.envelope_from_frames(frames_c, 2.0, wr.default_config())
    assert _ser(env_a) == _ser(env_c)


# ── ⑤ verdict 合法性 + 输出合同 ──────────────────────────────────────────

def test_verdict_enum_and_contract_fields():
    cases = [
        wr.envelope_from_frames(mk_frames((500.0, 3000.0), t0=2.0),
                                2.0, wr.default_config("test-open-v1")),
        wr.envelope_from_frames(mk_frames((800.0, 100.0), target_xy=(1100.0, 100.0)),
                                2.0, wr.default_config("test-closed-v1")),
        wr.envelope_from_frames(mk_frames((500.0, 460.0)), 2.0, wr.default_config()),
        wr.envelope_from_frames(mk_frames(), 2.0, wr.default_config(), action="drive"),
        wr.envelope_from_frames(mk_frames(conf=0.1), 2.0, wr.default_config()),
    ]
    expect = ["robust_open", "robust_closed", "indeterminate", "unsupported_action", "insufficient"]
    for env, want in zip(cases, expect):
        assert env["verdict"] == want
        assert env["verdict"] in VERDICT_ENUM
        assert CONTRACT_ENVELOPE_KEYS <= set(env.keys())
        assert CONTRACT_OUTPUT_KEYS <= set(env["outputs"].keys())
        assert env["calibrated_probability"] is None
        assert env["relative_score"] is None
    # 稳定结论必须挂 perturbation spec;不确定/不足不挂
    assert cases[0]["stable_under"] == "test-open-v1"
    assert cases[1]["stable_under"] == "test-closed-v1"
    assert all(c["stable_under"] is None for c in cases[2:])


def test_robust_open_requires_all_margins_beyond_guard():
    env = wr.envelope_from_frames(mk_frames((500.0, 3000.0)), 2.0,
                                  wr.default_config("test-open-v1"))
    o = env["outputs"]
    guard = env["guard_band_s"]
    assert o["corridor_margin_s"][0] > guard
    assert o["receive_margin_s"][0] > guard
    assert o["receiver_sync_margin_s"][0] >= 0


def test_robust_closed_when_necessary_margin_reversed_everywhere():
    """防守人站在走廊带内 700px 处:任一情景球到该点前防守已可占位。"""
    env = wr.envelope_from_frames(mk_frames((800.0, 100.0), target_xy=(1100.0, 100.0)),
                                  2.0, wr.default_config("test-closed-v1"))
    corr = env["outputs"]["corridor_margin_s"]
    assert corr[1] < -env["guard_band_s"], "必要 margin 必须在全部扰动中反向越过 guard band"


def test_unsupported_action_abstains():
    for action in ("drive", "handoff", "shoot"):
        env = wr.envelope_from_frames(mk_frames(), 2.0, wr.default_config(), action=action)
        assert env["verdict"] == "unsupported_action"
        assert all(v is None for v in env["outputs"].values())


# ── V4 撤回:证据移除 / 假设扰动 ─────────────────────────────────────────

def test_withdrawal_on_corridor_evidence_removal():
    """移除唯一可见防守人 → 截线证据缺失,结论撤回(insufficient),不再算秒数。"""
    frames = mk_frames((500.0, 460.0))
    base = wr.envelope_from_frames(frames, 2.0, wr.default_config())
    assert base["verdict"] == "indeterminate"  # 有防守证据时的基线
    for f in frames:
        f["players"] = [p for p in f["players"] if p["team"] != "DAL"]
    removed = wr.envelope_from_frames(frames, 2.0, wr.default_config())
    assert removed["verdict"] == "insufficient"
    assert any("defender_set_empty" in m for m in removed["missing_reasons"])
    assert removed["outputs"]["corridor_margin_s"] is None


def test_withdrawal_on_assumption_perturbation():
    """同一几何:窄速度假设下 robust_open;防守速度范围扩大到区间重叠 → 主动撤回强结论。"""
    frames = mk_frames((500.0, 3000.0))
    narrow = wr.envelope_from_frames(frames, 2.0, wr.default_config("test-open-v1"))
    assert narrow["verdict"] == "robust_open"
    widened = wr.envelope_from_frames(frames, 2.0, wr.default_config("test-perturb-v1"))
    assert widened["verdict"] == "indeterminate"
    assert widened["stable_under"] is None
    assert widened["best_route_declared"] in (False, 0)


def test_joint_scenarios_bind_parameters():
    """联合情景:网格必须含端点,且同一情景六参数同 tuple 绑定(禁独立极值拼接)。"""
    spec = wr.ASSUMPTION_SPECS["pixel-broadcast-v1"]
    keys, scen = wr.sample_joint_scenarios(spec, 3)
    assert len(scen) == 3 ** 6
    assert scen[0] == tuple(float(spec["scenario_ranges"][k][0]) for k in keys)
    assert scen[-1] == tuple(float(spec["scenario_ranges"][k][1]) for k in keys)
    # 每个 tuple 是一个联合情景(同索引参数同源),不是各维独立极值的笛卡尔误用
    for params in scen:
        assert len(params) == len(keys)


# ── 冻结回合真实数据(产物存在才跑) ────────────────────────────────────────

@pytest.mark.skipif(not RUN_WS.exists(), reason="冻结 run 产物不在当前 checkout")
def test_real_frozen_episode_envelope():
    frames = wr.load_frames(RUN_WS)
    env = wr.envelope_from_frames(frames, 3303.89, wr.default_config())
    assert env["verdict"] in VERDICT_ENUM
    assert env["unit"] == "px" and env["geometry_basis"] == "pixel_no_homography"
    assert env["outputs"]["budget_margin_s"] is None  # shot clock 缺失只关预算条
    if env["verdict"] != "insufficient":
        assert env["outputs"]["corridor_margin_s"][0] <= env["outputs"]["corridor_margin_s"][1]
    # future isolation 在真实数据上也成立:T0 后帧整段删除不改变输出
    cut = [f for f in frames if f["timestamp"] <= 3303.89]
    env_cut = wr.envelope_from_frames(cut, 3303.89, wr.default_config())
    assert _ser(env) == _ser(env_cut)


@pytest.mark.skipif(not GOLD_OUT.exists(), reason="window_race.json 未生成")
def test_gold_bundle_schema():
    b = json.loads(GOLD_OUT.read_text(encoding="utf-8"))
    assert b["schema"] == "window_race_bundle/v1"
    assert 3 <= b["summary"]["envelope_count"] <= 5
    assert sum(b["summary"]["verdict_counts"].values()) == b["summary"]["envelope_count"]
    assert b["summary"]["best_route_declared"] in (False, 0)
    assert b["summary"]["calibrated_probability"] is None
    for e in b["envelopes"]:
        assert e["verdict"] in VERDICT_ENUM
        assert e["calibrated_probability"] is None
        assert 3294.5 <= e["as_of"]["source_t_s"] <= 3317.0  # 冻结窗口内
