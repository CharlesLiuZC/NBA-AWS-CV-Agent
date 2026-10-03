# -*- coding: utf-8 -*-
"""多解说版本配对: game_id_map(官方1230场) ↔ 本地解说资产
资产: YouTube转写(英文队名) / ESPN PBP(日期+队名) / idx1中文目录 / CCTV全场
输出: kg/game_commentary_map.csv + processed/pairing/multi_version.md
"""
import sys, csv, re, json, pathlib
from collections import defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md

TRI = {"ATL": "hawks", "BOS": "celtics", "BKN": "nets", "CHA": "hornets", "CHI": "bulls",
       "CLE": "cavaliers", "DAL": "mavericks", "DEN": "nuggets", "DET": "pistons",
       "GSW": "warriors", "HOU": "rockets", "IND": "pacers", "LAC": "clippers",
       "LAL": "lakers", "MEM": "grizzlies", "MIA": "heat", "MIL": "bucks",
       "MIN": "timberwolves", "NOP": "pelicans", "NYK": "knicks", "OKC": "thunder",
       "ORL": "magic", "PHI": "76ers", "PHX": "suns", "POR": "trail blazers",
       "SAC": "kings", "SAS": "spurs", "TOR": "raptors", "UTA": "jazz", "WAS": "wizards"}
CN = {"火箭": "HOU", "雷霆": "OKC", "湖人": "LAL", "勇士": "GSW", "凯尔特人": "BOS", "绿军": "BOS",
      "快船": "LAC", "独行侠": "DAL", "小牛": "DAL", "热火": "MIA", "骑士": "CLE", "尼克斯": "NYK",
      "篮网": "BKN", "76人": "PHI", "太阳": "PHX", "掘金": "DEN", "雄鹿": "MIL", "森林狼": "MIN",
      "灰熊": "MEM", "鹈鹕": "NOP", "国王": "SAC", "马刺": "SAS", "猛龙": "TOR", "爵士": "UTA",
      "开拓者": "POR", "魔术": "ORL", "老鹰": "ATL", "黄蜂": "CHA", "奇才": "WAS", "活塞": "DET",
      "步行者": "IND"}

def load_games():
    rows = []
    with (ROOT / "kg" / "game_id_map.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append(r)
    return rows

def team_hits(text):
    t = text.lower()
    hits = set()
    for tri, full in TRI.items():
        if full in t:
            hits.add(tri)
    for cn, tri in CN.items():
        if cn in text:
            hits.add(tri)
    for tri in TRI:
        if re.search(rf"\b{tri}\b", text.upper()):
            hits.add(tri)
    return hits

def title_of(p):
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.startswith("# ") and not ln.startswith("# ---"):
            return ln[2:].strip()
    return p.stem

def main():
    games = load_games()
    by_pair = defaultdict(list)
    for g in games:
        by_pair[frozenset((g["away"], g["home"]))].append(g)

    assets = []
    for p in sorted((ROOT / "processed" / "yt_commentary").glob("*.md")):
        title = title_of(p)
        hits = team_hits(title)
        if len(hits) >= 2:
            assets.append({"src": "yt_transcript_en", "file": str(p.relative_to(ROOT)),
                           "teams": hits, "label": title[:60]})
    for p in sorted((ROOT / "processed" / "espn_pbp").glob("*.md")):
        m = re.match(r"pbp_(\d{8})_", p.name)
        if not m:
            continue
        title = title_of(p)
        hits = team_hits(title)
        if len(hits) >= 2:
            assets.append({"src": "espn_pbp_en", "file": str(p.relative_to(ROOT)),
                           "teams": hits, "date": f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}",
                           "label": title[:60]})
    idx1 = ROOT.parent / "tools" / "video_indexes" / "idx1" / "videos.json"
    if idx1.exists():
        for v in json.loads(idx1.read_text(encoding="utf-8-sig")):
            hits = team_hits(v.get("title", ""))
            if len(hits) >= 2:
                assets.append({"src": "bili_video_cn", "file": v.get("url", ""),
                               "teams": hits, "label": v.get("title", "")[:60]})
    if (ROOT.parent / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4").exists():
        assets.append({"src": "cctv_mp4_zh", "file": "videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4",
                       "teams": {"DAL", "HOU"}, "label": "CCTV/腾讯 全场中文解说 3h15m"})

    rows, games_hit = [], defaultdict(list)
    for a in assets:
        cands = by_pair.get(frozenset(a["teams"])) or []
        if not cands:
            continue
        g = None
        if a.get("date"):
            for c in cands:
                if c["date"] == a["date"]:
                    g = c
                    break
        if g is None:
            g = cands[0]
        rows.append({"gameId": g["gameId"], "date": g["date"],
                     "matchup": f"{g['away']}@{g['home']}", "asset_type": a["src"],
                     "asset": a["file"], "label": a["label"],
                     "date_verified": "Y" if (a.get("date") and g["date"] == a["date"]) else "N"})
        games_hit[g["gameId"]].append(a["src"])

    out = ROOT / "kg" / "game_commentary_map.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["gameId", "date", "matchup", "asset_type", "asset", "label", "date_verified"])
        w.writeheader()
        w.writerows(rows)
    multi_games = {k: v for k, v in games_hit.items() if len(v) >= 2}
    lines = ["# 同场比赛多解说版本配对", "",
             f"- 资产总数: {len(rows)} | 覆盖比赛: {len(games_hit)} 场 | **多版本比赛: {len(multi_games)} 场**", "",
             "> 多版本 = 同一场比赛有 ≥2 种解说资产(如 英文转写+中文视频), 是风格对比训练的关键样本。", ""]
    for gid, srcs in sorted(multi_games.items()):
        g = next(x for x in rows if x["gameId"] == gid)
        lines.append(f"## {g['matchup']} ({g['date']}) gameId={gid}")
        for r2 in [x for x in rows if x["gameId"] == gid]:
            lines.append(f"- [{r2['asset_type']}] {r2['label']} (验证={r2['date_verified']})")
        lines.append("")
    save_md("pairing", "multi_version",
            {"domain": "B_pairing", "source": "本项目配对管线",
             "url": "", "license": "本项目原创", "title": "多解说版本配对表"}, "\n".join(lines))
    log(f"assets={len(rows)} games={len(games_hit)} multi={len(multi_games)}")

if __name__ == "__main__":
    main()
