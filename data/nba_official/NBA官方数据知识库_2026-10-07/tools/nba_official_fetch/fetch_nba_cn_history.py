# -*- coding: utf-8 -*-
"""NBA 中国官方历史扩容:2020-10 → 2026-06 全量。

实证边界(2026-10-07):inside 深度数据(引力/xFG/逐投)仅 2025-26 起存在——
旧场次 shot/def/gpShot 返回 data:null(照记,证明"官方没有"而非"没抓")。
本脚本抓:
  ① season/year 全部 6 口径的三榜(补齐 25-26 Preseason/All-Star/PlayIn)
  ② game?date= 2020-10-01 → 2026-06-30 逐日全联盟比赛台账(~2100 天)
  ③ 台账中全部 HOU-DAL 交锋(2020-2026 六季交锋史)+ 每场 shot/def(旧场 null 照记)
输出:data/nba_official/nba_cn/{season/,games_history/,houdal_history/},manifest 追加。
用法:D:/anaconda3/python.exe tools/nba_official_fetch/fetch_nba_cn_history.py [--from YYYY-MM-DD]
"""
import datetime as dt
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fetch_nba_cn import BASE, HEADERS, HOU, DAL, FOCUS_TEAMS, fetch, save, load, log  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "data" / "nba_official" / "nba_cn"
DATE_START = "2020-10-01"
DATE_END = "2026-06-30"
SLEEP = 0.28


def boards_all():
    log("① 全口径三榜(season/year 动态)")
    years = fetch(f"{BASE}/season/year")
    save("season/year.json", f"{BASE}/season/year", years)
    n = 0
    for y in (years.get("data") or []):
        season, stype = y["season"], y["seasonType"]
        for board in ("playerGravity", "shotDifficulty", "playerLeverage"):
            rel = f"season/{board}__{season}__{stype.replace(' ', '')}.json"
            if (ROOT / rel).exists():
                continue
            url = (f"{BASE}/season/{board}?season={season}"
                   f"&seasonType={urllib.parse.quote(stype)}")
            try:
                payload = fetch(url)
            except Exception as e:  # noqa: BLE001
                log(f"   {board} {season} {stype} 失败: {e}")
                continue
            save(rel, url, payload)
            n += 1
            time.sleep(SLEEP)
    log(f"   新增 {n} 张榜(其余已存在)")


def daterange(a, b):
    d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    while d0 <= d1:
        yield d0.isoformat()
        d0 += dt.timedelta(days=1)


def ledger():
    log(f"② 全量比赛台账 {DATE_START} → {DATE_END}")
    gdir = ROOT / "games_history"
    gdir.mkdir(parents=True, exist_ok=True)
    matchups = []
    ndays = ndone = 0
    for date in daterange(DATE_START, DATE_END):
        ndays += 1
        rel = f"games_history/date__{date}.json"
        if (ROOT / rel).exists():
            data = load(rel)
        else:
            url = f"{BASE}/game?date={date}"
            try:
                payload = fetch(url)
            except Exception as e:  # noqa: BLE001
                log(f"   {date} 失败: {e}")
                continue
            save(rel, url, payload)
            data = payload
            time.sleep(SLEEP)
        ndone += 1
        for g in (data.get("data") or {}).get("games") or []:
            ids = {g.get("homeTeamId"), g.get("awayTeamId")}
            if ids == FOCUS_TEAMS:
                g["_date"] = date
                matchups.append(g)
        if ndays % 300 == 0:
            log(f"   进度 {ndone}/{ndays} 天,交锋 {len(matchups)} 场")
    hdir = ROOT / "houdal_history"
    hdir.mkdir(parents=True, exist_ok=True)
    (hdir / "matchups_2020_2026.json").write_text(
        json.dumps(matchups, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"   台账 {ndone} 天,2020-2026 HOU-DAL 交锋共 {len(matchups)} 场")
    return matchups


def matchup_details(matchups):
    log("③ 交锋场次的深度数据(2025-26 前预期 null,照记为证)")
    n_data = 0
    for g in matchups:
        gid = g["gameId"]
        if (ROOT / f"game_shots/{gid}.json").exists():
            n_data += 1
            continue
        for kind in ("shot", "def"):
            url = f"{BASE}/{kind}?gameId={gid}"
            try:
                payload = fetch(url)
            except Exception as e:  # noqa: BLE001
                log(f"   {kind} {gid} 失败: {e}")
                continue
            sub = "game_shots" if kind == "shot" else "game_def"
            save(f"{sub}/{gid}.json", url, payload)
            if (payload.get("data") or {}).get("teams"):
                n_data += 1
            time.sleep(SLEEP)
    log(f"   有深度数据的交锋 {n_data} 场(其余为官方未覆盖的旧场次)")


def main():
    if "--from" in sys.argv:
        global DATE_START
        DATE_START = sys.argv[sys.argv.index("--from") + 1]
    log(f"输出 {ROOT} | 范围 {DATE_START}→{DATE_END}")
    boards_all()
    matchups = ledger()
    matchup_details(matchups)
    log("历史扩容完成")


if __name__ == "__main__":
    main()
