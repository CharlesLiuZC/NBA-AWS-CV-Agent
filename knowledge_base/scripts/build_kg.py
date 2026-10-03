# -*- coding: utf-8 -*-
"""结构化知识图谱构建: ESPN(球队/名单/赛程/排名/单场最佳) + 种子(位置/风格/战术) + 别名表
-> kg/nodes.jsonl, kg/edges.jsonl, kg/graph.graphml, kg/KG_STATS.md
节点类型: team/player/position/game/coach/tactic/conf
"""
import sys, json, csv, pathlib, datetime, re
from collections import Counter
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, RAW, PROC, log, save_md

RAW_E = RAW / "espn"
KG = ROOT / "kg"
KG.mkdir(exist_ok=True)

CONF_MAP = {  # 东西部(稳定事实)
    "BOS": "East", "NYK": "East", "CLE": "East", "IND": "East", "MIL": "East", "MIA": "East",
    "ORL": "East", "ATL": "East", "TOR": "East", "BKN": "East", "CHI": "East", "CHA": "East",
    "DET": "East", "WAS": "East", "PHI": "East",
    "OKC": "West", "HOU": "West", "LAL": "West", "GSW": "West", "LAC": "West", "DEN": "West",
    "MEM": "West", "MIN": "West", "DAL": "West", "NOP": "West", "SAS": "West", "SAC": "West",
    "PHX": "West", "POR": "West", "UTA": "West"}

ABBR_FIX = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "PHO": "PHX", "UTAH": "UTA", "WSH": "WAS"}

nodes, edges = {}, []
def node(nid, ntype, **props):
    if nid not in nodes:
        nodes[nid] = {"id": nid, "type": ntype, **props}
    else:
        nodes[nid].update({k: v for k, v in props.items() if v})
def edge(src, rel, dst, **props):
    edges.append({"src": src, "rel": rel, "dst": dst, **props})

def main():
    # 0) 别名表(用户 repo + legacy_stats 项目产出)
    alias = {}
    alias_f = ROOT.parent / "tools" / "aws-nba-hackathon" / "draft_oracle" / "data" / "manual" / "cn_en_aliases.csv"
    if alias_f.exists():
        with alias_f.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                vals = [v.strip() for v in row.values() if isinstance(v, str) and v.strip()]
                if len(vals) >= 2:
                    alias[vals[0].lower()] = vals[1]
        log(f"aliases={len(alias)}")
    alias_cn_f = ROOT / "kg" / "player_aliases.csv"
    alias_cn = {}
    if alias_cn_f.exists():
        with alias_cn_f.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                en, cn = (row.get("name_en") or "").strip(), (row.get("name_cn") or "").strip()
                if en and cn:
                    alias_cn[en.lower()] = cn
        log(f"alias_cn={len(alias_cn)}")

    # 1) 球队节点(ESPN teams.json + 种子风格画像)
    teams = json.loads((RAW_E / "teams.json").read_text(encoding="utf-8")) if (RAW_E / "teams.json").exists() else {}
    styles = {}
    st_doc = (PROC / "seed" / "team_styles.md").read_text(encoding="utf-8")
    cur = None
    for ln in st_doc.splitlines():
        m = re.match(r"## (.+?) ([A-Z]{3})（(东部|西部)）", ln)
        if m:
            cur = m.group(2)
            styles[cur] = {"name_cn": m.group(1), "conf": m.group(3)}
        elif cur:
            for k in ("教练", "风格标签", "战术偏好", "核心与位置需求"):
                if ln.startswith(k + ":"):
                    styles[cur][k] = ln.split(":", 1)[1].strip()

    for tid, t in teams.items():
        ab = ABBR_FIX.get(t.get("abbr") or str(tid), t.get("abbr") or str(tid))
        s = styles.get(ab, {})
        node(f"team:{ab}", "team", name_cn=s.get("name_cn", ""), name_en=t.get("name", ""),
             abbr=ab, conf=CONF_MAP.get(ab, s.get("conf", "")),
             coach=t.get("coach") or s.get("教练", ""), coach_seed=s.get("教练", ""),
             style_tags=s.get("风格标签", ""),
             tactics=s.get("战术偏好", ""), needs=s.get("核心与位置需求", ""))
        if s.get("教练"):
            cn = re.split(r"\s", s["教练"])[0]
            node(f"coach:{cn}", "coach", name=s["教练"])
            edge(f"team:{ab}", "has_coach", f"coach:{cn}")
        edge(f"team:{ab}", "in_conf", f"conf:{CONF_MAP.get(ab, '')}")
    for c in set(CONF_MAP.values()):
        node(f"conf:{c}", "conf", name=c)

    # 战术标签 -> tactic 节点(来自风格文本中出现的关键词)
    TACTICS = ["三角进攻", "普林斯顿", "手递手", "挡拆", "无限换防", "沉退", "换防", "跑轰",
               "小球", "双塔", "一星四射", "传切", "早攻", "Spain", "Horns", "motion", "PnR"]
    for ab, s in styles.items():
        for tname in TACTICS:
            blob = (s.get("风格标签", "") + s.get("战术偏好", ""))
            if tname in blob:
                node(f"tactic:{tname}", "tactic", name=tname)
                edge(f"team:{ab}", "runs_tactic", f"tactic:{tname}")

    # 2) 位置节点
    POS = {"PG": "控球后卫 组织/决策/挡拆发起", "SG": "得分后卫 无球得分/接球投/侧翼终结",
           "SF": "小前锋 全能锋线/错位攻防/协防", "PF": "大前锋 空间/篮板/第二护框",
           "C": "中锋 护框/掩护质量/终结"}
    for k, v in POS.items():
        node(f"position:{k}", "position", name=k, desc=v)

    # 3) 球员节点(名单) + 关系
    n_players = 0
    for tid, t in teams.items():
        ab = ABBR_FIX.get(t.get("abbr") or str(tid), t.get("abbr") or str(tid))
        for p in t.get("roster", []):
            nm = p.get("name")
            if not nm:
                continue
            pid = f"player:{nm}"
            node(pid, "player", name=nm, pos=p.get("pos"), num=p.get("num"),
                 ht=p.get("ht"), age=p.get("age"), team_abbr=ab,
                 alias_en=alias.get(nm.lower(), ""),
                 alias_cn=alias_cn.get(nm.lower(), ""))
            n_players += 1
            edge(f"team:{ab}", "has_player", pid)
            if p.get("pos") in POS:
                edge(pid, "plays_position", f"position:{p['pos']}")

    # 4) 比赛+排名(从逐日赛程缓存)
    cache_f = RAW_E / "scoreboard_cache.jsonl"
    games, wl = 0, {}
    if cache_f.exists():
        for line in cache_f.open(encoding="utf-8"):
            rec = json.loads(line)
            for ev in rec.get("events", []):
                comp = (ev.get("competitions") or [{}])[0]
                cs = comp.get("competitors") or []
                if len(cs) != 2:
                    continue
                ab = [c["team"].get("abbreviation") for c in cs]
                sc = [int(c.get("score") or 0) for c in cs]
                gid = f"game:{ev.get('date', rec['date'])}:{ab[0]}@{ab[1]}"
                # 赛前语境: 两队当时的累计战绩(赛程语境)
                def form(a):
                    w = wl.get(a)
                    return f"{w['w']}-{w['l']}" if w else "0-0"
                node(gid, "game", date=ev.get("date", rec["date"]),
                     home=ab[1], away=ab[0], score=f"{sc[1]}-{sc[0]}",
                     homeForm=form(ab[1]), awayForm=form(ab[0]),
                     season="2025-26")
                games += 1
                for i, c in enumerate(cs):
                    o = 1 - i
                    edge(f"team:{ab[i]}", "plays_game", gid, side="home" if i == 1 else "away")
                    if sc[i] > sc[o]:
                        edge(f"team:{ab[i]}", "wins_game", gid, margin=sc[i] - sc[o])
                    w = wl.setdefault(ab[i], {"w": 0, "l": 0, "pf": 0, "pa": 0})
                    w["w" if sc[i] > sc[o] else "l"] += 1
                    w["pf"] += sc[i]; w["pa"] += sc[o]
                # 每场最佳球员 -> player-led-game
                for i, c in enumerate(cs):
                    for l in c.get("leaders", []) or []:
                        cat = l.get("name")
                        for x in l.get("leaders", []) or []:
                            a = x.get("athlete") or {}
                            if not a.get("displayName"):
                                continue
                            nm = a["displayName"]
                            node(f"player:{nm}", "player", name=nm)
                            edge(gid, "led_by", f"player:{nm}", cat=cat, val=x.get("displayValue"))
                            if cat == "points":
                                edge(f"player:{nm}", "scored_in", gid, val=x.get("displayValue"))

    # 4.5 场馆节点(来自赛程 venue 字段) + 球队主场关系
    vmap, team_home = {}, {}
    for line in (RAW_E / "scoreboard_cache.jsonl").open(encoding="utf-8"):
        for ev in json.loads(line).get("events", []):
            comp = (ev.get("competitions") or [{}])[0]
            v = comp.get("venue") or {}
            if not v.get("fullName"):
                continue
            vid = f"arena:{v.get('id')}"
            if vid not in vmap:
                vmap[vid] = True
                node(vid, "arena", name=v["fullName"],
                     city=(v.get("address") or {}).get("city", ""),
                     state=(v.get("address") or {}).get("state", ""))
            cs = comp.get("competitors") or []
            if len(cs) == 2 and not comp.get("neutralSite"):
                ab = ABBR_FIX.get(cs[1]["team"].get("abbreviation"), cs[1]["team"].get("abbreviation"))
                team_home.setdefault(ab, Counter())[vid] += 1
    for ab, cnt in team_home.items():
        if cnt:
            edge(f"team:{ab}", "home_venue", cnt.most_common(1)[0][0], games=cnt.most_common(1)[0][1])

    # 5) 由比赛结果计算排名(25-26 常规赛语境)
    for ab, w in wl.items():
        if f"team:{ab}" in nodes:
            nodes[f"team:{ab}"].update({"wins": w["w"], "losses": w["l"],
                                        "winPct": round(w["w"] / max(1, w["w"] + w["l"]), 3),
                                        "ppg": round(w["pf"] / max(1, w["w"] + w["l"]), 1),
                                        "oppPpg": round(w["pa"] / max(1, w["w"] + w["l"]), 1)})
    for conf in set(CONF_MAP.values()):
        rank = sorted([(n["id"], n.get("winPct", 0)) for n in nodes.values()
                       if n["type"] == "team" and n.get("conf") == conf and "winPct" in n],
                      key=lambda x: -x[1])
        for i, (tid, _) in enumerate(rank, 1):
            nodes[tid]["confRank"] = i
            edge(tid, "ranked", f"conf:{conf}", seed=i)

    # 6) 落盘
    with (KG / "nodes.jsonl").open("w", encoding="utf-8") as f:
        for n in nodes.values():
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    with (KG / "edges.jsonl").open("w", encoding="utf-8") as f:
        for e in edges:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    try:
        import networkx as nx
        G = nx.DiGraph()
        for n in nodes.values():
            attrs = {k: str(v) for k, v in n.items() if k not in ("id", "type")}
            G.add_node(n["id"], type=n.get("type", ""), **attrs)
        for e in edges:
            G.add_edge(e["src"], e["dst"], rel=e.get("rel", ""), **{k: str(v) for k, v in e.items() if k not in ("src", "dst", "rel")})
        nx.write_graphml(G, str(KG / "graph.graphml"))
        gstat = f"graphml nodes={G.number_of_nodes()} edges={G.number_of_edges()}"
    except Exception as ex:
        gstat = f"graphml skip: {ex}"
    tc = Counter(n["type"] for n in nodes.values())
    stats = (f"# KG 统计\n\n- nodes: {dict(tc)} (total {len(nodes)})\n- edges: {len(edges)}\n- games: {games}\n"
             f"- players(from rosters): {n_players}\n- {gstat}\n- season: 2025-26 (ESPN 公开 API)\n")
    (KG / "KG_STATS.md").write_text(stats, encoding="utf-8")
    log(stats)

    # 7) 球队画像 md (进向量语料) —— 结构化数据 + 风格画像融合
    out_d = PROC / "teams_profile"
    import shutil
    shutil.rmtree(out_d, ignore_errors=True)
    out_d.mkdir(exist_ok=True)
    # 聚合: 每队单场得分别次数
    pts_led = {}
    for e in edges:
        if e.get("rel") == "led_by" and e.get("cat") == "points":
            g = nodes.get(e["src"], {})
            home, away = g.get("home"), g.get("away")
            p = nodes.get(e["dst"], {})
            side = home if p.get("team_abbr") == home else (away if p.get("team_abbr") == away else None)
            if side:
                pts_led.setdefault(side, []).append((e["dst"], e.get("val", "")))
    for ab, s in styles.items():
        t = nodes.get(f"team:{ab}", {})
        rost = [nodes[k] for k in nodes if k.startswith("player:") and nodes[k].get("team_abbr") == ab]
        rost.sort(key=lambda x: (x.get("pos") or "ZZ"))
        lines = [f"# {s.get('name_cn','')} ({ab}) 球队档案 2025-26", "",
                 f"- 分区: {t.get('conf','')} | 战绩: {t.get('wins','-')}胜{t.get('losses','-')}负 "
                 f"(胜率 {t.get('winPct','-')}, 分区第 {t.get('confRank','-')})",
                 f"- 场均得/失分: {t.get('ppg','-')} / {t.get('oppPpg','-')}",
                 f"- 主教练: {t.get('coach','')}",
                 f"- 风格标签: {t.get('style_tags','')}",
                 f"- 战术偏好: {t.get('tactics','')}",
                 f"- 核心与位置需求: {t.get('needs','')}", "",
                 "## 名单（ESPN, 截至 2026-10）", "",
                 "| 位置 | 球员 | 号码 | 身高 | 年龄 |", "|---|---|---|---|---|"]
        for p in rost:
            lines.append(f"| {p.get('pos','')} | {p.get('name','')} | {p.get('num','')} | {p.get('ht','')} | {p.get('age','')} |")
        pl = pts_led.get(ab, [])
        if pl:
            lines += ["", f"## 单场队内得分王（共 {len(pl)} 场, ESPN leaders 聚合）", ""]
            cnt = Counter(p for p, _ in pl)
            for nm, c in cnt.most_common(8):
                lines.append(f"- {nm.replace('player:','')}: {c} 场队内得分王（最近 {pl[0][1]}, 样本首场 {pl[-1][1]}）")
        save_md("teams_profile", f"team_{ab}",
                {"domain": "B_team", "source": "ESPN 公开 API + 项目风格画像(自研)",
                 "url": f"https://www.espn.com/nba/team/_/name/{ab}",
                 "license": "数据事实 ESPN 公开接口(内部研究用); 画像为本项目原创", "title": f"{s.get('name_cn','')} ({ab}) 球队档案"}, "\n".join(lines))
    log(f"[profiles] 30 team profiles -> processed/teams_profile/")

if __name__ == "__main__":
    main()
