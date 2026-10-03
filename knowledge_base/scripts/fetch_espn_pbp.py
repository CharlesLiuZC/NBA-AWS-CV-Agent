# -*- coding: utf-8 -*-
"""ESPN 逐回合文字直播(play-by-play) + 官方战报 -> processed/espn_pbp/*.md
抽样: 25-26 季后赛全部 + 常规赛抽样, 每场=1次 summary 请求(缓存断点)。
PBP 文本=解说描述层语料, 与项目 G0-9 事件体系对齐。
"""
import sys, json, time, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import RAW, PROC, log, http_get, save_md

API = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event="
CACHE = RAW / "espn" / "scoreboard_cache.jsonl"
STATE = RAW / "espn" / "pbp_done.json"
CAP_PLAYOFF, STEP_REG = 400, 7

def pick_games():
    playoff, reg = [], []
    for line in CACHE.open(encoding="utf-8"):
        rec = json.loads(line)
        d = rec["date"]
        for ev in rec.get("events", []):
            if d >= "2026-04-15":
                playoff.append((ev.get("id"), d, ev.get("name", "")))
            elif ev["competitions"][0].get("playByPlayAvailable"):
                reg.append((ev.get("id"), d, ev.get("name", "")))
    reg = reg[::STEP_REG]
    return playoff + reg

def clean(t):
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "", t or "")).strip()

def main():
    done = json.loads(STATE.read_text()) if STATE.exists() else {}
    games = [g for g in pick_games() if g[0] and g[0] not in done]
    log(f"todo={len(games)} done={len(done)}")
    for i, (eid, d, name) in enumerate(games):
        r = http_get(API + eid, timeout=40, retries=2)
        if r is None:
            continue
        try:
            data = r.json()
        except Exception:
            continue
        parts = [f"# {name}（{d}）", "", f"- ESPN eventId: {eid} | 2025-26 赛季", ""]
        art = data.get("article") or {}
        if art.get("headline"):
            parts += [f"## 官方战报", "", clean(art.get("story", ""))[:6000], ""]
        plays = data.get("plays") or []
        if plays:
            parts += [f"## Play-by-Play 文字直播（{len(plays)} 回合, ESPN 描述层语料）", ""]
            for p in plays:
                txt = clean(p.get("text", ""))
                if txt:
                    clock = p.get("clock", {}).get("displayValue", "")
                    per = p.get("period", {}).get("number", "")
                    parts.append(f"- [Q{per} {clock}] {txt}")
        body = "\n".join(parts)
        if len(body) < 800:
            done[eid] = "thin"
            STATE.write_text(json.dumps(done))
            continue
        save_md("espn_pbp", f"pbp_{d}_{eid}",
                {"domain": "D_commentary", "source": "ESPN 公开 API(summary: 官方战报+逐回合文字直播)",
                 "url": f"https://www.espn.com/nba/game/_/gameId/{eid}",
                 "license": "数据事实(内部研究用)", "title": f"{name} {d} 文字直播与战报"}, body)
        done[eid] = "ok"
        STATE.write_text(json.dumps(done))
        if i % 25 == 0:
            log(f"[pbp] {i}/{len(games)}")
        time.sleep(0.35)
    log(f"[DONE] espn_pbp total_done={len(done)}")

if __name__ == "__main__":
    main()
