# -*- coding: utf-8 -*-
"""HOU/DAL 深挖一期(纯本地): 2020-25 六季 HOU/DAL 球员数据 -> processed/hou_dal/season_*.md"""
import sys, csv, glob, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md

P2 = pathlib.Path(r"D:\Desktop\NBA AWS\tools\NBA-Data-Scraping-Visualization-main\output\NBA官方统计")
TEAMS = {"HOU", "DAL"}

def main():
    n = 0
    for f in sorted(glob.glob(str(P2 / "NBA_完整统计_*_含中文名.csv"))):
        season = f.split("_")[-1].replace("含中文名.csv", "").replace(".csv", "")
        rows = [r for r in csv.DictReader(open(f, encoding="utf-8-sig", newline=""))
                if r.get("TEAM_ABBREVIATION") in TEAMS]
        if not rows:
            continue
        for team in TEAMS:
            rs = sorted([r for r in rows if r["TEAM_ABBREVIATION"] == team],
                        key=lambda r: -float(r.get("PTS") or 0))
            lines = [f"# {team} {season} 赛季球员数据（全部球员, 含中文名/高阶）", "",
                     "| 球员中文名 | 英文名 | 年龄 | 场次 | 场均分 | 篮板 | 助攻 | TS% | USG% | 净效率 | PIE |", "|---|---|---|---|---|---|---|---|---|---|---|"]
            for r in rs:
                lines.append(f"| {r.get('球员中文名','')} | {r.get('PLAYER_NAME','')} | {r.get('AGE','')} | {r.get('GP','')} | "
                             f"{r.get('PTS','')} | {r.get('REB','')} | {r.get('AST','')} | {r.get('TS_PCT','')} | "
                             f"{r.get('USG_PCT','')} | {r.get('NET_RATING','')} | {r.get('PIE','')} |")
            save_md("hou_dal", f"houdal_stats_{team}_{season.replace('-', '')}",
                    {"domain": "B_houdal", "source": "nba_api 官方统计(项目2数据集)",
                     "url": "https://stats.nba.com/", "license": "官方公开数据(研究引用)",
                     "title": f"{team} {season} 赛季球员数据"}, "\n".join(lines))
            n += 1
    log(f"[DONE] hou_dal season docs={n}")

if __name__ == "__main__":
    main()
