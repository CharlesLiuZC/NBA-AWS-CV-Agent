# -*- coding: utf-8 -*-
"""整合两个第三方项目的数据集 -> 知识库:
1. 1973-2019 历史赛季全景 (tools/NBA-Data-Visualization-master/raw_stats, bbr 数据)
2. 2020-25 赛季全景 (tools/NBA-Data-Scraping-Visualization-main/output, nba_api+中文名)
3. 中英球员别名表 -> kg/player_aliases.csv (供 build_kg 别名字段)
输出: processed/legacy_stats/*.md
"""
import sys, csv, json, pathlib, glob
from collections import defaultdict
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, PROC, log, save_md

P1 = ROOT.parent / "tools" / "NBA-Data-Visualization-master" / "raw_stats"
P2 = ROOT.parent / "tools" / "NBA-Data-Scraping-Visualization-main"

def read_csv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def fnum(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default

def historical_seasons():
    """1973-2019: 每季得分/篮板/助攻/抢断/盖帽/PER/WS 榜 (PerGame + Advanced)"""
    n = 0
    for pf in sorted(glob.glob(str(P1 / "PerGame" / "*.csv"))):
        year = re_year(pf)
        if not year:
            continue
        rows_g = read_csv(pf)
        rows_a = read_csv(str(P1 / "Advanced" / f"adv{year}.csv")) if (P1 / "Advanced" / f"adv{year}.csv").exists() else []
        # 合并 PER/WS 到球员
        adv = {}
        for r in rows_a:
            adv[r.get("Player", "")] = (fnum(r.get("PER")), fnum(r.get("WS")), r.get("Tm", ""))
        qual = [r for r in rows_g if fnum(r.get("G")) >= 40 and fnum(r.get("MP"), 0) > 0]
        if not qual:
            continue
        lines = [f"# NBA {year} 赛季数据全景（历史赛季, 来源: Basketball-Reference 数据集）", "",
                 f"赛季: {year}-{'%02d' % ((int(year)+1)%100)} | 出场统计 {len(rows_g)} 名球员(合格线≥40场) |", "",
                 "## 得分王候选 (PPG Top 10)", ""]
        def top(key, mink=40, n_=10, rows_=qual):
            return sorted(rows_, key=lambda r: -fnum(r.get(key)))[-n_:][::-1]
        for cat, key, unit in [("得分", "PTS", "分"), ("篮板", "TRB", "个"), ("助攻", "AST", "次"),
                               ("抢断", "STL", "次"), ("盖帽", "BLK", "次")]:
            lines.append(f"### {cat}榜 Top 10（场均）")
            lines.append("| 球员 | 球队 | 场均 | 场次 |")
            lines.append("|---|---|---|---|")
            for r in top(key):
                per, ws, _ = adv.get(r.get("Player", ""), (0, 0, ""))
                lines.append(f"| {r.get('Player','')} | {r.get('Tm','')} | {fnum(r.get(key)):.1f} {unit} | {r.get('G','')} |")
            lines.append("")
        # 高阶
        arows = [r for r in rows_a if fnum(r.get("G"), fnum(r.get("MP", 0))) >= 30]
        if arows:
            lines.append("### 高阶数据王（Advanced Top 8, 至少30场）")
            lines.append("| 球员 | 球队 | PER | WS | BPM | VORP |")
            lines.append("|---|---|---|---|---|---|")
            for r in sorted(arows, key=lambda r: -fnum(r.get("PER")))[-8:][::-1]:
                lines.append(f"| {r.get('Player','')} | {r.get('Tm','')} | {fnum(r.get('PER')):.1f} | "
                             f"{fnum(r.get('WS')):.1f} | {fnum(r.get('BPM')):.1f} | {fnum(r.get('VORP')):.1f} |")
            lines.append("")
        save_md("legacy_stats", f"season_{year}",
                {"domain": "C_history", "source": "Basketball-Reference 历史数据集(NBA-Data-Visualization 项目内置)",
                 "url": f"https://www.basketball-reference.com/leagues/NBA_{year}.html",
                 "license": "数据事实(研究引用)", "title": f"NBA {year} 赛季数据全景"}, "\n".join(lines))
        n += 1
    log(f"[hist] seasons={n}")

def modern_seasons():
    """2020-25: 完整统计(含中文名) 每季全景"""
    n = 0
    for f in sorted(glob.glob(str(P2 / "output" / "NBA官方统计" / "NBA_完整统计_*含中文名.csv"))):
        season = f.split("_")[-1].replace("含中文名.csv", "").replace(".csv", "")
        rows = read_csv(f)
        qual = [r for r in rows if fnum(r.get("GP")) >= 30]
        if not qual:
            continue
        ppg = [fnum(r.get("PTS")) / max(1, fnum(r.get("GP"))) for r in qual]
        lines = [f"# NBA {season} 赛季球员数据全景（含中文名, 来源: nba_api 官方统计+虎扑中文名）", "",
                 f"统计球员 {len(rows)} 名（合格线≥30场 {len(qual)} 名）", "",
                 "## 得分榜 Top 15（场均）", "", "| 排名 | 球员中文名 | 英文名 | 球队 | 场均分 | 总分 | 场均时间 | TS% |", "|---|---|---|---|---|---|---|---|"]
        for i, r in enumerate(sorted(qual, key=lambda r: -(fnum(r.get("PTS")) / max(1, fnum(r.get("GP")))))[:15], 1):
            gp = max(1, fnum(r.get("GP")))
            lines.append(f"| {i} | {r.get('球员中文名','')} | {r.get('PLAYER_NAME','')} | {r.get('TEAM_ABBREVIATION','')} | "
                         f"{fnum(r.get('PTS'))/gp:.1f} | {fnum(r.get('PTS')):.0f} | {fnum(r.get('MIN'))/gp:.1f} | {fnum(r.get('TS_PCT')):.3f} |")
        lines.append("")
        for cat, key in [("篮板", "REB"), ("助攻", "AST"), ("抢断", "STL"), ("盖帽", "BLK")]:
            lines.append(f"## {cat}榜 Top 10（场均）")
            lines.append("| 球员中文名 | 英文名 | 球队 | 场均 |")
            lines.append("|---|---|---|---|")
            for r in sorted(qual, key=lambda r: -(fnum(r.get(key)) / max(1, fnum(r.get("GP")))))[:10]:
                gp = max(1, fnum(r.get("GP")))
                lines.append(f"| {r.get('球员中文名','')} | {r.get('PLAYER_NAME','')} | {r.get('TEAM_ABBREVIATION','')} | {fnum(r.get(key))/gp:.1f} |")
            lines.append("")
        lines.append("## 高阶数据王 Top 8（OFF_RATING, 至少30场）")
        lines.append("| 球员中文名 | 球队 | 比赛影响力PIE | 净效率 | 使用率 |")
        lines.append("|---|---|---|---|---|")
        for r in sorted(qual, key=lambda r: -fnum(r.get("PIE")))[-8:][::-1]:
            lines.append(f"| {r.get('球员中文名','')} | {r.get('TEAM_ABBREVIATION','')} | {fnum(r.get('PIE')):.3f} | "
                         f"{fnum(r.get('NET_RATING')):.1f} | {fnum(r.get('USG_PCT')):.3f} |")
        save_md("legacy_stats", f"season_{season.replace('-', '')}",
                {"domain": "C_history", "source": "nba_api 官方统计(NBA-Data-Scraping 项目产出, 含虎扑中文名)",
                 "url": "https://stats.nba.com/", "license": "官方公开数据(研究引用)",
                 "title": f"NBA {season} 赛季球员数据全景"}, "\n".join(lines))
        n += 1
    log(f"[modern] seasons={n}")

def build_aliases():
    """中英别名表: 完整统计(5季) + custom_players.json -> kg/player_aliases.csv"""
    alias = {}
    for f in glob.glob(str(P2 / "output" / "NBA官方统计" / "*含中文名.csv")):
        for r in read_csv(f):
            en, cn = (r.get("PLAYER_NAME") or "").strip(), (r.get("球员中文名") or "").strip()
            if en and cn and cn != en:
                alias.setdefault(en, cn)
    try:
        cust = json.loads((P2 / "custom_players.json").read_text(encoding="utf-8"))
        for k, v in cust.items():
            en = v.get("PLAYER_NAME") or v.get("英文名") or ""
            cn = v.get("球员中文名") or v.get("中文名") or ""
            if en and cn:
                alias.setdefault(en, cn)
    except Exception:
        pass
    out = ROOT / "kg" / "player_aliases.csv"
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["name_en", "name_cn"])
        for en, cn in sorted(alias.items()):
            w.writerow([en, cn])
    log(f"[alias] pairs={len(alias)} -> kg/player_aliases.csv")

import re
def re_year(path):
    m = re.search(r"(\d{4})", pathlib.Path(path).stem)
    return m.group(1) if m else None

if __name__ == "__main__":
    historical_seasons()
    modern_seasons()
    build_aliases()
