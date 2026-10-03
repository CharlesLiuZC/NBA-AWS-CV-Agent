# -*- coding: utf-8 -*-
"""HOU-DAL 交锋历史扩季: 2020-21 ~ 2024-25 五季全部常规赛
1) ESPN schedule API 按季拉 HOU 赛程 -> 过滤 vs DAL 的 eventId
2) 逐场 summary(战报+boxscore) -> processed/houdal_history/houdal_<date>.md
3) 汇总各季交锋战绩 -> processed/houdal_history/README.md
"""
import sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
SEASONS = [2021, 2022, 2023, 2024, 2025]  # 2021 = 2020-21 赛季


def get_json(url):
    r = http_get(url, timeout=40, retries=2)
    return r.json() if r else {}


def list_season_games(season):
    """该季 HOU vs DAL 常规赛 -> [(date, eventId, score_str, venue, winner)]"""
    d = get_json(f"{API}/teams/HOU/schedule?season={season}&seasontype=2&limit=130")
    out = []
    for ev in (d.get("events") or []):
        comp = (ev.get("competitions") or [{}])[0]
        comps = comp.get("competitors") or []
        abbrs = {c.get("team", {}).get("abbreviation"): c for c in comps}
        if "DAL" not in abbrs or "HOU" not in abbrs:
            continue
        hou, dal = abbrs["HOU"], abbrs["DAL"]
        try:
            hs, ds = int(hou.get("score", {}).get("displayValue", 0)), int(dal.get("score", {}).get("displayValue", 0))
        except (ValueError, TypeError):
            continue
        if hs == 0 and ds == 0:
            continue
        venue = (comp.get("venue") or {}).get("fullName", "")
        winner = "HOU" if hs > ds else "DAL"
        out.append((ev.get("date", "")[:10], ev.get("id"), f"HOU {hs}-{ds} DAL", venue, winner))
    return out


def fetch_summary(date, eid, score, venue):
    d = get_json(f"{API}/summary?event={eid}")
    if not d:
        log(f"[fail] {eid}")
        return None
    lines = [f"# 火箭 vs 独行侠 {date}（{score}）", "",
             f"- ESPN eventId: {eid} | 场馆: {venue}", ""]
    art = d.get("article") or {}
    if art.get("story"):
        lines += ["## 赛后官方战报", "", art.get("headline", ""), "", art["story"][:4000], ""]
    header = d.get("header") or {}
    for team in (header.get("competitions") or [{}])[0]. get("competitors", []):
        rec = team.get("records", [{}])[0].get("summary", "")
        lines.append(f"- {(team.get('team') or {}).get('displayName','')}: 赛前战绩 {rec}")
    lines.append("")
    for team in d.get("boxscore", {}).get("players", []):
        tname = team.get("team", {}).get("abbreviation", "")
        lines += [f"## {tname} 球员数据", "",
                  "| 球员 | 分钟 | 得分 | 篮板 | 助攻 | 命中 | 三分 | +/- |",
                  "|---|---|---|---|---|---|---|---|"]
        for grp in team.get("statistics", []):
            names = grp.get("names", [])
            for athlete in grp.get("athletes", []):
                a = athlete.get("athlete", {})
                vals = athlete.get("stats", [])
                key = dict(zip(names, vals))
                lines.append(f"| {a.get('displayName','')} | {key.get('minutes','')} | {key.get('points','')} | "
                             f"{key.get('rebounds','')} | {key.get('assists','')} | {key.get('fieldGoalsMade','-')}/{key.get('fieldGoalsAttempted','-')} | "
                             f"{key.get('threePointsMade','-')}/{key.get('threePointsAttempted','-')} | {key.get('plusMinus','')} |")
        lines.append("")
    return "\n".join(lines)


def main():
    all_games = []
    for season in SEASONS:
        games = list_season_games(season)
        log(f"[season] {season - 1}-{season % 100:02d}: {len(games)} 场 HOU-DAL")
        all_games += [(season, *g) for g in games]
        time.sleep(1)
    n = 0
    for season, date, eid, score, venue, winner in sorted(all_games):
        body = fetch_summary(date, eid, score, venue)
        if body:
            save_md("houdal_history", f"houdal_{date.replace('-', '')}",
                    {"domain": "B_gameday", "source": "ESPN 公开 API(schedule+summary)",
                     "url": f"https://www.espn.com/nba/game/_/gameId/{eid}",
                     "license": "数据事实(内部研究)",
                     "title": f"火箭vs独行侠 {date} {score}"}, body)
            n += 1
            log(f"[ok] {date} {score}")
        time.sleep(1.5)
    # 汇总 README
    by_season = {}
    for season, date, eid, score, venue, winner in sorted(all_games):
        by_season.setdefault(season, []).append((date, score, venue, winner))
    lines = ["# HOU-DAL 交锋历史（2020-21 ~ 2024-25 常规赛）", "",
             f"共 {len(all_games)} 场；本目录逐场存档（ESPN summary：战报+boxscore）。", "",
             "25-26 赛季 4 场交锋（2-2）见 processed/gameday_1010/；2005 季后赛 R1 转写见 yt_commentary。", ""]
    for season in SEASONS:
        gs = by_season.get(season, [])
        if not gs:
            continue
        hw = sum(1 for g in gs if g[3] == "HOU")
        lines.append(f"## {season - 1}-{season % 100:02d} 赛季（HOU {hw} - {len(gs) - hw} DAL）")
        lines.append("")
        for date, score, venue, winner in gs:
            lines.append(f"- {date} {score} @ {venue}")
        lines.append("")
    save_md("houdal_history", "README",
            {"domain": "B_gameday", "source": "ESPN 公开 API(schedule)",
             "url": API, "license": "数据事实(内部研究)",
             "title": "HOU-DAL 交锋历史汇总"}, "\n".join(lines))
    log(f"[DONE] houdal_history games={n}")


if __name__ == "__main__":
    main()
