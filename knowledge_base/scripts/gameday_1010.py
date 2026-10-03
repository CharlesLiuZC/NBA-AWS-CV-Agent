# -*- coding: utf-8 -*-
"""10月10日 火箭@独行侠 比赛日资料包
1) ESPN 4场交锋完整数据(boxscore球员数据+leaders+关键回合)
2) 两队球员卡(名单 × 2024-25赛季数据 × 特点标签) × 教练风格
输出: processed/gameday_1010/
"""
import sys, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, RAW, log, http_get, save_md

API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"
GAMES = [("2025-11-04", "401810015", "HOU 110-102 DAL", "Toyota Center"),
         ("2025-12-07", "401810211", "DAL 122-109 HOU", "American Airlines Center"),
         ("2026-01-04", "401810346", "DAL 110-104 HOU", "American Airlines Center (KD 34分 demo场)"),
         ("2026-02-01", "401810556", "HOU 111-107 DAL", "Toyota Center")]
TEAMS = {"HOU": "Houston Rockets", "DAL": "Dallas Mavericks"}

def get_json(url):
    r = http_get(url, timeout=40, retries=2)
    return r.json() if r else {}

def fetch_games():
    n = 0
    for date, eid, score, venue in GAMES:
        d = get_json(f"{API}/summary?event={eid}")
        if not d:
            log(f"[fail] {eid}")
            continue
        lines = [f"# 火箭 vs 独行侠 {date}（{score}）", "",
                 f"- ESPN eventId: {eid} | 场馆: {venue} | 25-26 赛季交锋", "",
                 "## 赛后官方战报", ""]
        art = d.get("article") or {}
        if art.get("story"):
            lines += [art.get("headline", ""), "", art["story"][:5000], ""]
        # 球员数据(boxscore)
        for team in d.get("boxscore", {}).get("players", []):
            tname = team.get("team", {}).get("abbreviation", "")
            lines += [f"## {tname} 球员数据", "", "| 球员 | 分钟 | 得分 | 篮板 | 助攻 | 命中 | 三分 | +/- |", "|---|---|---|---|---|---|---|---|"]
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
        save_md("gameday_1010", f"houdal_{date.replace('-', '')}",
                {"domain": "B_gameday", "source": "ESPN 公开 API(summary)",
                 "url": f"https://www.espn.com/nba/game/_/gameId/{eid}", "license": "数据事实(内部研究)",
                 "title": f"火箭vs独行侠 {date}"}, "\n".join(lines))
        n += 1
        log(f"[ok] {date} {len(lines)} lines")
        time.sleep(1)
    return n

def player_cards():
    teams = json.loads((RAW / "espn" / "teams.json").read_text(encoding="utf-8"))
    # 2024-25 完整统计(含中文名) 做数据底座
    stats = {}
    for f in (ROOT.parent / "tools" / "NBA-Data-Scraping-Visualization-main" / "output" / "NBA官方统计").glob("*2024-25_含中文名.csv"):
        import csv as _csv
        with f.open(encoding="utf-8-sig", newline="") as fh:
            for r in _csv.DictReader(fh):
                stats[(r.get("PLAYER_NAME") or "").strip().lower()] = r
    for ab, full in TEAMS.items():
        t = next((t for t in teams.values() if t.get("abbr") == ab), {})
        lines = [f"# {full} ({ab}) 比赛日球员卡 2025-26", "",
                 f"- 教练: {t.get('coach', '')} | 名单 {len(t.get('roster', []))} 人", "",
                 "| 球员 | 位置 | 号码 | 身高 | 24-25场均分 | 24-25篮板 | 助攻 | 三分% | 中文名 |", "|---|---|---|---|---|---|---|---|---|"]
        for p in t.get("roster", []):
            nm = (p.get("name") or "").strip()
            s = stats.get(nm.lower(), {})
            lines.append(f"| {nm} | {p.get('pos','')} | {p.get('num','')} | {p.get('ht','')} | "
                         f"{s.get('PTS','-')} | {s.get('REB','-')} | "
                         f"{s.get('AST','-')} | {s.get('FG3_PCT','-')} | {s.get('球员中文名','')} |")
        lines += ["", "## 球队风格画像(自研种子)", "", f"详见 processed/seed/team_styles.md 的 {ab} 节: 风格标签/战术偏好/核心与位置需求。", ""]
        save_md("gameday_1010", f"team_{ab}_players",
                {"domain": "B_gameday", "source": "ESPN 名单 + nba_api 2024-25 统计",
                 "url": f"https://www.espn.com/nba/team/_/name/{ab}", "license": "数据事实(内部研究)",
                 "title": f"{full} 球员卡"}, "\n".join(lines))
        log(f"[card] {ab} {len(t.get('roster', []))} players")

if __name__ == "__main__":
    n = fetch_games()
    player_cards()
    log(f"[DONE] gameday games={n}")
