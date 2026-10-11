# -*- coding: utf-8 -*-
"""NBA 官方选秀史 + 联合试训(体测)全量抓取。

端点(2026-10-07 实证):
  drafthistory?LeagueID=00              → 不带 Season = 全部历史 8434 行(一次拿全)
  draftcombinestats?LeagueID=00&SeasonYear=YYYY → 联合试训 47 字段(2001 起,78±人/年)
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_draft.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402
import urllib.parse

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
YEARS = [str(y) for y in range(2001, 2027)]  # combine 数据 2001 起(1996 实证为空)


def main():
    sets = []
    sets.append(crawler._dataset(
        "draft_history_alltime", "draft", f"{crawler.STATS}/drafthistory",
        qs=urllib.parse.urlencode({"LeagueID": "00"})))
    for y in YEARS:
        sets.append(crawler._dataset(
            f"combine_{y}", "draft_combine", f"{crawler.STATS}/draftcombinestats",
            qs=urllib.parse.urlencode({"LeagueID": "00", "SeasonYear": y})))
    print(f"选秀/试训 {len(sets)} 请求(全史 1 + 试训 {len(YEARS)} 年)")
    crawler.run(sets, OUT, sleep=0.5)
    print("选秀/试训抓取完成")


if __name__ == "__main__":
    main()
