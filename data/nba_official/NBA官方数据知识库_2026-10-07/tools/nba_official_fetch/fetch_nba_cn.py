# -*- coding: utf-8 -*-
"""NBA 中国官网(api.nba.cn)官方深度赛场数据爬取器——2026-10-07 建。

数据源 = china.nba.cn/inside-the-game 背后的免签 Web API(官方 Gravity/xFG%/Leverage):
  /nba-web/api/web/inside/config                      站点配置(新闻入口)
  /nba-web/api/web/inside/leader                      当前榜单导语
  /nba-web/api/web/inside/game?date=YYYY-MM-DD        当日比赛(gameId 迭代入口)
  /nba-web/api/web/inside/shot?gameId=                单场两队逐投 shotQuality(官方xFG)
  /nba-web/api/web/inside/def?gameId=                 单场防守数据(仅部分场次有值)
  /nba-web/api/web/inside/gpShot?gameId=&playerId=    单场单球员投篮难度档案
  /nba-web/api/web/inside/season/year                 可用赛季清单
  /nba-web/api/web/inside/season/playerGravity?season=&seasonType=       赛季引力榜(全联盟)
  /nba-web/api/web/inside/season/shotDifficulty?season=&seasonType=      赛季投篮难度榜(全联盟)
  /nba-web/api/web/inside/season/playerLeverage?season=&seasonType=      赛季胜负影响榜(全联盟)

范围令(AGENTS.md): 只做火箭(1610612745) vs 独行侠(1610612742)。
用法(完整路径 Python,见记忆 env-python-path-quirk):
  D:/anaconda3/python.exe tools/nba_official_fetch/fetch_nba_cn.py            # 全量
  D:/anaconda3/python.exe tools/nba_official_fetch/fetch_nba_cn.py --no-dates # 跳过日期迭代(调试)
输出: data/nba_official/nba_cn/  + manifest.jsonl(source_url/retrieved_at 可复核)
"""
import argparse
import csv
import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://api.nba.cn/nba-web/api/web/inside"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36"),
    "Referer": "https://china.nba.cn/",
    "Accept": "application/json, text/plain, */*",
}
HOU, DAL = 1610612745, 1610612742
FOCUS_TEAMS = {HOU, DAL}
TEAM_ABBR = {HOU: "HOU", DAL: "DAL"}


def row_team(row):
    """榜单行的球队判定:TEAMID 字段优先,退化为 logo URL 里的 <ABBR>_logo。"""
    tid = row.get("TEAMID") or row.get("teamId")
    if tid in FOCUS_TEAMS:
        return tid
    blob = json.dumps({k: v for k, v in row.items() if "ogo" in k})
    for tid, abbr in TEAM_ABBR.items():
        if f"/{abbr}_logo" in blob:
            return tid
    return None
# 赛季榜抓取组合:2025-26 常规+季后赛(最近完整赛季),2026-27 季前(当前进行)
SEASON_COMBOS = [
    ("2025-26", "Regular Season"),
    ("2025-26", "Playoffs"),
    ("2026-27", "Preseason"),
]
DATE_RANGES = [
    ("2025-10-01", "2026-06-30"),   # 2025-26 赛季常规赛+季后赛
    ("2026-10-01", dt.date.today().isoformat()),  # 当前季前赛
]
SLEEP = 0.35

ROOT = Path(__file__).resolve().parents[2] / "data" / "nba_official" / "nba_cn"
MANIFEST = ROOT / "manifest.jsonl"


def log(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def fetch(url, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def save(rel, url, payload, subdir=""):
    """落盘原始 JSON + manifest 行。返回 payload(便于直接消费)。"""
    out = ROOT / subdir / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, indent=1)
    out.write_text(body, encoding="utf-8")
    with MANIFEST.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "path": str(out.relative_to(ROOT)).replace("\\", "/"),
            "source_url": url,
            "bytes": len(body.encode("utf-8")),
            "retrieved_at_utc": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        }, ensure_ascii=False) + "\n")
    return payload


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def q(s):
    return urllib.parse.quote(s)


def step_season_boards():
    log("① season/year + 三大赛季榜 × 3 组合")
    years = save("season/year.json", f"{BASE}/season/year", fetch(f"{BASE}/season/year"))
    boards = {}
    for season, stype in SEASON_COMBOS:
        for board in ("playerGravity", "shotDifficulty", "playerLeverage"):
            url = f"{BASE}/season/{board}?season={season}&seasonType={q(stype)}"
            rel = f"season/{board}__{season}__{stype.replace(' ', '')}.json"
            boards[rel] = save(rel, url, fetch(url))
            n = len((boards[rel].get("data") or {}).get("players")
                    or (boards[rel].get("data") or {}).get("shots") or [])
            log(f"   {board} {season} {stype}: {n} 行")
    return boards, years


def step_misc():
    log("② leader + config")
    for name in ("leader", "config"):
        save(f"{name}.json", f"{BASE}/{name}", fetch(f"{BASE}/{name}"))


def daterange(a, b):
    d0 = dt.date.fromisoformat(a)
    d1 = dt.date.fromisoformat(b)
    while d0 <= d1:
        yield d0.isoformat()
        d0 += dt.timedelta(days=1)


def step_games_index(skip_dates=False):
    log("③ 日期迭代 game?date= → 全季比赛索引 + HOU-DAL 交锋筛选")
    matchups, ndates = [], 0
    if skip_dates:
        # 调试模式:只探已知两场,验证链路
        probe = ["2026-01-04", "2026-02-01"]
    else:
        probe = [d for a, b in DATE_RANGES for d in daterange(a, b)]
    for date in probe:
        url = f"{BASE}/game?date={date}"
        try:
            data = fetch(url)
        except Exception as e:  # noqa: BLE001
            log(f"   {date} 失败: {e}")
            continue
        save(f"games/date__{date}.json", url, data)
        ndates += 1
        for g in (data.get("data") or {}).get("games") or []:
            ids = {g.get("homeTeamId"), g.get("awayTeamId")}
            if ids == FOCUS_TEAMS:
                matchups.append(g)
                log(f"   ★ 交锋 {g['gameId']} {g['awayTeamName']}{g['awayTeamScore']}"
                    f" @ {g['homeTeamName']}{g['homeTeamScore']} ({date})")
        time.sleep(SLEEP)
    (ROOT / "houdal").mkdir(parents=True, exist_ok=True)
    (ROOT / "houdal" / "matchups.json").write_text(
        json.dumps(matchups, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"   覆盖 {ndates} 天,交锋 {len(matchups)} 场")
    return matchups


def focus_player_ids():
    """从赛季榜提取两队 NBA 官方 playerId(引力榜含 GV-MP 阈值,并用难度/影响榜补齐)。"""
    ids = {}
    for season, stype in SEASON_COMBOS:
        for board in ("playerGravity", "shotDifficulty", "playerLeverage"):
            rel = f"season/{board}__{season}__{stype.replace(' ', '')}.json"
            p = ROOT / rel
            if not p.exists():
                continue
            data = (load(rel).get("data") or {})
            for row in (data.get("players") or []) + (data.get("shots") or []):
                team = row_team(row)
                pid = row.get("PLAYERID") or row.get("playerId")
                if team in FOCUS_TEAMS and pid:
                    rec = ids.setdefault(str(pid), {
                        "playerId": str(pid),
                        "name": f"{row.get('FIRSTNAME','')}{row.get('LASTNAME','')}",
                        "teamId": team, "sources": []})
                    rec["sources"].append(f"{board}:{season}:{stype}")
    out = ROOT / "houdal" / "player_ids.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(list(ids.values()), ensure_ascii=False, indent=1),
                   encoding="utf-8")
    return list(ids.values())


def step_game_details(matchups):
    log("④ 每场交锋: shot + def + 两队逐球员 gpShot")
    players = focus_player_ids()
    log(f"   两队球员池 {len(players)} 人(取自赛季榜)")
    for g in matchups:
        gid = g["gameId"]
        url = f"{BASE}/shot?gameId={gid}"
        save(f"game_shots/{gid}.json", url, fetch(url))
        durl = f"{BASE}/def?gameId={gid}"
        save(f"game_def/{gid}.json", durl, fetch(durl))  # 旧场次 data 可能为 null,照记
        ok = 0
        for p in players:
            purl = f"{BASE}/gpShot?gameId={gid}&playerId={p['playerId']}"
            try:
                payload = fetch(purl)
            except Exception as e:  # noqa: BLE001
                log(f"   gpShot {gid} {p['playerId']} 失败: {e}")
                continue
            save(f"gpshot/{gid}__{p['playerId']}.json", purl, payload)
            if (payload.get("data") or {}).get("shotList"):
                ok += 1
            time.sleep(SLEEP)
        log(f"   {gid}: gpShot 有逐投数据 {ok}/{len(players)} 人")


def step_summaries(matchups):
    log("⑤ 汇总表: 两队赛季榜切片 + 交锋清单 + 单场投篮难度摘要")
    sdir = ROOT / "summary"
    sdir.mkdir(parents=True, exist_ok=True)
    # 交锋清单
    with (sdir / "houdal_games.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["gameId", "date_hint_from_files", "away", "awayScore", "home",
                    "homeScore", "status"])
        for g in matchups:
            w.writerow([g["gameId"], "", g["awayTeamName"], g["awayTeamScore"],
                        g["homeTeamName"], g["homeTeamScore"], g["status"]])
    # 赛季榜切片(两队)
    for rel, rows_key, key in [
        ("season/playerGravity__2025-26__RegularSeason.json", "players", "引力榜"),
        ("season/shotDifficulty__2025-26__RegularSeason.json", "shots", "投篮难度榜"),
        ("season/playerLeverage__2025-26__RegularSeason.json", "players", "胜负影响榜"),
    ]:
        p = ROOT / rel
        if not p.exists():
            continue
        data = (load(rel).get("data") or {})
        rows = [r for r in (data.get(rows_key) or []) if row_team(r) in FOCUS_TEAMS]
        if not rows:
            continue
        name = rel.split("/")[-1].replace(".json", "")
        out = sdir / f"houdal_{name}.csv"
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        log(f"   {key} 切片 {len(rows)} 行 → {out.name}")
    # 单场逐投摘要
    with (sdir / "houdal_game_shot_summary.csv").open(
            "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["gameId", "teamId", "fgm", "fga", "teamShotQuality",
                    "realShotQuality", "shots_recorded"])
        for g in matchups:
            rel = f"game_shots/{g['gameId']}.json"
            if not (ROOT / rel).exists():
                continue
            for t in ((load(rel).get("data") or {}).get("teams") or []):
                w.writerow([g["gameId"], t.get("teamId"), t.get("fgm"), t.get("fga"),
                            t.get("shotQuality"), t.get("realShotQuality"),
                            len(t.get("shots") or [])])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-dates", action="store_true", help="跳过日期迭代(只探已知交锋日)")
    args = ap.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    log(f"输出目录 {ROOT}")
    step_season_boards()
    step_misc()
    matchups = step_games_index(skip_dates=args.no_dates)
    if not matchups:
        log("!! 未发现交锋场次,后续步骤中止(检查日期范围或接口返回)")
        return 1
    step_game_details(matchups)
    step_summaries(matchups)
    log("全量完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
