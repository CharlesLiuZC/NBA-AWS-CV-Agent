# -*- coding: utf-8 -*-
"""2020-2026 全部 25 场 HOU-DAL 交锋的逐场官方数据(cdn liveData box/pbp + 逐投图)。
Referer 按主客拼 slug(<away>-vs-<home>-<gameId>);cdn 对 2016 前场次可能 404——照记为证。
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_games_history.py
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
CN = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_cn")
ABBR = {1610612745: "hou", 1610612742: "dal"}


def main():
    ms = json.loads((CN / "houdal_history" / "matchups_2020_2026.json")
                    .read_text(encoding="utf-8"))
    print(f"交锋 {len(ms)} 场")
    sets = []
    for g in ms:
        gid = g["gameId"]
        away, home = ABBR.get(g.get("awayTeamId")), ABBR.get(g.get("homeTeamId"))
        if not away or not home:
            continue
        slug = f"{away}-vs-{home}-{gid}"
        hdr = dict(crawler.CDN_HEADERS)
        hdr["Referer"] = f"https://www.nba.com/game/{slug}/box-score"
        season_type = "Playoffs" if gid.startswith("004") else "Regular Season"
        season = ("2020-21" if gid[3:5] == "20" else
                  f"20{gid[3:5]}-{str(int(gid[3:5]) + 1)[-2:]}")
        sets.append(crawler._dataset(
            f"cdn_box_{gid}", f"game_{gid}",
            f"{crawler.CDN}/liveData/boxscore/boxscore_{gid}.json",
            headers=hdr, cdn=True))
        sets.append(crawler._dataset(
            f"cdn_pbp_{gid}", f"game_{gid}",
            f"{crawler.CDN}/liveData/playbyplay/playbyplay_{gid}.json",
            headers=hdr, cdn=True))
        for tid, tag in ((crawler.HOU, "hou"), (crawler.DAL, "dal")):
            sets.append(crawler._dataset(
                f"shotchart_{gid}_{tag}", f"game_{gid}",
                f"{crawler.STATS}/shotchartdetail",
                qs=crawler.make_qs(GameID=gid, TeamID=tid, PlayerID="0",
                                   ContextMeasure="FGA", Season=season,
                                   SeasonType=season_type)))
    todo = [s for s in sets if not (OUT / "raw" / f"{s['name']}.json").exists()]
    print(f"计划 {len(sets)} | 待抓 {len(todo)}(含已抓 4 场跳过)")
    crawler.run(todo, OUT, sleep=0.4)
    print("交锋史逐场完成")


if __name__ == "__main__":
    main()
