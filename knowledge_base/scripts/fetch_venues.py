# -*- coding: utf-8 -*-
"""25-26 各队主场场馆聚合(ESPN 赛程缓存 venue 字段) -> processed/venues/nba_arenas.md"""
import sys, json, pathlib
from collections import Counter
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import RAW, save_md, log

def main():
    cache = RAW / "espn" / "scoreboard_cache.jsonl"
    team_venue = {}   # abbr -> Counter[(venue_id, name, city, state)]
    venue_games = Counter()
    for line in cache.open(encoding="utf-8"):
        for ev in json.loads(line).get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            v = comp.get("venue") or {}
            if not v.get("fullName"):
                continue
            key = (v.get("id"), v["fullName"],
                   (v.get("address") or {}).get("city", ""), (v.get("address") or {}).get("state", ""))
            venue_games[key] += 1
            cs = comp.get("competitors") or []
            if len(cs) == 2 and not comp.get("neutralSite"):
                home = cs[1]["team"].get("abbreviation")
                team_venue.setdefault(home, Counter())[key] += 1
    lines = ["# NBA 30 队主场场馆（2025-26 赛季, ESPN 赛程数据聚合）", "",
             "> NBA 规则强制所有球场尺寸一致(94x50ft), 场馆差异在设计与容量; 几何见 annotation/court_spec.json", ""]
    for ab, cnt in sorted(team_venue.items(), key=lambda x: -sum(x[1].values())):
        (vid, name, city, state), n = cnt.most_common(1)[0]
        lines.append(f"- **{ab}** — {name}（{city}, {state}）: 主场样本 {n} 场 (venueId={vid})")
    extra = [k for k in venue_games if k not in {c.most_common(1)[0][0] for c in team_venue.values()}]
    if extra:
        lines += ["", "## 中立/非常规场地", ""]
        for k in extra:
            lines.append(f"- {k[1]}（{k[2]}, {k[3]}）: {venue_games[k]} 场")
    save_md("venues", "nba_arenas_2025_26",
            {"domain": "B_venue", "source": "ESPN 公开 API(赛程 venue 字段聚合)",
             "url": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
             "license": "数据事实(内部研究用)", "title": "NBA 30 队主场场馆 2025-26"}, "\n".join(lines))
    log(f"[DONE] arenas={len(venue_games)} teams={len(team_venue)}")

if __name__ == "__main__":
    main()
