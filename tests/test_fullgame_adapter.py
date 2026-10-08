# -*- coding: utf-8 -*-
"""fullgame_adapter 最小三件测试(T 全场 WorldState 卡)
1) 重叠带处置:段边界中点裁剪 + 全局 t 去重 → 每 t 恰一行;
2) unknown 保留:G1 的 team=null → FrameState team="unknown"(诚实纪律,不编队);
3) 与窗口版 742 帧 worldstate 的 schema 一致性抽查(同一唯一 writer,字段/结构逐项对齐)。
跑法: cd 仓库根 && python -m pytest tests/test_fullgame_adapter.py -q
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from fullgame_adapter import adapt, build_shard  # noqa: E402

WINDOW_WS = ROOT / "artifacts/runs/20261002-164143-0362da728ad6/worldstate.jsonl"
WINDOW_FRAMES = 742  # 150s 窗口 run 的既定帧数(20261002-164143)

KP = [[10.0 + i, 20.0 + i, 0.9] for i in range(17)]  # 17 点非零占位


def _mk_fullgame(src: Path):
    """两段重叠 1.2s(0.00-3.00 / 1.80-4.80),重叠中点=2.40;再埋一行段内重复 t。"""
    rows = []

    def frame(t, sid, fid, tracks):
        return {"frame": fid, "t": round(t, 2), "seg_id": sid, "tracks": tracks}

    tr = lambda i, team=None: {"id": i, "team": team, "box": [1.0, 2.0, 3.0, 4.0],
                               "conf": 0.8, "pose": [list(p) for p in KP]}
    for k, t in enumerate([0.0, 0.12, 2.34, 2.40, 2.52, 3.00]):  # 段0尾跨切线
        rows.append(frame(t, 0, 100 + k, [tr(1), tr(2)]))
    rows.append(frame(2.34, 0, 999, [tr(1)]))  # 同段同 t(<切线,存活)重复行 → 去重兜底
    for k, t in enumerate([1.80, 2.28, 2.40, 2.52, 3.12, 4.80]):  # 段1头跨切线
        rows.append(frame(t, 1, 200 + k, [tr(1), tr(2)]))
    rows.append(frame(4.681, 1, 210, [tr(1)]))  # G1 实况:t 为 3 位小数 → 归一 4.68
    with open(src, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def _read_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def test_overlap_dedup_one_row_per_t(tmp_path):
    """重叠带:中点裁剪(前段丢 ≥2.40,后段丢 <2.40)+ 全局 t 去重 → 每 t 一行。"""
    src = tmp_path / "tracks_all.jsonl"
    _mk_fullgame(src)
    ar = adapt(src, tmp_path, n_shards=2)
    rows = _read_jsonl(tmp_path / "tracks_normalized.jsonl")
    ts = [r["t"] for r in rows]
    assert len(ts) == len(set(ts)), f"存在重复 t: {sorted(ts)}"
    # 段0 在切线 2.40 及以后应被裁掉 → t=2.40/2.52 只能来自段1(3.00 仅段0有=被裁,3.12 归段1)
    seg_by_t = {r["t"]: r["seg_id"] for r in rows}
    for t in (2.40, 2.52, 3.12):
        assert seg_by_t[t] == 1, f"t={t} 应归后段(前段中点裁剪),实得 seg{seg_by_t[t]}"
    assert seg_by_t[2.34] == 0, "t=2.34 < 切线 2.40 应归前段"
    # 同段同 t(2.34 的重复行)不产生第二行,且去重兜底计数=1
    assert ts.count(2.34) == 1
    assert ar["dedup"]["duplicate_t_dropped"] == 1
    # t 网格归一:3 位小数(4.681)→ 2 位小数(4.68),全部落在窗口版 2 位网格
    assert 4.68 in ts and 4.681 not in ts
    assert all(t == round(t, 2) for t in ts)
    assert ar["dedup"]["frames_after_trim_dedup"] == len(rows)
    # 归一化 schema = 窗口版字段(players/bbox/kpts17)
    assert set(rows[0].keys()) == {"frame", "t", "seg_id", "players"}
    p0 = rows[0]["players"][0]
    assert set(p0.keys()) == {"id", "bbox", "conf", "kpts17"}


def test_team_null_stays_unknown(tmp_path):
    """team=null → 经唯一 builder 后 team='unknown';adapter 不产 team_map(不编队)。"""
    src = tmp_path / "tracks_all.jsonl"
    _mk_fullgame(src)  # 全部 team=None
    adapt(src, tmp_path, n_shards=1, keep_full=False)
    tracks = tmp_path / "tracks_shard_00.jsonl"
    events = tmp_path / "events_fullgame_empty.json"
    assert json.loads(events.read_text(encoding="utf-8")) == {"events": []}
    out = build_shard(tracks, events, tmp_path / "ws.jsonl")  # 唯一入口
    rows = _read_jsonl(out)
    assert rows, "worldstate 为空"
    teams = {p["team"] for r in rows for p in r["players"]}
    assert teams == {"unknown"}, f"team=null 必须保留 unknown,实得 {teams}"
    # 空事件 + as-of 纪律:无未来泄漏,phase=no_event_window
    assert all(r["events"] == [] for r in rows)
    assert {r["phase_hint"] for r in rows} == {"no_event_window"}


def test_schema_consistency_with_window_run(tmp_path):
    """抽查:全场链路产出的 FrameState 与窗口版 742 帧 worldstate 同构(同一 writer)。"""
    if not WINDOW_WS.exists():
        import pytest
        pytest.skip(f"窗口 run 产物缺失: {WINDOW_WS}")
    src = tmp_path / "tracks_all.jsonl"
    _mk_fullgame(src)
    adapt(src, tmp_path, n_shards=1, keep_full=False)
    out = build_shard(tmp_path / "tracks_shard_00.jsonl",
                      tmp_path / "events_fullgame_empty.json",
                      tmp_path / "ws.jsonl")
    win_rows = _read_jsonl(WINDOW_WS)
    full_rows = _read_jsonl(out)
    assert len(win_rows) == WINDOW_FRAMES, f"窗口 run 应为 {WINDOW_FRAMES} 帧"
    w, g = win_rows[0], full_rows[0]
    # 顶层字段逐项一致(FrameState 同一 schema)
    assert set(w.keys()) == set(g.keys()), \
        f"顶层字段漂移: 窗口{sorted(w.keys())} vs 全场{sorted(g.keys())}"
    for k in ("camera", "game", "ball", "official_stats"):
        assert set(w[k].keys()) == set(g[k].keys()), f"{k} 字段漂移"
    assert set(w["players"][0].keys()) == set(g["players"][0].keys()), \
        "PlayerState 字段漂移"
    assert set(w["players"][0]["pose"].keys()) == set(g["players"][0]["pose"].keys())
    # 时间→frame_id 映射规则一致(int(t*100))
    assert g["frame_id"] == int(g["timestamp"] * 100)
    assert w["frame_id"] == int(w["timestamp"] * 100)
    # player_id/track_id 生成规则一致
    assert all(p["player_id"] == f"track_{p['track_id']}" for p in g["players"])
