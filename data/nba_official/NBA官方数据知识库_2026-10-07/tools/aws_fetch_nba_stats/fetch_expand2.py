# -*- coding: utf-8 -*-
"""官方扩容批 R12:热状态/主客分拆/逐场高级box/火箭季后赛征程/联盟榜(152 请求,断点续跑)。
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_expand2.py
"""
import csv
import json
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
TEAMS = {"1610612745": "hou", "1610612742": "dal"}
MATCHUPS = ["0022500160", "0022500356", "0022500491", "0022500701"]
PLAYOFF_GAMES = ["0042500171", "0042500172", "0042500173", "0042500174",
                 "0042500175", "0042500176"]


def ds(name, group, path, qs=None, params=None, cdn=False, headers=None):
    return crawler._dataset(name, group, f"{crawler.STATS}/{path}",
                            qs=qs, params=params, cdn=cdn, headers=headers)


def game_cdn(gid, season, season_type):
    hdr = dict(crawler.CDN_HEADERS)
    hdr["Referer"] = f"https://www.nba.com/game/x-vs-x-{gid}/box-score"
    sets = [
        crawler._dataset(f"cdn_box_{gid}", f"game_{gid}",
                         f"{crawler.CDN}/liveData/boxscore/boxscore_{gid}.json",
                         headers=hdr, cdn=True),
        crawler._dataset(f"cdn_pbp_{gid}", f"game_{gid}",
                         f"{crawler.CDN}/liveData/playbyplay/playbyplay_{gid}.json",
                         headers=hdr, cdn=True),
    ]
    for tid, tag in ((crawler.HOU, "hou"), (crawler.DAL, "dal")):
        sets.append(crawler._dataset(
            f"shotchart_{gid}_{tag}", f"game_{gid}", f"{crawler.STATS}/shotchartdetail",
            qs=crawler.make_qs(GameID=gid, TeamID=tid, PlayerID="0",
                               ContextMeasure="FGA", Season=season,
                               SeasonType=season_type)))
    return sets


def build():
    sets = []
    ids = []
    for tag in ("hou", "dal"):
        with (OUT / "longform" / f"roster_202627_{tag}.csv").open(encoding="utf-8-sig") as f:
            ids += [r["PLAYER_ID"] for r in csv.DictReader(f) if r.get("PLAYER_ID")]
    for pid in ids:
        sets.append(ds(f"dash_lastn_{pid}", "player_dash",
                       "playerdashboardbylastngames",
                       qs=crawler.make_qs(PlayerID=pid, Measure="Base")))
        sets.append(ds(f"dash_splits_{pid}", "player_dash",
                       "playerdashboardbygeneralsplits",
                       qs=crawler.make_qs(PlayerID=pid, Measure="Base")))
    for tid, tag in TEAMS.items():
        sets.append(ds(f"team_splits_{tag}", "team_dash",
                       "teamdashboardbygeneralsplits",
                       qs=crawler.make_qs(TeamID=tid, Measure="Base")))
        sets.append(ds(f"team_lastn_{tag}", "team_dash",
                       "teamdashboardbylastngames",
                       qs=crawler.make_qs(TeamID=tid, Measure="Base")))
    for gid in MATCHUPS:
        sets.append(ds(f"box_adv_v3_{gid}", f"game_{gid}", "boxscoreadvancedv3",
                       params={"GameId": gid, "StartPeriod": "1",
                               "EndPeriod": "14"}, cdn=True))
        sets.append(ds(f"box_misc_v3_{gid}", f"game_{gid}", "boxscoremiscv3",
                       params={"GameId": gid, "StartPeriod": "1",
                               "EndPeriod": "14"}, cdn=True))
    for gid in PLAYOFF_GAMES:
        sets.extend(game_cdn(gid, "2025-26", "Playoffs"))
    sets.append(ds("league_standings", "standings", "leaguestandingsv3",
                   params={"LeagueID": "00", "Season": "2025-26",
                           "SeasonType": "Regular Season"}, cdn=True))
    sets.append(ds("playoff_series_2526", "standings", "commonplayoffseries",
                   params={"LeagueID": "00", "Season": "2025-26"}))
    return sets


def main():
    sets = build()
    todo = [s for s in sets if not (OUT / "raw" / f"{s['name']}.json").exists()]
    print(f"计划 {len(sets)} | 待抓 {len(todo)}")
    t0 = time.time()
    for i, spec in enumerate(todo):
        crawler.run([spec], OUT, sleep=0.42)
        if (i + 1) % 40 == 0:
            print(f"[进度] {i+1}/{len(todo)} {(time.time()-t0)/60:.1f}min", flush=True)
    print("扩容批完成")


if __name__ == "__main__":
    main()
