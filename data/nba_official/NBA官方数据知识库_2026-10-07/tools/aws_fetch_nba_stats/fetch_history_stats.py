# -*- coding: utf-8 -*-
"""stats.nba.com 历史赛季扩容:2020-21 → 2024-25 五季联盟级数据(89KB×~70 请求)。
覆盖:players base/advanced + 追踪9类 + hustle + clutch + 投篮分区(By Zone)。
用途:现役两队 38 人 2020-2026 六季轨迹(build_digest 消费)。
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_history_stats.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
SEASONS = ["2020-21", "2021-22", "2022-23", "2023-24", "2024-25"]
CLUTCH = {"ClutchTime": "Last 5 Minutes", "AheadBehind": "Ahead or Behind",
          "PointDiff": "5"}


def ds(name, group, path, season, **over):
    return crawler._dataset(name, group, f"{crawler.STATS}/{path}",
                            qs=crawler.make_qs(Season=season, **over))


def main():
    sets = []
    for s in SEASONS:
        tag = s.replace("-", "")
        for mt in ("Base", "Advanced"):
            sets.append(ds(f"hist{tag}_players_{mt.lower()}", f"history_{s}",
                           "leaguedashplayerstats", s, MeasureType=mt))
        for m in crawler.PT_MEASURES:
            sets.append(ds(f"hist{tag}_pt_{m}", f"history_{s}",
                           "leaguedashptstats", s, PtMeasureType=m,
                           PlayerOrTeam="Player"))
        sets.append(ds(f"hist{tag}_hustle", f"history_{s}",
                       "leaguehustlestatsplayer", s))
        sets.append(ds(f"hist{tag}_clutch_L5", f"history_{s}",
                       "leaguedashplayerclutch", s, **CLUTCH))
        sets.append(ds(f"hist{tag}_shotloc_zone", f"history_{s}",
                       "leaguedashplayershotlocations", s, DistanceRange="By Zone"))
    print(f"历史 {len(SEASONS)} 季 × {len(sets)//len(SEASONS)} 数据集 = {len(sets)} 请求")
    crawler.run(sets, OUT, sleep=0.55)
    print("历史赛季扩容完成")


if __name__ == "__main__":
    main()
