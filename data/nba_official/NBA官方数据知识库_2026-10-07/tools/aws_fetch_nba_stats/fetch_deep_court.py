# -*- coding: utf-8 -*-
"""深度形态批:38 现役球员的 赛季逐投落点 + 出手决策上下文 + digest 构建。

① shotchartdetail 赛季级(PlayerID+Season,无 GameID)= 球员全季每次出手
   (x/y 坐标/分区/运球数/触球时长/防守距离/是否命中)——"不同位置投篮得分情况"
② playerdashptshots = 6 张决策分表(接投vs持投/进攻时钟/运球档/防守距离档/触球时长档)
   ——"在该位置/情境下的出手决策"
digest: shotcharts_season.json(分区聚合+代表落点) + decision_shooting.json
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_deep_court.py
"""
import csv
import json
import sys
import datetime as dt
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
DIG = Path(r"D:\Desktop\NBA AWS\data\nba_official\digest")
SEASON = "2025-26"


def roster_ids():
    ids = []
    for tag in ("hou", "dal"):
        f = OUT / "longform" / f"roster_202627_{tag}.csv"
        with f.open(encoding="utf-8-sig") as fh:
            for r in csv.DictReader(fh):
                if r.get("PLAYER_ID"):
                    ids.append((r["PLAYER_ID"], r["PLAYER"], tag.upper()))
    return ids


def crawl(players):
    sets = []
    for pid, name, tag in players:
        sets.append(crawler._dataset(
            f"season_shotchart_{pid}", "shotchart_season",
            f"{crawler.STATS}/shotchartdetail",
            qs=crawler.make_qs(PlayerID=pid, TeamID="0", Season=SEASON,
                               SeasonType="Regular Season",
                               ContextMeasure="FGA", GameID="")))
        sets.append(crawler._dataset(
            f"ptshots_{pid}", "decision_shots",
            f"{crawler.STATS}/playerdashptshots",
            qs=crawler.make_qs(PlayerID=pid, Season=SEASON,
                               SeasonType="Regular Season")))
    todo = [s for s in sets if not (OUT / "raw" / f"{s['name']}.json").exists()]
    print(f"① 逐投+决策 {len(todo)}/{len(sets)} 待抓(38人×2)")
    crawler.run(todo, OUT, sleep=0.4)


def read_rs(name):
    p = OUT / "raw" / f"{name}.json"
    if not p.exists():
        return []
    d = json.loads(p.read_text(encoding="utf-8"))
    return d.get("resultSets") or []


def build_digest(players):
    print("② digest 构建")
    charts, decisions = {}, {}
    for pid, name, team in players:
        sets = read_rs(f"season_shotchart_{pid}")
        rows = sets[0]["rowSet"] if sets and isinstance(sets, list) else []
        hdr = sets[0]["headers"] if sets else []
        if not rows:
            continue
        idx = {h: i for i, h in enumerate(hdr)}
        zones = defaultdict(lambda: {"fga": 0, "fgm": 0})
        made = 0
        for r in rows:
            zb = r[idx["SHOT_ZONE_BASIC"]]
            zones[zb]["fga"] += 1
            m = r[idx["SHOT_MADE_FLAG"]]
            zones[zb]["fgm"] += int(m)
            made += int(m)
        charts[name] = {
            "team": team, "player_id": pid,
            "total_fga": len(rows), "total_fgm": made,
            "zones": {z: {"fga": v["fga"], "fgm": v["fgm"],
                          "fg_pct": round(v["fgm"] / v["fga"], 3) if v["fga"] else 0}
                      for z, v in zones.items()},
            "note": "全量逐投(含xy坐标/运球/触球/防守距离)在 longform/season_shotchart_<pid>.csv"}
        # 决策表(ptshots);缺官方表时从逐投行聚合兜底(每次出手自带运球/触球/防守距离)
        dsets = read_rs(f"ptshots_{pid}")
        dec = {}
        for s in dsets:
            h2 = {h: i for i, h in enumerate(s["headers"])}
            cat = s["name"]
            if cat == "Overall":
                continue
            key_col = next((c for c in ("SHOT_TYPE", "SHOT_CLOCK_RANGE", "DRIBBLE_RANGE",
                                        "CLOSE_DEF_DIST_RANGE", "TOUCH_TIME_RANGE")
                            if c in h2), None)
            if not key_col:
                continue
            items = []
            for r in s["rowSet"]:
                items.append({
                    "情境": r[h2[key_col]],
                    "频率": r[h2["FGA_FREQUENCY"]],
                    "FGA": r[h2["FGA"]], "FGM": r[h2["FGM"]],
                    "FG%": r[h2["FGPCT"]] if "FGPCT" in h2 else None})
            dec[cat] = items
        if not dec and rows:
            # 赛季级逐投无运球/触球/防守列(仅逐场查询有),但 ACTION_TYPE 本身就是
            # 打法决策标签(Step Back/Driving Layup/Pullup/Cut...)——按动作×分区聚合
            from collections import Counter
            acts = Counter()
            act_zone = defaultdict(Counter)
            for r in rows:
                a = r[idx["ACTION_TYPE"]]
                acts[a] += 1
                act_zone[a][r[idx["SHOT_ZONE_BASIC"]]] += 1
            dec["ActionShooting"] = [
                {"情境": a, "频率": round(c / len(rows), 3), "FGA": c,
                 "FGM": sum(int(r[idx["SHOT_MADE_FLAG"]]) for r in rows
                            if r[idx["ACTION_TYPE"]] == a),
                 "主区域": act_zone[a].most_common(1)[0][0]}
                for a, c in acts.most_common(10)]
            dec["_来源"] = "由赛季逐投 ACTION_TYPE 聚合(官方ptshots端点对该球员500;动作标签=打法决策)"
        if dec:
            decisions[name] = {"team": team, "player_id": pid, "tables": dec}
    meta = {"source": f"stats.nba.com shotchartdetail(赛季级)+playerdashptshots | {SEASON} RS",
            "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "players": len(charts)}
    (DIG / "shotcharts_season.json").write_text(
        json.dumps({"meta": meta, "players": charts}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    (DIG / "decision_shooting.json").write_text(
        json.dumps({"meta": {**meta, "players": len(decisions),
                             "tables": "GeneralShooting/ShotClock/Dribble/ClosestDefender/TouchTime = 出手决策上下文"},
                    "players": decisions}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print(f"   shotcharts_season.json({len(charts)}人) + decision_shooting.json({len(decisions)}人)")


def main():
    players = roster_ids()
    print(f"现役 {len(players)} 人")
    crawl(players)
    build_digest(players)
    print("深度形态批完成")


if __name__ == "__main__":
    main()
