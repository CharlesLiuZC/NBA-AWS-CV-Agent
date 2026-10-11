# -*- coding: utf-8 -*-
"""补齐爬取:clutch 榜(球员+球队)、投篮分区(含底角三分,球员+球队)、
2026-27 季前赛全家桶(为 10-10 比赛日)、2026-27 两队名单。
追加进 data/nba_official/nba_stats_local/(同 manifest,不重复已抓的 50 项)。
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_extra.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
CLUTCH = {"ClutchTime": "Last 5 Minutes", "AheadBehind": "Ahead or Behind",
          "PointDiff": "5"}
SHOTLOC = {"DistanceRange": "5ft Range"}


def ds(name, group, path, **over):
    return crawler._dataset(name, group, f"{crawler.STATS}/{path}",
                            qs=crawler.make_qs(**over))


def main():
    sets = []
    # ① 联盟关键时段榜(附件"末节表现")
    sets.append(ds("clutch_player_L5", "season_clutch",
                   "leaguedashplayerclutch", **CLUTCH))
    sets.append(ds("clutch_team_L5", "season_clutch",
                   "leaguedashteamclutch", **CLUTCH))
    # ② 投篮分区(附件"投篮来源·Corner 3";By Zone 含 Left/Right Corner 3 汇总列,
    #    5ft Range 为距离分段档,两档都留)
    for rng in ("By Zone", "5ft Range"):
        tag = "zone" if rng == "By Zone" else "5ft"
        sets.append(ds(f"shotloc_player_{tag}", "season_shooting",
                       "leaguedashplayershotlocations", DistanceRange=rng))
        sets.append(ds(f"shotloc_team_{tag}", "season_shooting",
                       "leaguedashteamshotlocations", DistanceRange=rng))
    # ③ 2026-27 季前赛(当前赛季,10-10 比赛日底料)
    ps = {"Season": "2026-27", "SeasonType": "Pre Season"}
    for mt in ("Base", "Advanced"):
        sets.append(ds(f"ps27_players_{mt.lower()}", "preseason_2026_27",
                       "leaguedashplayerstats", MeasureType=mt, **ps))
        sets.append(ds(f"ps27_teams_{mt.lower()}", "preseason_2026_27",
                       "leaguedashteamstats", MeasureType=mt, **ps))
    for who in ("Player", "Team"):
        for m in crawler.PT_MEASURES:
            sets.append(ds(f"ps27_pt_{who.lower()}_{m}", "preseason_2026_27",
                           "leaguedashptstats", PtMeasureType=m,
                           PlayerOrTeam=who, **ps))
    # ④ 2026-27 两队名单
    import urllib.parse
    for tid, tag in ((crawler.HOU, "hou"), (crawler.DAL, "dal")):
        sets.append(crawler._dataset(
            f"roster_202627_{tag}", "roster", f"{crawler.STATS}/commonteamroster",
            qs=urllib.parse.urlencode({"TeamID": tid, "Season": "2026-27"})))
    print(f"补齐 {len(sets)} 数据集 → {OUT}")
    crawler.run(sets, OUT, sleep=0.6)
    ok = 0
    print("完成")


if __name__ == "__main__":
    main()
