# -*- coding: utf-8 -*-
"""KB 语料 -> Omni-LoRA train.jsonl 供数(对齐服务器 v1 格式)
v1 模板(服务器 datasets/pairs/train.jsonl, CCTV para 4665 段):
  instruction: "比赛解说任务。比赛时间 {m:ss}，前文:{prev}。按副语言条件 [emotion=e][rate=r][pause=p] 生成下一句中文篮球解说(输出以条件标签开头):"
  output:      "[emotion=e][rate=r][pause=p] {text}"
v2 扩展源:
  A. yt_commentary 47 场英文转写 -> 英文同模板(合并字幕碎片成句)
  B. asr_zh 31 篇(nbacn/bili, 排除 cctv_full* 防与 v1 重复) -> 派生 rate/pause
  C. style_pair 风格窗口 -> 事件流(PBP)+风格槽位 的多句样本
输出: processed/pairing/kb_train_v2.jsonl + kb_val_v2.jsonl(5%)
"""
import sys, json, re, random, pathlib, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log

random.seed(1010)
OUT_DIR = ROOT / "processed" / "pairing"
EN_PER_GAME_CAP = 400   # 每场英文最多采样句数(防单场统治)
EN_TOTAL_CAP = 6000
TS_RANGE = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})-(\d{2}):(\d{2}):(\d{2})\]\s*(.+)$")
TS_POINT = re.compile(r"^\[(\d{2}):(\d{2}):(\d{2})\]\s*(.+)$")


def mmss(sec):
    return f"{sec // 60}:{sec % 60:02d}"


def tags(emotion, rate, pause):
    return f"[emotion={emotion}][rate={rate:.1f}][pause={pause:.1f}]"


def zh_instruction(t, prev, tag):
    return (f"比赛解说任务。比赛时间 {mmss(t)}，前文:{prev[:50] or '(开场)'}。"
            f"按副语言条件 {tag} 生成下一句中文篮球解说(输出以条件标签开头):")


def en_instruction(t, prev, tag):
    return (f"比赛解说任务。比赛时间 {mmss(t)}，prev:{prev[:70] or '(tip-off)'}。"
            f"按副语言条件 {tag} 生成下一句英文篮球解说(输出以条件标签开头):")


def from_yt_en():
    """47 场 YouTube 自动字幕: [HH:MM:SS] 单时间戳碎片 -> 合并成句 -> 样本"""
    samples = []
    files = sorted((ROOT / "processed" / "yt_commentary").glob("yt_*.md"))
    for f in files:
        lines = f.read_text(encoding="utf-8").splitlines()
        raw = []
        for ln in lines:
            m = TS_POINT.match(ln.strip())
            if m:
                h, mi, s, txt = m.groups()
                raw.append((int(h) * 3600 + int(mi) * 60 + int(s), txt.strip()))
        if not raw:
            continue
        # 合并碎片: 时间间隔<=4s 且词数<18; 标点结尾即断
        utts, cur, t0, last = [], [], raw[0][0], raw[0][0]
        for t, txt in raw:
            if cur and (t - last > 4 or len(cur) >= 8):
                utts.append((t0, " ".join(cur)))
                cur, t0 = [], t
            cur.append(txt)
            last = t
            if len(cur) >= 4 and txt.rstrip().endswith((".", "!", "?")):
                utts.append((t0, " ".join(cur)))
                cur = []
        if cur:
            utts.append((t0, " ".join(cur)))
        utts = [(t, u) for t, u in utts if 25 <= len(u) <= 220]
        if len(utts) > EN_PER_GAME_CAP:
            k = len(utts) / EN_PER_GAME_CAP
            utts = [utts[int(i * k)] for i in range(EN_PER_GAME_CAP)]
        prev = ""
        for t, u in utts:
            rate = len(u) / max(4.0, min(12.0, (u.count(" ") + 1) * 0.38))
            tag = tags("neutral", rate, 0.0)
            samples.append({"instruction": en_instruction(t, prev, tag), "output": f"{tag} {u}"})
            prev = u
    random.shuffle(samples)
    return samples[:EN_TOTAL_CAP]


def from_asr_zh():
    """nbacn/bili 中文 ASR: 派生 rate=len/dur, pause=与前段间隙"""
    samples = []
    d = ROOT / "processed" / "asr_zh"
    for f in sorted(d.glob("*.md")):
        if f.name.startswith("cctv_full"):  # v1(服务器 para) 已覆盖该场
            continue
        segs = []
        for ln in f.read_text(encoding="utf-8").splitlines():
            m = TS_RANGE.match(ln.strip())
            if m:
                h1, m1, s1, h2, m2, s2, txt = m.groups()
                t0 = int(h1) * 3600 + int(m1) * 60 + int(s1)
                t1 = int(h2) * 3600 + int(m2) * 60 + int(s2)
                segs.append((t0, t1, txt.strip()))
        prev_end, prev_txt = None, ""
        for t0, t1, txt in segs:
            dur = max(1.0, t1 - t0)
            if not (2 <= len(txt) <= 80):
                continue
            rate = min(8.0, len(txt) / dur)
            pause = max(0.0, t0 - prev_end) if prev_end is not None else 0.0
            tag = tags("neutral", rate, min(pause, 9.9))
            samples.append({"instruction": zh_instruction(t0, prev_txt, tag), "output": f"{tag} {txt}"})
            prev_end, prev_txt = t1, txt
    return samples


def from_style_pair():
    """风格配对窗口: 事件流+槽位 -> 多句解说"""
    f = OUT_DIR / "style_pair_0022500491.md"
    if not f.exists():
        return []
    text = f.read_text(encoding="utf-8")
    samples = []
    # 窗口块: ## Qn · 中文风格窗口 HH:MM:SS-HH:MM:SS（...） 后跟 [ts] 行
    blocks = re.split(r"^## ", text, flags=re.M)[1:]
    for b in blocks:
        m = re.match(r"(Q\d) · 中文风格窗口 (\d{2}:\d{2}:\d{2})-(\d{2}:\d{2}:\d{2})", b)
        if not m:
            continue
        q, t0s, t1s = m.groups()
        zh_lines = re.findall(r"^\[(\d{2}:\d{2}:\d{2})\] (.+)$", b, flags=re.M)
        pbp_lines = re.findall(r"^- \[(Q\d [\d:]+)\] (.+)$", b, flags=re.M)
        slot_m = re.search(r"槽位: (.+)$", b, flags=re.M)
        slot = slot_m.group(1).strip() if slot_m else "常规攻防解说"
        if not zh_lines:
            continue
        t0 = sum(int(x) * 60 ** i for i, x in enumerate(reversed(t0s.split(":"))))
        events = "\n".join(f"- [{c}] {tx}" for c, tx in pbp_lines[:8])
        for i in range(0, len(zh_lines), 10):
            chunk = zh_lines[i:i + 10]
            joined = " ".join(t for _, t in chunk)
            tag = tags("engaged", 4.2, 0.3)
            samples.append({
                "instruction": (f"比赛解说任务。比赛时间 {mmss(t0 + i * 3)}，Q{q} 风格窗口({t0s}-{t1s})，槽位: {slot}。"
                                f"参考事件流:\n{events}\n按副语言条件 {tag} 生成连续多句中文篮球解说(输出以条件标签开头):"),
                "output": f"{tag} {joined}"})
    return samples


def main():
    en = from_yt_en()
    zh = from_asr_zh()
    sp = from_style_pair()
    log(f"[src] en={len(en)} zh={len(zh)} style_pair={len(sp)}")
    allrows = en + zh + sp
    seen, rows = set(), []
    for r in allrows:
        h = hashlib.md5(r["instruction"].encode()).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        rows.append(r)
    random.shuffle(rows)
    n_val = max(20, len(rows) // 20)
    val, train = rows[:n_val], rows[n_val:]
    (OUT_DIR / "kb_train_v2.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in train), encoding="utf-8")
    (OUT_DIR / "kb_val_v2.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in val), encoding="utf-8")
    log(f"[DONE] train={len(train)} val={len(val)} -> processed/pairing/kb_train_v2.jsonl")


if __name__ == "__main__":
    main()
