# -*- coding: utf-8 -*-
"""生成 Agent 友好的 digest 层:data/nba_official/digest/。

背景:raw/*.json 是单行压缩+列式 resultSets(留痕/重放层,Agent 勿直读);
longform/*.csv 行式但联盟全量 582 行、最多 69 列(Agent 读得动但浪费 token)。
digest 层=两队(HOU/DAL)过滤+核心列精选+行式 dict+indent=2,KB 级,
每文件带 meta(source/season/retrieved_at)可溯源。解说 Agent/RAG 挂这层。

用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/build_digest.py
"""
import csv
import datetime as dt
import json
from pathlib import Path

ROOT = Path(r"D:\Desktop\NBA AWS\data\nba_official")
LF = ROOT / "nba_stats_local" / "longform"
CN = ROOT / "nba_cn"
DIG = ROOT / "digest"
TEAMS = ("HOU", "DAL")


def read_csv(name):
    with (LF / f"{name}.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def pick(row, keys):
    """按候选关键词取列(存在才取),返回语义化 dict。"""
    return {k: row[k] for k in keys if k in row and row[k] != ""}


def dump(name, source, rows, note=""):
    out = {
        "meta": {
            "source": source, "season": "2025-26 Regular Season",
            "teams": list(TEAMS), "n_rows": len(rows),
            "note": note,
            "retrieved_at": dt.datetime.now(dt.timezone.utc)
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "rows": rows,
    }
    p = DIG / f"{name}.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  {name}.json: {len(rows)} 行 ← {source}")
    return p


def from_stats(name, source, wanted):
    rows = [pick(r, wanted) for r in read_csv(name)
            if r.get("TEAM_ABBREVIATION") in TEAMS]
    rows = [r for r in rows if r.get("PLAYER_NAME")]
    return dump(name.replace("pt_player_", "tracking_").replace(
        "ps27_players_", "ps27_"), source, rows)


def main():
    DIG.mkdir(parents=True, exist_ok=True)
    print("① 赛季传统/高级")
    from_stats("players_base", "stats.nba.com/leaguedashplayerstats Base",
               ["PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "MIN", "PTS", "REB",
                "AST", "STL", "BLK", "TOV", "FG_PCT", "FG3_PCT", "FT_PCT"])
    from_stats("players_advanced", "stats.nba.com/leaguedashplayerstats Advanced",
               ["PLAYER_NAME", "TEAM_ABBREVIATION", "USG_PCT", "AST_PCT",
                "TO_PCT", "PACE", "NET_RATING", "OFF_RATING", "DEF_RATING", "PIE"])
    print("② 追踪 9 类(核心列自动挑)")
    tracking_cols = {
        "Drives": ["PLAYER_NAME", "TEAM_ABBREVIATION", "DRIVES", "DRIVE_FGM",
                   "DRIVE_FGA", "DRIVE_PTS", "DRIVE_PASSES", "DRIVE_TOV"],
        "SpeedDistance": ["PLAYER_NAME", "TEAM_ABBREVIATION", "MIN", "DIST_FEET",
                          "AVG_SPEED", "PCT_TOP_SPEED"],
        "CatchShoot": ["PLAYER_NAME", "TEAM_ABBREVIATION", "CATCH_SHOOT_FGM",
                       "CATCH_SHOOT_FGA", "CATCH_SHOOT_FG_PCT", "CATCH_SHOOT_PTS"],
        "PullUpShot": ["PLAYER_NAME", "TEAM_ABBREVIATION", "PULL_UP_FGM",
                       "PULL_UP_FGA", "PULL_UP_FG_PCT", "PULL_UP_PTS"],
        "Passing": ["PLAYER_NAME", "TEAM_ABBREVIATION", "PASSES", "AST",
                    "POTENTIAL_AST", "SECONDARY_AST", "AST_ADJ"],
        "Possessions": ["PLAYER_NAME", "TEAM_ABBREVIATION", "TOUCHES",
                        "FRONT_CT_TOUCHES", "TIME_OF_POSS", "AVG_SEC_PER_TOUCH"],
        "Defense": ["PLAYER_NAME", "TEAM_ABBREVIATION", "DEFENDED_SHOTS",
                    "CONTESTED_SHOTS", "STL", "BLK", "MATCHUP_AST",
                    "MATCHUP_PTS"],
        "Rebounding": ["PLAYER_NAME", "TEAM_ABBREVIATION", "OREB", "DREB",
                       "REB", "CONTESTED_REB", "BOX_OUTS"],
        "Efficiency": ["PLAYER_NAME", "TEAM_ABBREVIATION", "PTS", "FGM",
                       "FGA", "PCT_PTS_2PT", "PCT_PTS_3PT"],
    }
    for m, cols in tracking_cols.items():
        try:
            from_stats(f"pt_player_{m}",
                       f"stats.nba.com/leaguedashptstats PtMeasureType={m}", cols)
        except FileNotFoundError:
            print(f"  pt_player_{m} 缺,跳过")
    print("③ hustle/护框/clutch/分区")
    try:
        from_stats("hustle_player", "stats.nba.com/leaguehustlestatsplayer",
                   ["PLAYER_NAME", "TEAM_ABBREVIATION", "MIN", "SCREEN_ASSISTS",
                    "DEFLECTIONS", "CHARGES_DRAWN", "CONTESTED_SHOTS_2PT",
                    "CONTESTED_SHOTS_3PT", "BOX_OUTS"])
    except FileNotFoundError:
        print("  hustle 缺")
    try:
        rows = [pick(r, ["PLAYER_NAME", "TEAM_ABBREVIATION", "GP",
                         "DEFENSE_FG_PCT_LT_06", "DEFENSE_FG_PCT_LT_10",
                         "LT_06_FGA", "LT_10_FGA"]) or
                {k: v for k, v in r.items()
                 if k in ("PLAYER_NAME", "TEAM_ABBREVIATION", "GP") or
                 ("LT_06" in k or "LT_10" in k)}
                for r in read_csv("defend_player")
                if r.get("TEAM_ABBREVIATION") in TEAMS]
        dump("defend_rim", "stats.nba.com/leaguedashptdefend Overall",
             [r for r in rows if r.get("PLAYER_NAME")],
             note="护框=LT_06(6尺内)/LT_10(10尺内)对手FG%")
    except FileNotFoundError:
        print("  defend 缺")
    try:
        from_stats("clutch_player_L5", "stats.nba.com/leaguedashplayerclutch L5±5",
                   ["PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "MIN", "PTS",
                    "FG_PCT", "FG3_PCT", "TOV"])
    except FileNotFoundError:
        print("  clutch 缺")
    try:
        zone_cols = ["PLAYER_NAME", "TEAM_ABBREVIATION"] + [
            f"{z}_{s}" for z in ("Restricted Area", "In The Paint (Non-RA)",
                                 "Mid-Range", "Left Corner 3", "Right Corner 3",
                                 "Corner 3", "Above the Break 3")
            for s in ("FGM", "FGA", "FG_PCT")]
        rows = [{k: v for k, v in r.items() if k in zone_cols}
                for r in read_csv("shotloc_player_zone")
                if r.get("TEAM_ABBREVIATION") in TEAMS]
        dump("shot_zones", "stats.nba.com/leaguedashplayershotlocations By Zone",
             rows, note="分区_统计;Corner 3=左右底角合计")
    except FileNotFoundError:
        print("  shotloc zone 缺")
    print("④ NBA 中国官方引力/难度/影响")
    for src, name in ((CN / "summary" / "houdal_playerGravity__2025-26__RegularSeason.csv",
                       "official_gravity"),
                      (CN / "summary" / "houdal_shotDifficulty__2025-26__RegularSeason.csv",
                       "official_xfg"),
                      (CN / "summary" / "houdal_playerLeverage__2025-26__RegularSeason.csv",
                       "official_leverage")):
        if not src.exists():
            print(f"  {src.name} 缺"); continue
        with src.open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        out = {"meta": {"source": "api.nba.cn inside(官方 Gravity/xFG/LVG)",
                        "season": "2025-26 Regular Season", "n_rows": len(rows)},
               "rows": rows}
        (DIG / f"{name}.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  {name}.json: {len(rows)} 行 ← {src.name}")
    print("⑤ 4 场交锋 box 摘要(cdn liveData)")
    for gid in ("0022500160", "0022500356", "0022500491", "0022500701"):
        p = ROOT / "nba_stats_local" / "raw" / f"cdn_box_{gid}.json"
        if not p.exists():
            print(f"  {gid} box 缺"); continue
        g = json.loads(p.read_text(encoding="utf-8"))["game"]
        slim = {"meta": {"source": f"cdn.nba.com liveData boxscore {gid}",
                         "gameDate": g.get("gameTimeUTC", "")},
                "teams": []}
        for t in (g.get("homeTeam") or {}), (g.get("awayTeam") or {}):
            players = [{"name": pl.get("name"), "min": pl.get("statistics", {}).get("minutes"),
                        "pts": pl.get("statistics", {}).get("points"),
                        "reb": pl.get("statistics", {}).get("reboundsTotal"),
                        "ast": pl.get("statistics", {}).get("assists")}
                       for pl in (t.get("players") or [])]
            slim["teams"].append({
                "team": t.get("teamName"), "tri": t.get("teamTricode"),
                "score": t.get("score"), "players": players})
        (DIG / f"game_{gid}_box.json").write_text(
            json.dumps(slim, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  game_{gid}_box.json")
    print("完成")


if __name__ == "__main__":
    main()
