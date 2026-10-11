# -*- coding: utf-8 -*-
"""stats.nba.com 全量补全批(~440 请求,可断点续跑:raw 已存在即跳过)。

范围(历史起点 2026-10-07 实测):
  传统 Base/Advanced(球员+球队) 1996-97 起 | 追踪 9 类 2013-14 起(球员;球队 2020-21 起)
  hustle 2016-17 起 | clutch 1996-97 起 | 投篮分区 By Zone 1996-97 起(球员;球队近5季)
  打法 offensive Player 2015-16 起 | 2025-26 Playoffs 口径 | 当季剩余(team hustle/防守打法/ptdefend 档)
  现役 38 人生涯卡 playercareerstats
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_bulk_all.py
"""
import csv
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402
import urllib.parse

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
CLUTCH = {"ClutchTime": "Last 5 Minutes", "AheadBehind": "Ahead or Behind",
          "PointDiff": "5"}
PLAYTYPES = ['Isolation', 'PRBallHandler', 'PRRollMan', 'Postup', 'Spotup',
             'Transition', 'Handoff', 'OffScreen', 'Cut', 'OffRebound']
TRAD = [f"{y}-{str(y+1)[2:]}" for y in range(1996, 2020)]      # 1996-97..2019-20
TRACK = [f"{y}-{str(y+1)[2:]}" for y in range(2013, 2020)]     # 2013-14..2019-20
RECENT = [f"{y}-{str(y+1)[2:]}" for y in range(2020, 2025)]    # 2020-21..2024-25
PT_SEASONS = [f"{y}-{str(y+1)[2:]}" for y in range(2015, 2025)]  # 2015-16..2024-25


def ds(name, group, path, **over):
    return crawler._dataset(name, group, f"{crawler.STATS}/{path}",
                            qs=crawler.make_qs(**over))


def pt_ds(name, group, playtype, who, season, grouping="offensive"):
    q = urllib.parse.urlencode({
        "LeagueID": "00", "PerMode": "PerGame", "PlayType": playtype,
        "PlayerOrTeam": who, "SeasonType": "Regular Season",
        "SeasonYear": season, "TypeGrouping": grouping})
    return crawler._dataset(name, group, f"{crawler.STATS}/synergyplaytypes", qs=q)


def build_sets():
    sets = []
    for s in TRAD:
        tag = s.replace("-", "")
        for mt in ("Base", "Advanced"):
            sets.append(ds(f"hist{tag}_players_{mt.lower()}", f"history_{s}",
                           "leaguedashplayerstats", Season=s, MeasureType=mt))
            sets.append(ds(f"hist{tag}_teams_{mt.lower()}", f"history_{s}",
                           "leaguedashteamstats", Season=s, MeasureType=mt))
    for s in TRACK:
        tag = s.replace("-", "")
        for m in crawler.PT_MEASURES:
            sets.append(ds(f"hist{tag}_pt_{m}", f"history_{s}",
                           "leaguedashptstats", Season=s, PtMeasureType=m,
                           PlayerOrTeam="Player"))
    for s in RECENT:
        tag = s.replace("-", "")
        for m in crawler.PT_MEASURES:
            sets.append(ds(f"hist{tag}_pt_team_{m}", f"history_{s}",
                           "leaguedashptstats", Season=s, PtMeasureType=m,
                           PlayerOrTeam="Team"))
        sets.append(ds(f"hist{tag}_hustle_team", f"history_{s}",
                       "leaguehustlestatsteam", Season=s))
        sets.append(ds(f"hist{tag}_shotloc_team_zone", f"history_{s}",
                       "leaguedashteamshotlocations", Season=s,
                       DistanceRange="By Zone"))
    for s in [f"{y}-{str(y+1)[2:]}" for y in range(1996, 2020)]:
        tag = s.replace("-", "")
        sets.append(ds(f"hist{tag}_clutch_L5", f"history_{s}",
                       "leaguedashplayerclutch", Season=s, **CLUTCH))
        sets.append(ds(f"hist{tag}_shotloc_zone", f"history_{s}",
                       "leaguedashplayershotlocations", Season=s,
                       DistanceRange="By Zone"))
    for y in range(2016, 2020):  # hustle 球员 2016-17..2019-20
        s = f"{y}-{str(y+1)[2:]}"
        sets.append(ds(f"hist{s.replace('-', '')}_hustle", f"history_{s}",
                       "leaguehustlestatsplayer", Season=s))
    for s in PT_SEASONS:
        for pt in PLAYTYPES:
            sets.append(pt_ds(f"histpt_{s.replace('-', '')}_{pt}",
                              f"history_playtypes_{s}", pt, "P", s))
    # 2025-26 Playoffs 口径
    for mt in ("Base", "Advanced"):
        sets.append(ds(f"po2526_players_{mt.lower()}", "playoffs_2025_26",
                       "leaguedashplayerstats", SeasonType="Playoffs",
                       MeasureType=mt))
    for m in crawler.PT_MEASURES:
        sets.append(ds(f"po2526_pt_{m}", "playoffs_2025_26",
                       "leaguedashptstats", SeasonType="Playoffs",
                       PtMeasureType=m, PlayerOrTeam="Player"))
    sets.append(ds("po2526_clutch_L5", "playoffs_2025_26",
                   "leaguedashplayerclutch", SeasonType="Playoffs", **CLUTCH))
    for pt in PLAYTYPES:
        q = urllib.parse.urlencode({
            "LeagueID": "00", "PerMode": "PerGame", "PlayType": pt,
            "PlayerOrTeam": "P", "SeasonType": "Playoffs",
            "SeasonYear": "2025-26", "TypeGrouping": "offensive"})
        sets.append(crawler._dataset(
            f"po2526_pt_{pt}", "playoffs_2025_26",
            f"{crawler.STATS}/synergyplaytypes", qs=q))
    # 当季剩余
    sets.append(ds("hustle_team", "season_hustle", "leaguehustlestatsteam"))
    sets.append(ds("defend_player_2p", "season_defense", "leaguedashptdefend",
                   PerMode="PerGame", DefenderCategory="2Pointers"))
    sets.append(ds("defend_player_pos", "season_defense", "leaguedashptdefend",
                   PerMode="PerGame", DefenderCategory="ByPosition"))
    for pt in PLAYTYPES:
        for who, tag in (("P", "player"), ("T", "team")):
            sets.append(pt_ds(f"playtype_d_{tag}_{pt}", "season_playtype_def",
                              pt, who, "2025-26", grouping="defensive"))
    # 现役 38 人生涯卡
    for tid_file, tag in (("hou", "hou"), ("dal", "dal")):
        f = OUT / "longform" / f"roster_202627_{tag}.csv"
        if not f.exists():
            continue
        with f.open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                pid = r.get("PLAYER_ID")
                if not pid:
                    continue
                sets.append(crawler._dataset(
                    f"career_{pid}", "career", f"{crawler.STATS}/playercareerstats",
                    qs=urllib.parse.urlencode(
                        {"PlayerID": pid, "LeagueID": "00", "PerMode": "Totals"})))
    return sets


def main():
    sets = build_sets()
    todo = [s for s in sets if not (OUT / "raw" / f"{s['name']}.json").exists()]
    print(f"计划 {len(sets)} | 待抓 {len(todo)}(已存在跳过)")
    t0 = time.time()
    for i, spec in enumerate(todo):
        crawler.run([spec], OUT, sleep=0.45)
        if (i + 1) % 50 == 0:
            r = time.time() - t0
            print(f"[进度] {i+1}/{len(todo)} | {r/60:.1f}min | 预计共 "
                  f"{r/(i+1)*len(todo)/60:.1f}min", flush=True)
    print("全量批完成")


if __name__ == "__main__":
    main()
