# -*- coding: utf-8 -*-
"""真实 CV run → 评测 fixture（总线格式）。

用法（cwd=agent/）:
  python -m eval.make_fixture_from_run --run ../artifacts/runs/<run_id> [--out eval/fixtures/X.json]

忠实转换原则（数据诚实边界进 meta）：
  - events.json → events[]: t 取区间起点；actors 取 [0]（track id）；narrate 按
    策略放大：make 恒 true，shot 在 make 前后 2s 内 true（--faithful 关闭放大）
  - game_state/metrics: 真实 run 未融合计分板/官方数据 → 留空并注明（禁编造）
  - tracks: 每 --track-every 帧抽样，players 只留 id/bbox/conf（court 本 run 未标定）
"""
import argparse
import json
from pathlib import Path

# ── 身份层（球队级）：team_map.json(HSV 三聚类) → 显示名 ──
# 规则: HOU/DAL→「火箭球员/独行侠球员」; REF/未知→不贴标签(保持泛称)。
# 球衣号/人名解析(FTv4 号码头+roster)未建前只到球队级; 绝不把 track id 当号码。
# REF 不贴"球员"标签同时防住事件层 actors 噪声(防"裁判进球"类荒谬解说)。
_TEAM_LABEL = {"HOU": "火箭球员", "DAL": "独行侠球员"}


def _load_teams(run: Path) -> dict:
    p = run / "team_map.json"
    if not p.exists():
        return {}
    tm = json.loads(p.read_text(encoding="utf-8"))
    return {str(k): (v or {}).get("team") for k, v in (tm.get("tracks") or {}).items()
            if isinstance(v, dict)}


def _enrich_display(events: list, teams: dict) -> list:
    for e in events:
        disp = [_TEAM_LABEL.get(teams.get(str(a))) for a in (e.get("actors") or [])]
        e["actors_display"] = disp if any(disp) else None
    return events


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--faithful", action="store_true", help="只保留源 narrate，不做策略放大")
    ap.add_argument("--track-every", type=int, default=25)
    args = ap.parse_args()

    run = Path(args.run)
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    src = json.loads((run / "events.json").read_text(encoding="utf-8"))

    raw_evs = src.get("events", [])
    makes = [e for e in raw_evs if e.get("type") == "make"]
    make_ts = [float(e["t"][0]) for e in makes]

    def pick_narrate(e) -> bool:
        if args.faithful:
            return bool(e.get("narrate"))
        if e.get("type") == "make":
            return True
        if e.get("type") == "shot":
            t0 = float(e["t"][0])
            return any(abs(t0 - mt) <= 2.0 for mt in make_ts)
        return bool(e.get("narrate"))

    events = []
    for i, e in enumerate(raw_evs):
        t = e.get("t")
        t0 = float(t[0]) if isinstance(t, (list, tuple)) else float(t)
        actors = e.get("actors") or []
        if actors and isinstance(actors[0], (list, tuple)):
            actors = [a[0] for a in actors]
        events.append({
            "id": e.get("id") or f"e{i:03d}",
            "type": e.get("type"),
            "t": round(t0, 3),
            "actors": actors,
            "zone": e.get("zone") or None,
            "conf": e.get("conf"),
            "narrate": pick_narrate(e),
        })

    teams = _load_teams(run)
    if teams:
        _enrich_display(events, teams)
        n_lab = sum(1 for e in events if e.get("actors_display"))
        print(f"  identity: team_map {len(teams)} tracks → {n_lab} 事件带球队级显示名")

    tracks = []
    with open(run / "tracks.jsonl", encoding="utf-8") as f:
        for ln, line in enumerate(f):
            if ln % args.track_every:
                continue
            r = json.loads(line)
            tracks.append({
                "frame": r.get("frame"), "t": r.get("t"), "seg_id": r.get("seg_id"),
                "players": [{"id": p.get("id"), "bbox": p.get("bbox"), "conf": p.get("conf")}
                            for p in r.get("players", [])],
            })

    t_vals = [e["t"] for e in events]
    fixture = {
        "meta": {
            "video_id": meta.get("video_id", run.name),
            "fps": meta.get("fps"),
            "src_duration": tracks[-1]["t"] if tracks else (t_vals[-1] if t_vals else 0),
            "analysis_hz": meta.get("analysis_hz"),
            "fixture_src": "cv_run:" + run.name,
            "narrate_policy": "faithful" if args.faithful else "make+shot_near_make",
            "run": {"id": run.name, "badge": "REHEARSAL", "cache_bypass_reason": None,
                    "online_first_pass": False},
        },
        "segments": [],
        "game_state": {"note": "真实 run：计分板源未融合，比分/时钟不可用——解说需明确说数据不可用"},
        "metrics": {"note": "真实 run：官方指标未接入，禁止编造 xFG% 等数字"},
        "tracks": tracks,
        "ball": None,
        "events": events,
    }
    out = Path(args.out) if args.out else Path(__file__).parent / "fixtures" / f"plays_{meta.get('video_id','run')}_real.json"
    out.write_text(json.dumps(fixture, ensure_ascii=False, indent=1), encoding="utf-8")
    narr = sum(1 for e in events if e["narrate"])
    print(f"fixture → {out}")
    print(f"  events={len(events)} narrate={narr} tracks_frames={len(tracks)} "
          f"window={t_vals[0]:.1f}~{t_vals[-1]:.1f}s" if t_vals else "  empty events")


if __name__ == "__main__":
    main()
