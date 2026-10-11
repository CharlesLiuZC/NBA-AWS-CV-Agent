# -*- coding: utf-8 -*-
"""stats.nba.com / cdn.nba.com 官方数据爬虫(2026-10-07 三大破解后的终版)。

破解记录(本机 curl_cffi impersonate=chrome124 实证):
  ① TLS 指纹:Akamai 黑洞 python urllib(超时)与 AWS 数据中心 IP;Chrome 指纹+家宽=200
  ② ISTRound 参数:2024 起必填,缺它 leaguedash* 全族 500(而非 400)
  ③ 追踪端点改名:leaguedashplayerptmeasure → leaguedashptstats(PlayerOrTeam+PtMeasureType);
     Touches 已并入 Possessions
  ④ 逐场 box/pbp 正穴 = cdn.nba.com liveData(Referer 须挂比赛页);stats v2 box 返回空表
输出(out_dir 下): raw/<dataset>.json + longform/<dataset>.csv + manifest.jsonl
"""
import datetime as dt
import json
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

STATS = "https://stats.nba.com/stats"
CDN = "https://cdn.nba.com/static/json"
HOU, DAL = "1610612745", "1610612742"
SEASON = "2025-26"
PT_MEASURES = ["Drives", "SpeedDistance", "CatchShoot", "PullUpShot", "Passing",
               "Possessions", "Defense", "Rebounding", "Efficiency"]  # Touches已并入Possessions

BASE_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nba.com/stats/",
    "Origin": "https://www.nba.com",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}
CDN_HEADERS = {
    "User-Agent": BASE_HEADERS["User-Agent"],
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nba.com/",
}

# 2026 版 stats.nba.com 完整参数模板(浏览器 XHR 抓取实证;ISTRound 缺失即 500)
TEMPLATE = {
    "College": "", "Conference": "", "Country": "", "DateFrom": "", "DateTo": "",
    "Division": "", "DraftPick": "", "DraftYear": "", "GameScope": "",
    "GameSegment": "", "Height": "", "ISTRound": "", "LastNGames": "0",
    "LeagueID": "00", "Location": "", "MeasureType": "Base", "Month": "0",
    "OpponentTeamID": "0", "Outcome": "", "PORound": "0", "PaceAdjust": "N",
    "PerMode": "PerGame", "Period": "0", "PlayerExperience": "",
    "PlayerPosition": "", "PlusMinus": "N", "Rank": "N", "Season": SEASON,
    "SeasonSegment": "", "SeasonType": "Regular Season", "ShotClockRange": "",
    "StarterBench": "", "TeamID": "0", "VsConference": "", "VsDivision": "",
    "Weight": "",
}


def make_qs(**over):
    d = dict(TEMPLATE)
    d.update(over)
    return urllib.parse.urlencode(d, safe="")


def _dataset(name, group, url, params=None, qs=None, headers=None, cdn=False):
    """qs=预拼查询串(优先);params=dict(由 fetch_one 拼,空值自动剔除)。"""
    return {"name": name, "group": group, "url": url, "params": params or {},
            "qs": qs, "headers": headers or dict(CDN_HEADERS if cdn else BASE_HEADERS),
            "cdn": cdn}


def season_datasets():
    ds = []
    for mt in ("Base", "Advanced"):
        ds.append(_dataset(f"players_{mt.lower()}", "season", f"{STATS}/leaguedashplayerstats",
                           qs=make_qs(MeasureType=mt)))
    for mt in ("Base", "Advanced"):
        ds.append(_dataset(f"teams_{mt.lower()}", "season", f"{STATS}/leaguedashteamstats",
                           qs=make_qs(MeasureType=mt)))
    # 追踪数据(ptstats 新端点;PerGame)
    for who in ("Player", "Team"):
        tag = who.lower()
        for m in PT_MEASURES:
            ds.append(_dataset(f"pt_{tag}_{m}", "season_tracking", f"{STATS}/leaguedashptstats",
                               qs=make_qs(PtMeasureType=m, PlayerOrTeam=who)))
    ds.append(_dataset("hustle_player", "season_hustle", f"{STATS}/leaguehustlestatsplayer",
                       qs=make_qs()))
    ds.append(_dataset("defend_player", "season_defense", f"{STATS}/leaguedashptdefend",
                       qs=make_qs(PerMode="PerGame", DefenderCategory="Overall")))
    ds.append(_dataset("lineups_advanced", "season_lineups", f"{STATS}/leaguedashlineups",
                       qs=make_qs(MeasureType="Advanced", PerMode="Totals", GroupQuantity="5")))
    ds.append(_dataset("gamelog_teams_rs", "schedule", f"{STATS}/leaguegamelog",
                       qs=make_qs(PlayerOrTeam="T")))
    ds.append(_dataset("gamelog_teams_po", "schedule", f"{STATS}/leaguegamelog",
                       qs=make_qs(PlayerOrTeam="T", SeasonType="Playoffs")))
    for tid, tag in ((HOU, "hou"), (DAL, "dal")):
        ds.append(_dataset(f"roster_{tag}", "roster", f"{STATS}/commonteamroster",
                           qs=urllib.parse.urlencode(
                               {"TeamID": tid, "Season": SEASON,
                                "SeasonType": "Regular Season"})))
    ds.append(_dataset("allplayers", "roster", f"{STATS}/commonallplayers",
                       qs=urllib.parse.urlencode(
                           {"LeagueID": "00", "Season": SEASON,
                            "IsOnlyCurrentSeason": "1"})))
    return ds


def game_datasets(games):
    """games: [{gameId, date, matchup, seasonType?}] HOU-DAL 交锋。"""
    ds = []
    for g in games:
        gid = g["gameId"]
        # cdn liveData 正穴:Referer 必须挂比赛页
        hdr = dict(CDN_HEADERS)
        hdr["Referer"] = f"https://www.nba.com/game/dal-vs-hou-{gid}/box-score"
        ds.append(_dataset(f"cdn_box_{gid}", f"game_{gid}",
                           f"{CDN}/liveData/boxscore/boxscore_{gid}.json",
                           headers=hdr, cdn=True))
        ds.append(_dataset(f"cdn_pbp_{gid}", f"game_{gid}",
                           f"{CDN}/liveData/playbyplay/playbyplay_{gid}.json",
                           headers=hdr, cdn=True))
        for tid, tag in ((HOU, "hou"), (DAL, "dal")):
            ds.append(_dataset(f"shotchart_{gid}_{tag}", f"game_{gid}",
                               f"{STATS}/shotchartdetail",
                               qs=make_qs(GameID=gid, TeamID=tid, PlayerID="0",
                                          ContextMeasure="FGA",
                                          SeasonType=g.get("seasonType",
                                                           "Regular Season"))))
        # stats v2 box 留证(2026 多返回空表,cdn 为准)
        ds.append(_dataset(f"box_trad_{gid}", f"game_{gid}",
                           f"{STATS}/boxscoretraditionalv2",
                           qs=urllib.parse.urlencode(
                               {"GameID": gid, "StartPeriod": "1", "EndPeriod": "14",
                                "RangeType": "0", "StartRange": "0", "EndRange": "0",
                                "LeagueID": "00", "Season": SEASON,
                                "SeasonType": "Regular Season"})))
    return ds


_CFFI = None


def _cffi():
    """curl_cffi(Chrome TLS 指纹)懒加载——Akamai 对 python 指纹/数据中心 IP 直接黑洞。"""
    global _CFFI
    if _CFFI is None:
        try:
            from curl_cffi import requests as cr
            _CFFI = cr
        except Exception:  # noqa: BLE001
            _CFFI = False
    return _CFFI or None


def fetch_one(spec, timeout=30, retries=3):
    if spec.get("qs"):
        url = spec["url"] + "?" + spec["qs"]
    else:
        qs = urllib.parse.urlencode(
            {k: v for k, v in (spec.get("params") or {}).items() if v is not None})
        url = spec["url"] + (("?" + qs) if qs else "")
    imp = _cffi()
    last = None
    for i in range(retries):
        if imp:
            try:
                r = None
                for impersonate in ("chrome124", "chrome"):
                    try:
                        r = imp.get(url, headers=spec["headers"], timeout=timeout,
                                    impersonate=impersonate, allow_redirects=True)
                        break
                    except Exception as e:  # noqa: BLE001
                        last = f"cffi({impersonate}) {type(e).__name__}: {str(e)[:150]}"
                if r is not None:
                    if r.status_code < 400:
                        return url, r.status_code, r.json(), None
                    # 4xx 不盲重试,交 agent loop 修
                    return url, r.status_code, None, f"HTTP {r.status_code}: {r.text[:200]}"
            except Exception as e:  # noqa: BLE001 (r.json() 解析失败等)
                last = f"cffi {type(e).__name__}: {str(e)[:150]}"
            time.sleep(2 * (i + 1) + random.random())
            continue
        try:
            req = urllib.request.Request(url, headers=spec["headers"])
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
                return url, r.status, json.loads(body), None
        except urllib.error.HTTPError as e:
            snippet = ""
            try:
                snippet = e.read().decode("utf-8", "replace")[:200]
            except Exception:  # noqa: BLE001
                pass
            return url, e.code, None, f"HTTP {e.code}: {snippet}"
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
            time.sleep(2 * (i + 1) + random.random())
    return url, 0, None, last


def primary_table(payload):
    """stats.nba.com resultSets[0] → (headers, rows);cdn JSON 原样(None 标记)。
    shotlocations 家族 resultSets 是单对象(dict)而非数组——兼容两者。"""
    sets = (payload or {}).get("resultSets") or []
    if not sets:
        return None, None
    rs = sets[0] if isinstance(sets, list) else sets
    return rs.get("headers") or [], rs.get("rowSet") or []


def flatten_shotloc_headers(rs):
    """shotlocations 家族表头是 [分组dict, 列dict] 嵌套(columnSpan 语义),
    直接写 CSV 会得到 dict 字符串表头且 FGM/FGA/FG_PCT 重复无区分——
    展开为 <分区>_<统计> 语义化表头,Agent 可直接读。"""
    cats = rs["headers"][0]           # SHOT_CATEGORY 分组
    cols = rs["headers"][-1]          # 明细列(FGM/FGA/FG_PCT × N)
    skip = cats.get("columnsToSkip", 0)
    span = cats.get("columnSpan", 3)
    names = cats.get("columnNames", [])
    flat = cols.get("columnNames", [])[:skip]
    for i, zone in enumerate(names):
        for stat in cols.get("columnNames", [])[skip + i * span: skip + (i + 1) * span]:
            flat.append(f"{zone}_{stat}")
    return flat


def run(datasets, out_dir, sleep=0.6, manifest_name="manifest.jsonl"):
    out = Path(out_dir)
    (out / "raw").mkdir(parents=True, exist_ok=True)
    (out / "longform").mkdir(parents=True, exist_ok=True)
    results = {}
    for spec in datasets:
        url, status, payload, err = fetch_one(spec)
        headers, rows = primary_table(payload) if payload else (None, None)
        ok = bool(payload is not None and (spec.get("cdn") or rows is not None))
        results[spec["name"]] = {
            "status": status, "ok": ok, "n_rows": len(rows) if rows else 0,
            "error": err, "url": url}
        if payload is not None:
            (out / "raw" / f"{spec['name']}.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            if headers:
                import csv
                sets_ = payload.get("resultSets") or []
                rs0 = sets_[0] if isinstance(sets_, list) else sets_
                hdr_flat = headers
                if headers and not all(isinstance(h, str) for h in headers):
                    hdr_flat = flatten_shotloc_headers(rs0)
                with (out / "longform" / f"{spec['name']}.csv").open(
                        "w", newline="", encoding="utf-8-sig") as f:
                    w = csv.writer(f)
                    w.writerow(hdr_flat)
                    w.writerows(rows)
        with (out / manifest_name).open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "dataset": spec["name"], "group": spec["group"], "source_url": url,
                "http_status": status, "ok": ok, "n_rows": len(rows) if rows else 0,
                "error": err, "retrieved_at_utc":
                    dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }, ensure_ascii=False) + "\n")
        print(f"[crawler] {spec['name']}: http={status} rows={len(rows) if rows else 0}"
              f"{' ERR ' + str(err)[:120] if err else ''}", flush=True)
        time.sleep(sleep)
    return results


def find_matchups(out_dir):
    """从已落盘的 leaguegamelog 找 HOU-DAL 交锋(常规赛+季后赛)。"""
    games = []
    p = Path(out_dir) / "raw"
    for name, stype in (("gamelog_teams_rs", "Regular Season"),
                        ("gamelog_teams_po", "Playoffs")):
        f = p / f"{name}.json"
        if not f.exists():
            continue
        headers, rows = primary_table(json.loads(f.read_text(encoding="utf-8")))
        if not rows:
            continue
        idx = {h: i for i, h in enumerate(headers)}
        for r in rows:
            team_id = str(r[idx.get("TEAM_ID", 0)])
            matchup = str(r[idx.get("MATCHUP", 1)])
            if team_id in (HOU, DAL) and ("vs. DAL" in matchup or "@ DAL" in matchup
                                          or "vs. HOU" in matchup or "@ HOU" in matchup):
                games.append({
                    "gameId": str(r[idx.get("GAME_ID", 2)]),
                    "date": r[idx.get("GAME_DATE", 3)],
                    "matchup": matchup, "seasonType": stype,
                    "team_id": team_id})
    seen, uniq = set(), []
    for g in games:
        if g["gameId"] not in seen:
            seen.add(g["gameId"])
            uniq.append(g)
    return uniq
