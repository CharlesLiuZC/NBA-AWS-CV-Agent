# -*- coding: utf-8 -*-
"""ESPN 公开 API: 25-26 赛季全量赛程比分/排名/球队名单 -> processed/espn/*.md + kg/raw_espn.json
每场含两队 leaders(得分别/篮板/助攻王) -> 球员单场得分数据。
"""
import sys, time, json, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import RAW, PROC, log, http_get, save_md

API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
OUT_RAW = RAW / "espn"
OUT_RAW.mkdir(parents=True, exist_ok=True)

def get_json(url, retries=3):
    for i in range(retries):
        r = http_get(url, timeout=30, retries=1)
        if r is not None:
            try:
                return r.json()
            except Exception:
                pass
        time.sleep(1.5 * (i + 1))
    return None

def season_days():
    d = datetime.date(2025, 10, 21)
    while d <= datetime.date(2026, 6, 20):
        yield d.strftime("%Y%m%d")
        d += datetime.timedelta(days=1)

def parse_leaders(competitor):
    out = {}
    for l in competitor.get("leaders", []) or []:
        nm = l.get("name")
        for x in l.get("leaders", []) or []:
            a = x.get("athlete") or {}
            out.setdefault(nm, []).append(
                {"athlete": a.get("displayName"), "id": a.get("id"), "val": x.get("displayValue")})
    return out

def main():
    # 1) 逐日赛程+比分+每场最佳(带缓存断点)
    cache_f = OUT_RAW / "scoreboard_cache.jsonl"
    done_days = set()
    if cache_f.exists():
        done_days = {json.loads(l)["date"] for l in cache_f.open(encoding="utf-8")}
    n_games = 0
    with cache_f.open("a", encoding="utf-8") as w:
        for i, ds in enumerate(season_days()):
            if ds in done_days:
                continue
            data = get_json(f"{API}/scoreboard?dates={ds}")
            evs = (data or {}).get("events") or []
            w.write(json.dumps({"date": ds, "events": evs}, ensure_ascii=False) + "\n")
            w.flush()
            n_games += len(evs)
            if i % 20 == 0:
                log(f"[scoreboard] {ds} games+={n_games}")
            time.sleep(0.35)
    log(f"[scoreboard] cached days={len(done_days)} new_games={n_games}")

    # 2) 排名
    st = get_json(f"{API}/standings")
    confs = {}
    for ch in (st or {}).get("children", []):
        cname = ch.get("name", "")
        for e in (ch.get("standings", {}).get("entries") or []):
            team = e.get("team", {})
            stats = {s.get("name"): s.get("value") for s in e.get("stats", []) if s.get("name")}
            confs.setdefault(cname, []).append({
                "team": team.get("displayName"), "abbr": team.get("abbreviation"),
                "wins": stats.get("wins"), "losses": stats.get("losses"),
                "winPct": stats.get("winPercent"), "seed": stats.get("playoffSeed"),
                "pointsFor": stats.get("pointsFor"), "pointsAgainst": stats.get("pointsAgainst")})
    (OUT_RAW / "standings.json").write_text(json.dumps(confs, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[standings] confs={list(confs)}")

    # 3) 球队与名单
    teams_data = get_json(f"{API}/teams")
    teams = {}
    tlist = ((teams_data or {}).get("sports") or [{}])[0].get("leagues", [{}])[0].get("teams", [])
    for t in tlist:
        ti = t.get("team", {})
        tid = ti.get("id")
        teams[tid] = {"id": tid, "abbr": ti.get("abbreviation"), "name": ti.get("displayName"),
                      "city": ti.get("location"), "nick": ti.get("name"), "roster": []}
        time.sleep(0.3)
    for tid, t in teams.items():
        # 25-26 赛季精确名单: core API seasons/2026
        core = get_json(f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/seasons/2026/teams/{tid}/athletes?limit=80")
        items = (core or {}).get("items") or []
        for a in items:
            full = a if a.get("displayName") else None
            if full is None and a.get("$ref"):
                full = get_json(a["$ref"])
                time.sleep(0.12)
            if not full:
                continue
            pos = ((full.get("position") or {}).get("abbreviation")) or ""
            t["roster"].append({"name": full.get("displayName"), "pos": pos,
                                "num": full.get("jersey"), "ht": full.get("displayHeight"),
                                "age": full.get("age")})
        # 教练: v3 roster 端点
        v3 = get_json(f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/teams/{tid}/roster")
        coaches = (v3 or {}).get("coach") or []
        if coaches:
            t["coach"] = (coaches[0].get("firstName", "") + " " + coaches[0].get("lastName", "")).strip()
        log(f"[roster] {t['abbr']}: {len(t['roster'])} players, coach={t.get('coach','?')}")
        time.sleep(0.3)
    (OUT_RAW / "teams.json").write_text(json.dumps(teams, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"[DONE] teams={len(teams)} -> raw/espn/")

if __name__ == "__main__":
    main()
