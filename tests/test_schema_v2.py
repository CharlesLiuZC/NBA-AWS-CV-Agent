# -*- coding: utf-8 -*-
"""schema v2 shadow 增量测试(2026-10-06 卡5 BP5,主Agent 接管七步令第①步)

覆盖四组验收(任务书):
  ① v2 帧有 state_ref 且 source_t_s 精度保留(原 t 三位小数,不被 2 位网格截断)
  ② possession 四态枚举合法 + unknown 不压 false(无四态证据来源=unknown,
     v1 遗留 possession 布尔仍写 False 兼容,但四态承载真值)
  ③ v1 读兼容:旧 v1 jsonl(无新字段)能被新 schema 解析;v1 模式输出不含
     任何 v2-only 字段(v1 行为零变化)
  ④ v2 构建冻结窗口跑通:20261002 run 的窗口 tracks/events(gold episode
     houdal_0201 主回合 [3294.5, 3317.0]),v1/v2 帧数一致
跑法: cd 仓库根 && python -m pytest tests/test_schema_v2.py -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from schema import FrameState, PlayerState, StateRef  # noqa: E402
from state_builder import build, BUILDER_VERSION  # noqa: E402

KPTS = [[float(i), float(i + 1), 0.9] for i in range(17)]      # 17 点非零占位
KPTS2 = [[x + 1.0, y + 1.0, c] for x, y, c in KPTS]

# 冻结窗口(gold episode_houdal_0201 primary_episode.source_window)
FROZEN_RUN = ROOT / "artifacts/runs/20261002-164143-0362da728ad6"
FROZEN_WIN = (3294.5, 3317.0)

V2_ONLY_FRAME_KEYS = {"schema_version", "state_ref"}
V2_ONLY_PLAYER_KEYS = {"possession_state", "velocity_unit", "speed_unit"}


def _mk_run(tmp_path, frames, events=None):
    """frames: list[(t, players)] → tracks.jsonl(带 frame/seg_id 供 state_ref)。"""
    (tmp_path / "tracks.jsonl").write_text(
        "\n".join(json.dumps({"frame": 100 + i, "t": t, "seg_id": 0, "players": ps},
                             ensure_ascii=False)
                  for i, (t, ps) in enumerate(frames)),
        encoding="utf-8")
    (tmp_path / "events.json").write_text(
        json.dumps({"events": events or []}, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def _rows(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


# ---------------------------------------------------------------- ① state_ref

def test_v2_state_ref_present_and_precision(tmp_path):
    """v2 每帧写 state_ref;source_t_s 保留原 t 三位小数(10.125 不被截成 10.12/10.13);
    source_frame_index=tracks 真源帧号(权威),frame_id 保留但=int(t*100) 旧口径。"""
    run = _mk_run(tmp_path, [(10.125, [{"id": 7, "kpts17": KPTS}]),
                             (10.245, [{"id": 7, "kpts17": KPTS2}])])
    out = tmp_path / "ws_v2.jsonl"
    build(tracks_jsonl=run / "tracks.jsonl", events_json=run / "events.json",
          out_path=out, schema="v2", run_id="run-test-0001")
    rows = _rows(out)
    assert len(rows) == 2
    for r in rows:
        sr = r["state_ref"]
        assert sr["run_id"] == "run-test-0001"
        assert sr["seg_id"] == 0
        assert sr["pts"] is None                    # PTS 未接入,不猜
        assert sr["builder_version"] == BUILDER_VERSION
        assert r["schema_version"] == "framestate/v2"
    by_t = {r["state_ref"]["source_t_s"]: r for r in rows}
    assert 10.125 in by_t and 10.245 in by_t, \
        f"三位小数 t 必须原样保留,实得 {sorted(by_t)}"
    # 权威帧号来自源 tracks.frame(100/101),与遗留 frame_id(1012/1024)分离
    assert [r["state_ref"]["source_frame_index"] for r in rows] == [100, 101]
    assert [r["frame_id"] for r in rows] == [1012, 1024]   # v1 兼容位保留


def test_v2_state_ref_missing_source_honest_null(tmp_path):
    """tracks 无 frame/seg_id 字段 → state_ref 对应位=null(不猜、不编)。"""
    run = _mk_run(tmp_path, [(10.0, [{"id": 7, "kpts17": KPTS}])])
    raw = [{"t": 10.0, "players": [{"id": 7, "kpts17": KPTS}]}]
    (run / "tracks.jsonl").write_text(
        json.dumps(raw[0]) + "\n", encoding="utf-8")
    out = tmp_path / "ws_v2.jsonl"
    build(tracks_jsonl=run / "tracks.jsonl", events_json=run / "events.json",
          out_path=out, schema="v2", run_id="run-x")
    sr = _rows(out)[0]["state_ref"]
    assert sr["source_frame_index"] is None and sr["seg_id"] is None
    assert sr["run_id"] == "run-x" and sr["source_t_s"] == 10.0


# ------------------------------------------------- ② possession 四态/不压 false

def test_v2_possession_state_enum_and_unknown_not_flattened(tmp_path):
    """v2:无四态证据来源 → possession_state="unknown"(不猜);
    四态承载真值,旧 possession 布尔=False 仅是 v1 兼容写位——unknown 语义
    没有被压平成 "无球权"(§7.5: unknown/ambiguous/absent 不压成 false)。"""
    run = _mk_run(tmp_path, [(10.0, [{"id": 7, "kpts17": KPTS}])])
    out = tmp_path / "ws_v2.jsonl"
    build(tracks_jsonl=run / "tracks.jsonl", events_json=run / "events.json",
          out_path=out, schema="v2", run_id="run-x")
    p = _rows(out)[0]["players"][0]
    assert p["possession_state"] == "unknown"
    assert p["possession"] is False                # v1 遗留位照写(读兼容)


def test_possession_state_schema_rejects_invalid():
    """四态枚举在 schema 层强制:非法值/bool 压平值都拒绝。"""
    with pytest.raises(Exception):
        PlayerState(player_id="a", possession_state="false")   # bool 压平字符串=非法
    with pytest.raises(Exception):
        PlayerState(player_id="a", possession_state=True)      # bool=非法
    for ok in ("controlled", "loose", "not_visible", "unknown", None):
        PlayerState(player_id="a", possession_state=ok)        # 合法五值(含 None)


def test_v2_velocity_unit_px_s(tmp_path):
    """v2:速度非 null 时带单位 px/s(§7.5 速度必须带单位);null 时不写单位。"""
    run = _mk_run(tmp_path, [(10.0, [{"id": 7, "kpts17": KPTS}]),
                             (10.12, [{"id": 7, "kpts17": KPTS2}])])
    out = tmp_path / "ws_v2.jsonl"
    build(tracks_jsonl=run / "tracks.jsonl", events_json=run / "events.json",
          out_path=out, schema="v2", run_id="run-x")
    rows = _rows(out)
    assert rows[1]["players"][0]["velocity"] is not None       # 0.12s 网格可差分
    assert rows[1]["players"][0]["velocity_unit"] == "px/s"
    assert rows[1]["players"][0]["speed_unit"] == "px/s"
    assert rows[0]["players"][0]["velocity"] is None           # 首帧无上文
    assert rows[0]["players"][0]["velocity_unit"] is None


# ---------------------------------------------------------------- ③ v1 兼容

def test_v1_output_has_no_v2_keys_and_reads_back(tmp_path):
    """v1 模式输出键集与既往完全一致(无 state_ref/possession_state/…),
    且该输出能被新 schema 原样解析回 FrameState(读兼容)。"""
    run = _mk_run(tmp_path, [(10.0, [{"id": 7, "kpts17": KPTS}])])
    out = run / "worldstate.jsonl"
    build(run, schema="v1")                     # 默认 v1:不传 schema 亦同
    line = out.read_text(encoding="utf-8").splitlines()[0]
    r = json.loads(line)
    assert not (V2_ONLY_FRAME_KEYS & set(r)), f"v1 输出混入 v2 字段: {r.keys()}"
    assert not (V2_ONLY_PLAYER_KEYS & set(r["players"][0]))
    fs = FrameState.model_validate_json(line)   # 旧行 → 新 schema 可解析
    assert fs.state_ref is None and fs.schema_version is None
    assert fs.players[0].possession_state is None
    assert fs.players[0].possession is False


def test_legacy_v1_jsonl_parses_with_new_schema(tmp_path):
    """改造前的真实 v1 行(手写最小样例,无任何 v2 字段)读兼容。"""
    legacy = ("{\"frame_id\":1000,\"timestamp\":10.0,\"camera\":{\"homography_confidence\":null,"
              "\"shot_type\":\"broadcast_halfcourt\"},\"game\":{\"quarter\":null,\"game_clock\":null,"
              "\"shot_clock\":null,\"score_home\":null,\"score_away\":null,\"source\":\"unknown\"},"
              "\"ball\":{\"xy\":null,\"z_est\":null,\"vx\":null,\"vy\":null,\"possessor\":null,"
              "\"source\":\"cv_track\"},\"players\":[{\"player_id\":\"track_7\",\"team\":\"unknown\","
              "\"track_id\":7,\"court_xy\":null,\"velocity\":null,\"speed\":null,\"pose\":{\"ankle_l\":"
              "{\"xy\":null,\"visible\":false},\"ankle_r\":{\"xy\":null,\"visible\":false},\"hip_mid\":"
              "{\"xy\":null,\"visible\":false},\"shoulder_mid\":{\"xy\":null,\"visible\":false},\"nose\":"
              "{\"xy\":null,\"visible\":false}},\"orientation\":{\"body_heading\":null,\"head_heading\":null,"
              "\"confidence\":null},\"attention_cone\":null,\"pressure\":{\"nearest_defender\":null,"
              "\"distance_ft\":null,\"closing_speed\":null,\"pressure_score\":null,\"open_px\":null},"
              "\"possession\":false}],\"space\":{},\"official_stats\":{\"xfg_last_shot\":null,"
              "\"gravity\":null,\"source\":\"none\"},\"events\":[],\"phase_hint\":\"no_event_window\"}")
    fs = FrameState.model_validate_json(legacy)
    assert fs.frame_id == 1000 and fs.players[0].possession is False
    assert fs.state_ref is None and fs.players[0].possession_state is None
    (tmp_path / "legacy.jsonl").write_text(legacy + "\n", encoding="utf-8")
    assert len(_rows(tmp_path / "legacy.jsonl")) == 1


# ------------------------------------------------------------ ④ 冻结窗口跑通

@pytest.mark.skipif(not (FROZEN_RUN / "tracks.jsonl").exists(),
                    reason="冻结窗口 run 产物不在本仓库(20261002-164143)")
def test_v2_frozen_window_build_matches_v1_frames(tmp_path):
    """冻结窗口(gold houdal_0201 主回合)v2 构建跑通:v1/v2 帧数一致,
    state_ref 覆盖 100% 且 run_id 解析自 meta.json,source_t_s 在窗口内。"""
    out_v1 = tmp_path / "w1.jsonl"
    out_v2 = tmp_path / "w2.jsonl"
    build(run_dir=FROZEN_RUN, t0=FROZEN_WIN[0], t1=FROZEN_WIN[1], out_path=out_v1)
    build(run_dir=FROZEN_RUN, t0=FROZEN_WIN[0], t1=FROZEN_WIN[1], out_path=out_v2,
          schema="v2")
    r1, r2 = _rows(out_v1), _rows(out_v2)
    assert len(r1) == len(r2) and len(r1) > 0
    meta_run_id = json.loads((FROZEN_RUN / "meta.json").read_text(encoding="utf-8"))["run_id"]
    for a, b in zip(r1, r2):
        assert b["state_ref"]["run_id"] == meta_run_id
        assert FROZEN_WIN[0] <= b["state_ref"]["source_t_s"] <= FROZEN_WIN[1]
        assert b["state_ref"]["source_frame_index"] is not None   # 该 run tracks 带帧号
        assert all(p["possession_state"] == "unknown" for p in b["players"])
        # v2 行去掉 v2-only 字段后与 v1 行完全一致(v1 字段零变化)
        b2 = {k: v for k, v in b.items() if k not in V2_ONLY_FRAME_KEYS}
        for p in b2["players"]:
            for k in V2_ONLY_PLAYER_KEYS:
                p.pop(k)
        assert b2 == a


def test_state_ref_model_contract():
    """StateRef 合同(§7.2):必填 run_id/builder_version,其余可空。"""
    sr = StateRef(run_id="r", builder_version=BUILDER_VERSION,
                  seg_id=0, source_frame_index=5, source_t_s=3.141)
    assert sr.model_dump()["source_t_s"] == 3.141
    sr2 = StateRef(run_id="r", builder_version="v")
    assert sr2.seg_id is None and sr2.pts is None
