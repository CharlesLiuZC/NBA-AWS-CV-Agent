# -*- coding: utf-8 -*-
"""解说风格配对样本: 同一场 CCTV 中文 ASR ↔ ESPN 英文 PBP
- ASR 抽纯中文高密度"风格窗口"(90s 滑窗按术语密度选优)
- PBP 取同节关键球员事件行对照
- 产出 processed/pairing/style_pair_<gameId>.md + 修补 game_commentary_map.csv
可复用: 改 ASR_FILE/PBP_FILE/GAME_META 即可配对其他场次。
"""
import sys, re, csv, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md

GAME_ID = "0022500491"
GAME_META = {"date": "2026-01-04", "matchup": "HOU@DAL", "score": "DAL 110-104 HOU",
             "eid": "401810346"}
ASR_FILE = ROOT / "processed" / "asr_zh" / "cctv_full_0022500491.md"
PBP_FILE = ROOT / "processed" / "espn_pbp" / "pbp_20260103_401810346.md"

# 关键球员中文名(ASR 侧) —— 覆盖两队主力+转写别名
ZH_TERMS = ["杜兰特", "申京", "神经", "阿门", "唐姆森", "汤普森", "加巴尔", "贾巴里",
            "小贾", "小甲", "谢弗德", "伊森", "亚当斯", "范弗里特", "范乔丹",
            "戴维斯", "浓眉", "弗拉格", "欧文", "克里斯蒂", "加福德", "莱夫利",
            "华盛顿", "三分", "篮板", "助攻", "挡拆", "换防", "防", "快攻", "转换",
            "盖帽", "抢断", "失误", "扣篮", "中距离"]
EN_PLAYERS = ["Durant", "Davis", "Sengun", "Thompson", "Flagg", "Irving", "Christie",
              "Gafford", "Lively", "Washington", "Sheppard", "Eason", "Adams",
              "VanVleet", "Smith"]
TURN_WORDS = {"对", "是的", "哇", "好球", "来了", "没错", "嗯", "诶", "哎", "哦",
              "好", "是", "进了", "漂亮", "厉害"}

TS_RE = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})-(\d{2}):(\d{2}):(\d{2})\]\s*(.+)$")


def mins(m):
    return m * 60


# 本场人工校定的节次边界(分钟): 依据 关键词首现(第一节01:03/首节01:09/半场01:35:20/第三节02:10与02:24)
# + 中场休息段 01:35-01:50 + 收官段 02:32 仍在 Q4 推定; quarter_bounds() 的自动锚点不可靠时用此值
GAME_BOUNDS = {1: (mins(55), mins(70)), 2: (mins(70), mins(95)),
               3: (mins(110), mins(145)), 4: (mins(145), mins(175))}


def load_asr():
    segs = []
    for ln in ASR_FILE.read_text(encoding="utf-8").splitlines():
        m = TS_RE.match(ln.strip())
        if not m:
            continue
        h1, m1, s1, h2, m2, s2, txt = m.groups()
        t0, t1 = int(h1) * 3600 + int(m1) * 60 + int(s1), int(h2) * 3600 + int(m2) * 60 + int(s2)
        segs.append({"t0": t0, "t1": t1 or t0 + 3, "text": txt.strip()})
    return segs


def is_pure_zh(txt):
    letters = sum(c.isascii() and c.isalpha() for c in txt)
    has_cjk = any("\u4e00" <= c <= "\u9fff" for c in txt)
    return has_cjk and letters / max(1, len(txt)) < 0.15


def quarter_bounds(segs):
    """关键词锚点(单调递增) + 比例兜底, 返回 4 个 (start,end) 秒区间"""
    anchors, last = {}, 0
    for kw, q in [("第一节", 1), ("首节", 1), ("第二节", 2), ("次节", 2),
                  ("第三节", 3), ("第四节", 4), ("末节", 4)]:
        for s in segs:
            if s["t0"] > last + 60 and kw in s["text"]:
                anchors.setdefault(q, s["t0"])
                last = s["t0"]
                break
    dur = segs[-1]["t1"] if segs else 11750
    default = {1: int(dur * 0.16), 2: int(dur * 0.34), 3: int(dur * 0.50), 4: int(dur * 0.66)}
    starts = {q: min(anchors.get(q, default[q]), default.get(q + 1, dur) - 600) for q in (1, 2, 3, 4)}
    bounds = {}
    for q in (1, 2, 3, 4):
        nxt = starts.get(q + 1, min(starts[4] + int(dur * 0.20), dur))
        bounds[q] = (starts[q], max(starts[q] + 300, nxt - 1))
    return bounds


def score_window(ws, we, zh_segs):
    hits, turns, chars, n = 0, 0, 0, 0
    for s in zh_segs:
        if ws <= s["t0"] < we:
            n += 1
            chars += len(s["text"])
            hits += sum(1 for t in ZH_TERMS if t in s["text"])
            if s["text"] in TURN_WORDS or len(s["text"]) <= 3:
                turns += 1
    if n < 6:
        return None
    return {"ws": ws, "we": we, "n": n, "hits": hits, "turns": turns,
            "avg_chars": round(chars / n, 1), "score": hits + 0.1 * n + turns * 0.5}


def best_windows(bounds, zh_segs, per_q):
    chosen = []
    for q, (qs, qe) in bounds.items():
        cands = []
        w = 90
        t = qs
        while t + w <= qe:
            r = score_window(t, t + w, zh_segs)
            if r:
                r["q"] = q
                cands.append(r)
            t += 45
        cands.sort(key=lambda x: -x["score"])
        got = 0
        for c in cands:
            if got >= (per_q if q < 4 else per_q + 1):
                break
            if any(not (c["we"] <= p["ws"] or p["we"] <= c["ws"]) for p in chosen):
                continue
            chosen.append(c)
            got += 1
    return sorted(chosen, key=lambda x: x["ws"])


def load_pbp():
    out = []
    for ln in PBP_FILE.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^- \[Q(\d) ([\d:]+)\] (.+)$", ln.strip())
        if m:
            out.append({"q": int(m.group(1)), "clock": m.group(2), "text": m.group(3)})
    return out


def fmt_ts(sec):
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def style_tags(win, zh_segs):
    tags = []
    texts = [s["text"] for s in zh_segs if win["ws"] <= s["t0"] < win["we"]]
    joined = "".join(texts)
    shorts = sum(1 for t in texts if len(t) <= 8)
    if shorts >= max(3, len(texts) * 0.3) and any(any(w in t for w in ("好球", "哇", "进了", "漂亮")) for t in texts):
        tags.append("Breen式克制爆点(短句+事件高光)")
    if any(w in joined for w in ("涮", "刷", "铛", "唰", "哐", "轰", "咔", "叮")):
        tags.append("Harlan式拟声细节")
    longs = [t for t in texts if len(t) >= 20 and any(w in t for w in ("状态", "斗志", "心态", "天赋", "历史", "赛季", "能力"))]
    if len(longs) >= 3:
        tags.append("徐静雨式人物叙事(长句评述)")
    if not tags:
        tags.append("常规攻防解说(信息流)")
    return tags


def patch_map():
    mp = ROOT / "kg" / "game_commentary_map.csv"
    rows = list(csv.DictReader(mp.open(encoding="utf-8-sig")))
    fields = ["gameId", "date", "matchup", "asset_type", "asset", "label", "date_verified"]
    fixed = 0
    for r in rows:
        if r["gameId"] == "0022500160" and r.get("asset_type") == "cctv_mp4_zh":
            r["gameId"], r["date"], r["matchup"] = GAME_ID, GAME_META["date"], GAME_META["matchup"]
            r["date_verified"] = "Y"
            r["label"] = "CCTV/腾讯 全场中文解说 3h15m(实为0104场,ASR内容证实)"
            fixed += 1
    have = {(r["gameId"], r["asset_type"], r["asset"]) for r in rows}
    add = [{"gameId": GAME_ID, "date": GAME_META["date"], "matchup": GAME_META["matchup"],
            "asset_type": "cctv_asr_zh", "asset": r"processed\asr_zh\cctv_full_0022500491.md",
            "label": "CCTV/腾讯 全场中文解说 ASR(DAL 110-104 HOU)", "date_verified": "Y"},
           {"gameId": GAME_ID, "date": GAME_META["date"], "matchup": GAME_META["matchup"],
            "asset_type": "style_pair", "asset": rf"processed\pairing\style_pair_{GAME_ID}.md",
            "label": "中英解说风格配对样本", "date_verified": "Y"}]
    n = 0
    for a in add:
        if (a["gameId"], a["asset_type"], a["asset"]) not in have:
            rows.append(a)
            n += 1
    with mp.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    log(f"[map] fixed={fixed} added={n} total={len(rows)}")


def main():
    segs = load_asr()
    zh = [s for s in segs if is_pure_zh(s["text"])]
    log(f"[asr] {len(segs)} segs, 纯中文 {len(zh)}")
    bounds = GAME_BOUNDS if GAME_ID == "0022500491" else quarter_bounds(zh)
    log(f"[bounds] " + " ".join(f"Q{q}:{fmt_ts(b[0])}-{fmt_ts(b[1])}" for q, b in bounds.items()))
    wins = best_windows(bounds, zh, per_q=1)
    pbp = load_pbp()
    lines = [f"# 解说风格配对样本：{GAME_META['matchup']} {GAME_META['date']}（{GAME_META['score']}）", "",
             f"- 中文侧: processed/asr_zh/cctv_full_{GAME_ID}.md（CCTV/腾讯 双解说全场 ASR，时间戳对齐）",
             f"- 英文侧: processed/espn_pbp/pbp_20260103_{GAME_META['eid']}.md（ESPN 官方逐回合）",
             f"- 用途: 48 秒解说风格槽位训练样本（克制爆点/拟声细节/人物叙事）；{len(wins)} 个窗口", ""]
    for wq in wins:
        q = wq["q"]
        lines += [f"## Q{q} · 中文风格窗口 {fmt_ts(wq['ws'])}-{fmt_ts(wq['we'])}（术语命中 {wq['hits']}，{wq['n']} 段）", ""]
        lines += [f"[{fmt_ts(s['t0'])}] {s['text']}" for s in zh if wq["ws"] <= s["t0"] < wq["we"]]
        lines.append("")
        pl = [p for p in pbp if p["q"] == q and any(k in p["text"] for k in EN_PLAYERS)]
        key = [p for p in pl if any(k in p["text"] for k in ("makes", "misses", "blocks", "steals", "rebound", "free throw"))]
        lines += [f"### Q{q} · 英文 PBP 对照（同节关键球员事件，取 {min(14, len(key))} 条）", ""]
        lines += [f"- [Q{p['q']} {p['clock']}] {p['text']}" for p in key[:14]]
        lines.append("")
        tags = style_tags(wq, zh)
        lines += ["### 风格注记", "",
                  f"- 句均 {wq['avg_chars']} 字 | 短句/应答轮 {wq['turns']} 次 | 槽位: {'；'.join(tags)}", ""]
    lines += ["## 全场风格总结（供 48s 解说提示词参考）", "",
              "- 中文双解说：高密度口语轮次 + 球员昵称（神经/浓眉/小贾）+ 数据即时引用（命中率/近况），叙事与战术点评交替。",
              "- 英文官方 PBP：单行事件句式（player + action + result），克制无修饰，适合做事件骨架对齐。",
              "- 配对用法：英文行提供事实骨架与时间锚，中文窗口提供风格血肉；48s 解说按槽位混排。",
              ""]
    save_md("pairing", f"style_pair_{GAME_ID}",
            {"domain": "B_pairing", "source": "本项目配对管线(ASR×PBP)",
             "url": f"https://www.espn.com/nba/game/_/gameId/{GAME_META['eid']}",
             "license": "本项目原创", "title": f"中英解说风格配对 {GAME_META['matchup']} {GAME_META['date']}"},
            "\n".join(lines))
    patch_map()
    log(f"[DONE] style_pair_{GAME_ID}: {len(wins)} windows")


if __name__ == "__main__":
    main()
