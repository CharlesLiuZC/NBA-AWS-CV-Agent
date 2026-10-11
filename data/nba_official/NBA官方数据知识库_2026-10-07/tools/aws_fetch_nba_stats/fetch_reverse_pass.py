# -*- coding: utf-8 -*-
"""逆向补强三件套落地:
① boxscoreplayertrackv3 × 23 场交锋(v2 死/v3 活=Hawk-Eye 逐场追踪box,2026-10-07 破)
② 自建逐场 winprobability(D派生;官方WP=PointsBet赞助产物已下线,证据在目录受限清单)
   —— 用 23 场官方 PBP 的(分差,剩余时间)→终局 拟合 1D logistic,产出每场 WP 曲线
③ digest: game_track_*.json 逐场追踪 + winprobability_derived.json(模型+曲线+摘要)
用法: D:/anaconda3/python.exe tools/aws_fetch_nba_stats/fetch_reverse_pass.py
"""
import csv
import json
import math
import sys
import datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import crawler  # noqa: E402
import urllib.parse

OUT = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_stats_local")
DIG = Path(r"D:\Desktop\NBA AWS\data\nba_official\digest")
CN = Path(r"D:\Desktop\NBA AWS\data\nba_official\nba_cn")


def crawl_track(games):
    sets = []
    for gid in games:
        sets.append(crawler._dataset(
            f"box_track_v3_{gid}", f"game_{gid}",
            f"{crawler.STATS}/boxscoreplayertrackv3",
            qs=urllib.parse.urlencode(
                {"GameId": gid, "StartPeriod": "1", "EndPeriod": "14"}),
            cdn=True))  # v3 无 resultSets,按非表格形态标记
    todo = [s for s in sets if not (OUT / "raw" / f"{s['name']}.json").exists()]
    print(f"① 逐场追踪box v3: {len(todo)}/{len(sets)} 待抓")
    crawler.run(todo, OUT, sleep=0.4)


def load_pbp(gid):
    p = OUT / "raw" / f"cdn_pbp_{gid}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8")).get("game", {})


def parse_clock(c):
    """'PT11M56.00S' → 秒数(该节剩余)。"""
    if isinstance(c, dict):
        return c.get("timeSeconds")
    if not isinstance(c, str) or "M" not in c:
        return None
    m = c.find("T")
    body = c[m + 1:] if m >= 0 else c
    try:
        mm = body.split("M")[0]
        ss = body.split("M")[1].rstrip("S")
        return int(float(mm)) * 60 + float(ss)
    except Exception:  # noqa: BLE001
        return None


def wp_features(g):
    """PBP → [(time_remaining_sec, home_lead, home_won)] 每个动作一行。
    胜负取最后一个 action 的比分(PBP 的 team 节点无 score 字段)。"""
    actions = g.get("actions") or []
    home_win = False
    for a in reversed(actions):
        sh, sa = a.get("scoreHome"), a.get("scoreAway")
        if sh is not None and sa is not None:
            try:
                home_win = int(sh) > int(sa)
            except (TypeError, ValueError):
                pass
            break
    rows = []
    for a in actions:
        clock = parse_clock(a.get("clock"))
        period = a.get("period") or 1
        if clock is None or period > 4:
            continue
        remain = (4 - period) * 720 + clock
        try:
            lead = int(a.get("scoreHome") or 0) - int(a.get("scoreAway") or 0)
        except (TypeError, ValueError):
            continue
        rows.append((remain, lead, 1.0 if home_win else 0.0))
    return rows, home_win


def fit_logistic(rows, iters=60):
    """1D logistic on z = lead/(12*sqrt(remain/2880)+0.8)。Newton 法拟合 k。"""
    def z(remain, lead):
        return lead / (12.0 * math.sqrt(max(remain, 1) / 2880.0) + 0.8)

    X = [(z(r, l), y) for r, l, y in rows if r <= 2880]
    k = 0.35
    for _ in range(iters):
        g1 = g2 = 0.0
        for x, yv in X:
            p = 1.0 / (1.0 + math.exp(-k * x))
            g1 += (yv - p) * x
            g2 += p * (1 - p) * x * x
        if g2 < 1e-9:
            break
        k += g1 / g2
    return k


def wp_of(k, remain, lead):
    z = lead / (12.0 * math.sqrt(max(remain, 1) / 2880.0) + 0.8)
    return 1.0 / (1.0 + math.exp(-k * z))


def box_teams(gid):
    """队名/三字码/日期从 cdn_box 取(PBP 节点无这些字段)。"""
    p = OUT / "raw" / f"cdn_box_{gid}.json"
    if not p.exists():
        return ("", "", "", "")
    g = json.loads(p.read_text(encoding="utf-8")).get("game", {})
    h, a = g.get("homeTeam") or {}, g.get("awayTeam") or {}
    return (h.get("teamName", ""), h.get("teamTricode", ""),
            a.get("teamName", ""), a.get("teamTricode", ""))


def build_wp(games):
    print("② 自建 winprobability(D派生)")
    all_rows, meta = [], {}
    pbps = {}
    for gid in games:
        g = load_pbp(gid)
        if not g:
            continue
        rows, home_win = wp_features(g)
        pbps[gid] = (g, rows, home_win)
        all_rows.extend(rows)
    k = fit_logistic(all_rows)
    print(f"   拟合样本 {len(all_rows)} 行 | k={k:.4f}")
    out_games = {}
    for gid, (g, rows, home_win) in pbps.items():
        series = []
        prev = None
        crossings = 0
        q4_start = None
        for remain, lead, _ in rows:
            wp = wp_of(k, remain, lead)
            series.append({"t_rem": remain, "lead": lead,
                           "home_wp": round(wp, 4)})
            if prev is not None and (wp - 0.5) * (prev - 0.5) < 0:
                crossings += 1
            prev = wp
            if q4_start is None and remain <= 720:
                q4_start = round(wp, 4)
        hi = max(s["home_wp"] for s in series) if series else None
        lo = min(s["home_wp"] for s in series) if series else None
        hn, htri, an, atri = box_teams(gid)
        out_games[gid] = {
            "home": hn, "home_tri": htri, "away": an, "away_tri": atri,
            "home_won": home_win,
            "wp_at_q4_start": q4_start,
            "wp_max": hi, "wp_min": lo, "wp_lead_changes": crossings,
            "series": series}
    out = {"meta": {
        "type": "D派生(非官方;官方WP已随PointsBet赞助结束下线,2026-10-07 实证)",
        "model": "logistic P(home)=σ(k·lead/(12√(remain/2880)+0.8))",
        "k_fitted": round(k, 4),
        "train_rows": len(all_rows),
        "train_games": len(pbps),
        "caveat": "经验代理模型,仅用于解说叙事(翻盘幅度/关键节点),不得冒充官方胜率",
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "games": out_games}
    (DIG / "winprobability_derived.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   → digest/winprobability_derived.json({len(out_games)} 场)")
    return out_games


def build_track_digest(games):
    print("③ 逐场追踪 digest")
    slim = {}
    for gid in games:
        p = OUT / "raw" / f"box_track_v3_{gid}.json"
        if not p.exists():
            continue
        box = json.loads(p.read_text(encoding="utf-8"))["boxScorePlayerTrack"]
        g = {"home": {}, "away": {}}
        for side, t in (("home", box.get("homeTeam") or {}),
                        ("away", box.get("awayTeam") or {})):
            g[side]["tricode"] = t.get("teamTricode")
            g[side]["players"] = [{
                "name": (pl.get("firstName", "") + " " +
                         pl.get("familyName", "")).strip() or pl.get("nameI"),
                "min": (pl.get("statistics") or {}).get("minutes"),
                "dist_miles": (pl.get("statistics") or {}).get("distance"),
                "avg_speed": (pl.get("statistics") or {}).get("speed"),
                "touches": (pl.get("statistics") or {}).get("touches"),
                "passes": (pl.get("statistics") or {}).get("passes"),
                "contested_fga": (pl.get("statistics") or {})
                .get("contestedFieldGoalsAttempted"),
            } for pl in (t.get("players") or [])]
        slim[gid] = g
    out = {"meta": {
        "source": "stats.nba.com/boxscoreplayertrackv3(Sony Hawk-Eye 逐场追踪box;v2已死v3活,2026-10-07 破)",
        "games": len(slim),
        "fields": "distance=英里/场,speed=mph,touches/passes/contested_fga",
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "games": slim}
    (DIG / "game_tracking_box.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   → digest/game_tracking_box.json({len(slim)} 场)")


def main():
    ms = json.loads((CN / "houdal_history" / "matchups_2020_2026.json")
                    .read_text(encoding="utf-8"))
    games, seen = [], set()
    for g in ms:
        if g["gameId"] not in seen:
            seen.add(g["gameId"])
            games.append(g["gameId"])
    print(f"交锋 {len(games)} 场")
    crawl_track(games)
    build_wp(games)
    build_track_digest(games)
    print("逆向补强完成")


if __name__ == "__main__":
    main()
