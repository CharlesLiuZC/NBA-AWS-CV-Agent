# -*- coding: utf-8 -*-
"""state_builder as-of 事件挂载负例测试(审计 §4.2 ±2s 未来泄漏修复,T2 卡5 BP-3)
future isolation:帧状态在时刻 t 只能看到已发生(0 <= t - e_t <= 2s)的事件;
未来事件(如即将发生的 make/miss)进入窗口=结果倒灌排序,必须不挂。
跑法: cd 仓库根 && python -m pytest tests/test_state_builder_asof.py -q"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from state_builder import build  # noqa: E402

KPTS = [[float(i), float(i + 1), 0.9] for i in range(17)]  # 17 点非零占位
KPTS2 = [[x + 1.0, y + 1.0, c] for x, y, c in KPTS]


def _mk_run(tmp_path, frames, events):
    (tmp_path / "tracks.jsonl").write_text(
        "\n".join(json.dumps({"t": t, "players": ps}, ensure_ascii=False) for t, ps in frames),
        encoding="utf-8")
    (tmp_path / "events.json").write_text(
        json.dumps({"events": events}, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def _rows(run):
    f = run / "worldstate.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_future_event_not_mounted(tmp_path):
    """未来事件(e_t > t)绝不进入当前帧——修复前 abs(±2s) 会挂,即未来泄漏。"""
    run = _mk_run(tmp_path,
                  [(9.0, [{"id": 7, "kpts17": KPTS}]),
                   (10.0, [{"id": 7, "kpts17": KPTS}]),
                   (10.12, [{"id": 7, "kpts17": KPTS2}])],
                  [{"id": "ev_past", "type": "make", "t": [9.5], "actors": [["r", "s", 7]], "conf": 0.9},
                   {"id": "ev_future", "type": "shot", "t": [11.5], "actors": [["r", "s", 7]], "conf": 0.9}])
    build(run)
    by_t = {r["timestamp"]: r for r in _rows(run)}
    # t=10.0:过去 0.5s 的 make 挂载,未来 1.5s 的 shot 必须不挂
    ids = {e["id"] for e in by_t[10.0]["events"]}
    assert ids == {"ev_past"}, f"t=10.0 应只含已发生事件,实得 {ids}"
    assert by_t[10.0]["phase_hint"] == "game_action"
    # t=9.0:make(9.5) 对它是未来——as-of 前刻状态不得预知结果
    assert by_t[9.0]["events"] == [], f"t=9.0 不得挂未来事件,实得 {by_t[9.0]['events']}"
    assert by_t[9.0]["phase_hint"] == "no_event_window"


def test_event_at_exact_now_mounted(tmp_path):
    """e_t == t(当刻发生)按 as-of 闭区间挂载。"""
    run = _mk_run(tmp_path,
                  [(10.0, [{"id": 7, "kpts17": KPTS}])],
                  [{"id": "ev_now", "type": "cut", "t": [10.0], "actors": [["r", "s", 7]], "conf": 0.8}])
    build(run)
    assert {e["id"] for e in _rows(run)[0]["events"]} == {"ev_now"}


def test_event_beyond_2s_window_not_mounted(tmp_path):
    """过去 >2s 的事件出窗(与旧行为一致的回看上限)。"""
    run = _mk_run(tmp_path,
                  [(10.0, [{"id": 7, "kpts17": KPTS}])],
                  [{"id": "ev_old", "type": "make", "t": [7.0], "actors": [["r", "s", 7]], "conf": 0.9}])
    build(run)
    assert _rows(run)[0]["events"] == []
