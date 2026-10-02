# -*- coding: utf-8 -*-
"""NBA 中文官网免签端点 -> 30队/赛程/官方榜单 -> processed/nba_cn/*.md"""
import sys, time, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_json, save_md

API = "https://api.nba.cn/nba-web/api/web"

def daterange(start, end, step_days=7):
    d = datetime.date.fromisoformat(start)
    e = datetime.date.fromisoformat(end)
    while d <= e:
        yield d.isoformat()
        d += datetime.timedelta(days=step_days)

def main():
    teams, games = {}, []
    for ds in daterange("2025-10-21", "2026-06-20", 7):
        data = http_json(f"{API}/inside/game?date={ds}", timeout=20)
        for g in (data or {}).get("data", {}).get("games", []):
            games.append(g)
            for side in ("home", "away"):
                tid, name = g[f"{side}TeamId"], g[f"{side}TeamName"]
                if tid not in teams:
                    teams[tid] = {"name": name, "w": 0, "l": 0, "n": 0, "pf": 0, "pa": 0}
                t = teams[tid]
                t["n"] += 1
                mine, theirs = g[f"{side}TeamScore"], g[f"{'away' if side=='home' else 'home'}TeamScore"]
                t["pf"] += mine; t["pa"] += theirs
                t["w" if mine > theirs else "l"] += 1
        time.sleep(0.3)
    log(f"teams={len(teams)} games={len(games)}")

    lines = ["# NBA 30 队一览（中文官网数据，2025-26 赛季抽样）", ""]
    for tid, t in sorted(teams.items(), key=lambda x: -x[1]["w"]):
        if t["n"] == 0:
            continue
        lines.append(f"- **{t['name']}** (teamId={tid})：样本 {t['n']} 场，{t['w']}胜{t['l']}负，"
                     f"场均得 {t['pf']/t['n']:.1f} / 失 {t['pa']/t['n']:.1f}")
    save_md("nba_cn", "nba_cn_30teams", {"domain": "B_team", "source": "api.nba.cn inside/game (免签)",
            "url": API + "/inside/game", "license": "官方公开数据(研究用)", "title": "NBA 30队一览"},
            "\n".join(lines))

    # 官方榜单（胜负影响值等深度数据）
    ld = http_json(f"{API}/inside/leader", timeout=20) or {}
    sdl = ((ld.get("data") or {}).get("sdlDetail")) or []
    if sdl:
        lines = ["# NBA 官方深度榜单（胜负影响值 SDL 等，中文官网）", ""]
        for p in sdl[:50]:
            lines.append(f"- {p.get('playerFIName','')}({p.get('teamName','')}) "
                         f"playerId={p.get('playerId')} value={p.get('value')}")
        save_md("nba_cn", "nba_cn_leader_sdl", {"domain": "C_player", "source": "api.nba.cn inside/leader (免签)",
                "url": API + "/inside/leader", "license": "官方公开数据(研究用)", "title": "官方深度榜单"}, "\n".join(lines))

    # 投篮质量样本（每回合出手质量 xFG%）
    gids = [g["gameId"] for g in games[:12]]
    lines = ["# 官方投篮质量样本（shotQuality vs realShotQuality）", ""]
    for gid in gids:
        data = http_json(f"{API}/inside/shot?gameId={gid}", timeout=20) or {}
        for t in (data.get("data") or {}).get("teams", []):
            lines.append(f"- game={gid} team={t.get('teamId')} shotQuality={t.get('shotQuality')} "
                         f"real={t.get('realShotQuality')} fg={t.get('fgm')}/{t.get('fga')}")
        time.sleep(0.3)
    save_md("nba_cn", "nba_cn_shotquality_sample", {"domain": "B_team", "source": "api.nba.cn inside/shot (免签)",
            "url": API + "/inside/shot", "license": "官方公开数据(研究用)", "title": "投篮质量样本"}, "\n".join(lines))
    log("[DONE] nba_cn")

if __name__ == "__main__":
    main()
