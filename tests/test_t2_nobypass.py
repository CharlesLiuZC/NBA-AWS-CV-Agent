# -*- coding: utf-8 -*-
"""T2 切片1 测试: 唯一入口 no-bypass + 严格 as-of(future isolation)

覆盖三件事(对应 DISPATCH 卡5 第一切片验收):
  ① 静态检查 tools/make_demo.py 源码进程内 import world_model/pipeline_entry(去旁路第一步)
  ② 未来事件不进入当前帧 FrameState(as-of 生效,审计§4.2 修复);回看窗默认 2s 且可配
  ③ pipeline_entry.build_worldstate 与 state_builder.build 直接调用产出逐行 JSON 等价

跑法(仓库根,指定解释器):
  C:/Users/Charles/AppData/Local/Programs/Python/Python312/python.exe -m pytest \
      tests/test_t2_nobypass.py tests/test_world_model.py -q --disable-warnings -p no:cacheprovider
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from world_model.pipeline_entry import build_worldstate  # noqa: E402
from world_model import state_builder  # noqa: E402

MAKE_DEMO = ROOT / "tools" / "make_demo.py"


# ── 输入构造工具 ──

def _track_row(t, pid, x=100.0, y=200.0):
    """一条 tracks.jsonl 行: 单球员,17 点 COCO 关键点(0/5/6/11/12/15/16 有效)"""
    kpts = [[0.0, 0.0, 0.0]] * 17
    kpts[0] = [x, y - 60, 0.9]
    kpts[5] = [x - 20, y - 40, 0.9]
    kpts[6] = [x + 20, y - 40, 0.9]
    kpts[11] = [x - 15, y, 0.9]
    kpts[12] = [x + 15, y, 0.9]
    kpts[15] = [x - 15, y + 50, 0.9]
    kpts[16] = [x + 15, y + 50, 0.9]
    return {"frame": int(t * 25), "t": t, "seg_id": 0,
            "players": [{"id": pid, "bbox": [x - 30, y - 80, x + 30, y + 80],
                         "conf": 0.9, "kpts17": kpts}]}


def _write_inputs(tmp_path, ts, events):
    rows = [row for t in ts for row in (_track_row(t, 7), _track_row(t, 9, x=400.0))]
    tj = tmp_path / "tracks.jsonl"
    tj.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    ej = tmp_path / "events.json"
    ej.write_text(json.dumps({"schema_version": "0.1", "events": events},
                            ensure_ascii=False), encoding="utf-8")
    tm = tmp_path / "team_map.json"
    tm.write_text(json.dumps({"tracks": {"7": {"team": "HOU"}, "9": {"team": "DAL"}}},
                            ensure_ascii=False), encoding="utf-8")
    return tj, ej, tm


def _read_jsonl(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


# ── ① 静态 no-bypass ──

def test_make_demo_imports_worldmodel_entry():
    """make_demo 必须进程内 import world_model(或 pipeline_entry)生成 WorldState"""
    src = MAKE_DEMO.read_text(encoding="utf-8")
    assert re.search(r"^\s*(from\s+world_model[\w.]*\s+import|import\s+world_model\b)",
                     src, re.M), "make_demo 源码缺 world_model import(旁路未修)"
    assert "build_worldstate" in src, "make_demo 必须调用唯一入口 build_worldstate"


# ── ② 严格 as-of: 未来事件绝不进入当前帧 ──

def test_future_events_never_enter_frame(tmp_path):
    ts = [10.0, 10.12, 11.0, 11.12]
    events = [
        {"id": "ev_future_far", "type": "make", "t": [12.5], "actors": []},
        {"id": "ev_future_near", "type": "shot", "t": [11.05], "actors": []},
        {"id": "ev_now", "type": "shot", "t": [11.0], "actors": [[0, 0, 7]]},
        {"id": "ev_past_inwin", "type": "screen_begin", "t": [10.5], "actors": []},
        {"id": "ev_past_outwin", "type": "make", "t": [7.5], "actors": []},
    ]
    tj, ej, tm = _write_inputs(tmp_path, ts, events)
    out = tmp_path / "ws.jsonl"
    build_worldstate(tj, ej, tm, out)
    rows = {r["timestamp"]: r for r in _read_jsonl(out)}

    # 帧 10.0: 两个 shot 一个 make 全在其未来 → events 必须为空(future isolation)
    assert rows[10.0]["events"] == []
    assert rows[10.0]["phase_hint"] == "no_event_window"

    # 帧 11.0: 只挂已发生且在 2s 回看窗内的事件
    ids = [e["id"] for e in rows[11.0]["events"]]
    assert "ev_now" in ids, "事件恰在帧时刻应挂载(as-of 含当下)"
    assert "ev_past_inwin" in ids, "0.5s 前的过去事件应保留在回看窗内"
    assert "ev_future_near" not in ids, "0.05s 后的未来事件泄漏(旧 abs()±2s 行为)"
    assert "ev_future_far" not in ids, "远期未来事件泄漏"
    assert "ev_past_outwin" not in ids, "3s 前事件应出窗"
    # phase_hint 只由 as-of 窗口内事件决定: shot 在窗内 → game_action
    assert rows[11.0]["phase_hint"] == "game_action"

    # 回看窗可配(默认 2s): 收紧到 0.2s 后, 0.5s 前的 ev_past_inwin 也被移出
    out2 = tmp_path / "ws_w02.jsonl"
    build_worldstate(tj, ej, tm, out2, asof_window_s=0.2)
    rows2 = {r["timestamp"]: r for r in _read_jsonl(out2)}
    assert [e["id"] for e in rows2[11.0]["events"]] == ["ev_now"]


# ── ③ 唯一入口与 state_builder.build 直接调用等价 ──

def test_pipeline_entry_equivalent_to_direct_build(tmp_path):
    ts = [10.0, 10.12, 10.24, 10.36]
    events = [
        {"id": "e1", "type": "shot", "t": [10.2, 10.3], "actors": [[0, 0, 7]],
         "zone": "paint", "conf": 0.6},
        {"id": "e2", "type": "make", "t": [10.3], "actors": [], "zone": "", "conf": 0.8},
        {"id": "e3", "type": "possession_change", "t": [10.05],
         "actors": [[0, 0, 9]], "conf": 0.4},
    ]
    tj, ej, tm = _write_inputs(tmp_path, ts, events)
    via_entry = tmp_path / "via_entry.jsonl"
    via_build = tmp_path / "via_build.jsonl"
    r1 = build_worldstate(tj, ej, tm, via_entry)
    r2 = state_builder.build(tracks_jsonl=tj, events_json=ej,
                             team_map_json=tm, out_path=via_build)
    assert r1 == via_entry and r2 == via_build, "build 应返回输出路径"
    l1 = [l for l in via_entry.read_text(encoding="utf-8").splitlines() if l.strip()]
    l2 = [l for l in via_build.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert l1 and l1 == l2, "唯一入口与 state_builder.build 直接调用必须逐行 JSON 等价"


def test_build_run_dir_mode_still_works(tmp_path):
    """run_dir 位置签名向后兼容: 仍默认读写 run_dir 下四件套"""
    tj, ej, tm = _write_inputs(tmp_path, [10.0, 10.12], [])
    state_builder.build(tmp_path)
    assert (tmp_path / "worldstate.jsonl").exists()
    rows = _read_jsonl(tmp_path / "worldstate.jsonl")
    assert {r["timestamp"] for r in rows} == {10.0, 10.12}
