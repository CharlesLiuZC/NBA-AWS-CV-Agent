# -*- coding: utf-8 -*-
"""viz_pack E2E 夹具生成器 — 真实转播帧 + 人工小金标 → 可视化包端到端自检。

模式与 ADR-0002/ADR-0005 一致:人工标定(不充当验收基准,只做管线自检);
meta.badge=REHEARSAL + cache_bypass_reason 如实登记,不冒充 CV 实测。

流程:真实视频(T0-T1 窗口) → 人工坐标表 → tracks/events/team_map/meta 夹具
      → world_model.state_builder(唯一 writer)→ worldstate.jsonl
之后:python -m viz_pack facts --run-dir <out>  → 可视化包
      python -m viz_pack compose --pack <pack> --video <video> → 真实帧预览

用法(仓库根):
  python tools/make_vizpack_e2e_fixture.py --video <真实比赛.mp4> [--t0 637.0 --t1 639.0]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# ── 人工小金标:罚球场景静态站位(1280x720 目视读数 ×1.5 → 1920x1080) ──────────
# (track_id, team, [x,y]@1920 系, 标签说明)
_PLAYERS = [
    (1, "HOU", (1152, 656), "FT shooter"),
    (2, "REF", (626, 393), "ref under basket"),
    (3, "unknown", (533, 702), "GSW #28"),
    (4, "HOU", (620, 717), "HOU #28"),
    (5, "unknown", (768, 732), "GSW #3"),
    (6, "HOU", (840, 530), "HOU #17"),
    (7, "unknown", (725, 516), "GSW paint"),
    (8, "REF", (1029, 863), "ref #61"),
    (9, "HOU", (1028, 712), "HOU #4 (walking)"),
]
# 唯一运动目标:#9 沿 x 线性走动(其余罚球站位静止,±3px 抖动=读数噪声)
_WALK = {9: [(637.0, 1028), (637.5, 1020), (638.0, 1004), (638.5, 942), (639.0, 880)]}


def _kpts17(x: float, y: float) -> list:
    """由脚点合成最小 COCO-17(0/5/6/11/12/15/16 有效,其余零)。"""
    k = [[0.0, 0.0, 0.0]] * 17
    k[0] = [x, y - 95, 0.9]
    k[5] = [x - 10, y - 75, 0.9]
    k[6] = [x + 10, y - 75, 0.9]
    k[11] = [x - 9, y - 40, 0.9]
    k[12] = [x + 9, y - 40, 0.9]
    k[15] = [x - 8, y, 0.9]
    k[16] = [x + 8, y, 0.9]
    return k


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--t0", type=float, default=637.0)
    ap.add_argument("--t1", type=float, default=639.0)
    ap.add_argument("--out", default=str(ROOT / "artifacts" / "vizpacks_e2e" / "run_ft_fixture"))
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    times = [a.t0 + i * 0.5 for i in range(int(round((a.t1 - a.t0) / 0.5)) + 1)]

    tracks = []
    for t in times:
        players = []
        for tid, _team, (x, y), _label in _PLAYERS:
            if tid in _WALK:
                m = dict(_WALK[tid])
                x = m.get(round(t, 2), m[round(a.t1, 2)])
            else:
                x = x + (hash((tid, round(t, 1))) % 7 - 3)  # 确定性读数抖动
            players.append({"id": tid, "bbox": [x - 25, y - 130, x + 25, y + 10],
                            "conf": 0.9, "kpts17": _kpts17(x, y)})
        tracks.append({"frame": int(round(t * 25)), "t": round(t, 2), "seg_id": 0,
                       "wall_ms": t * 1000, "players": players,
                       "queue_dropped": 0, "cut": False, "stale": False})
    (out / "tracks.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in tracks) + "\n", encoding="utf-8")

    events = {"schema_version": "0.1", "events": [
        {"id": "ev_ft_shot", "type": "shot", "t": [638.2],
         "actors": [[0, 0, 1]], "zone": "free_throw", "conf": 0.85},
    ]}
    (out / "events.json").write_text(json.dumps(events, ensure_ascii=False), encoding="utf-8")

    team_map = {"tracks": {str(tid): {"team": team} for tid, team, _, _ in _PLAYERS}}
    (out / "team_map.json").write_text(json.dumps(team_map, ensure_ascii=False), encoding="utf-8")

    meta = {"run_id": out.name, "video_id": "manual_gold_fixture", "video_path": str(Path(a.video).resolve()),
            "badge": "REHEARSAL", "online_first_pass": False,
            "cache_bypass_reason": "manual_gold_fixture_e2e_vizpack",
            "fps": 25.0, "analysis_hz": 2.0, "imgsz": 0, "stride": 1,
            "pacing": "asap", "drop_policy": "drop_oldest", "tracker": "manual",
            "model": "manual-gold-fixture", "device": "cpu", "ultralytics_ver": "",
            "scene_cut_impl": "", "schema_version": "0.1", "started_at": 0.0}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    # 唯一 writer 产 worldstate(与真实管线同一条代码路径)
    r = subprocess.run([sys.executable, str(ROOT / "world_model" / "state_builder.py"),
                        "--run-dir", str(out)], check=False)
    if r.returncode != 0:
        return r.returncode
    print(f"[fixture] ✅ {out}(worldstate.jsonl 由唯一 writer 产出)")
    print(f"[fixture] 下一步: python -m viz_pack facts --run-dir {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
