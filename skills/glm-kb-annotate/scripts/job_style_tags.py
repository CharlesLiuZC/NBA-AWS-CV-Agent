# -*- coding: utf-8 -*-
"""Job B: 解说逐字稿 → 逐段风格/条件标签标注 → kb_train_v3 增强。
输入: transcript jsonl(逐条 {start,end,text}) 或 md; GLM-5.3-flash 逐批输出:
  {style: play_by_play/color/humor/teaching/hype, emotion: neutral/excited/tense/disappointed,
   rate: slow/medium/fast, event_hint: 描述的球场事件}
输出: processed/style_tags/<源>.jsonl —— 与 kb_train_v2.jsonl 合并即成带情绪监督的训练集。
"""
import sys, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
sys.path.insert(0, r'D:/Desktop/NBA AWS/knowledge_base/scripts')
from glm_client import chat, extract_json
from common import log
from common import ROOT, log

MODEL = "glm-5.3-flash"
OUT = ROOT / "processed" / "style_tags"
SYSTEM = ("你是解说语料标注器。对每条解说文本输出一行 JSON:"
          '{"i":序号,"style":"play_by_play|color|humor|teaching|hype","emotion":"neutral|excited|tense|disappointed",'
          '"rate":"slow|medium|fast","event_hint":"所描述的球场事件(<=12字)"}。只输出 JSON 数组, 不解释。')

def tag_batch(lines):
    prompt = "\n".join(f'{i}. {t[:180]}' for i, t in enumerate(lines))
    txt = chat(MODEL, f"对以下 {len(lines)} 条解说文本逐条标注:\n{prompt}", system=SYSTEM,
               temperature=0.0, max_tokens=200 * len(lines) + 200)
    j = extract_json(txt)
    if isinstance(j, dict):
        j = j.get("items") or j.get("results")
    return j if isinstance(j, list) else None

def process_transcript(md_path, batch=12, limit=400):
    OUT.mkdir(parents=True, exist_ok=True)
    text = md_path.read_text(encoding="utf-8", errors="replace")
    segs = []
    for m in __import__("re").finditer(r"\[(\d{2}:\d{2}:\d{2})[^\]]*\]\s*(.+)", text):
        t, s = m.group(1), m.group(2).strip()
        if len(s) >= 8:
            segs.append((t, s))
    segs = segs[:limit]
    out = OUT / f"{md_path.stem}.jsonl"
    done = {json.loads(l)["i"] for l in out.open(encoding="utf-8")} if out.exists() else set()
    with out.open("a", encoding="utf-8") as w:
        for i in range(0, len(segs), batch):
            chunk = segs[i:i + batch]
            idxs = list(range(i, i + len(chunk)))
            if all(ix in done for ix in idxs):
                continue
            tags = tag_batch([t for _, t in chunk])
            if not tags:
                continue
            for k, tag in enumerate(tags[:len(chunk)]):
                if idxs[k] in done:
                    continue
                w.write(json.dumps({"t": chunk[k][0], "text": chunk[k][1], **tag},
                                   ensure_ascii=False) + "\n")
            done.update(idxs[:len(tags)])
            out.flush()
            time.sleep(1.5)
    log(f"[DONE] {md_path.stem} segs={len(segs)}")

if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else "yt_commentary"
    d = ROOT / "processed" / src
    def exhausted(md, cap=400):
        o = OUT / f"{md.stem}.jsonl"
        return o.exists() and sum(1 for _ in o.open(encoding="utf-8")) >= cap
    files = [md for md in sorted(d.glob("*.md")) if not exhausted(md)][:3] if d.exists() else []
    for f in files:
        process_transcript(f)
        time.sleep(3)
    print("done")
