# -*- coding: utf-8 -*-
"""ZCode 内标注: 逐段读转写文本, 产出 style/emotion/rate/event_hint 标注 jsonl (倒序错开后台驱动)。
直接调用 glm_client (会话内, 不占额外配额通道); 每文件限 120 段, 断点续跑。
"""
import sys, json, re, time, pathlib
KB = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
SRC = KB / "processed" / "yt_commentary"
OUT = KB / "processed" / "style_tags"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, r'D:/Desktop/NBA AWS/skills/glm-kb-annotate/scripts')
from glm_client import chat, extract_json

SYSTEM = ("你是解说语料标注器。对每条解说文本输出一行 JSON:"
          '{"i":序号,"style":"play_by_play|color|humor|teaching|hype","emotion":"neutral|excited|tense|disappointed",'
          '"rate":"slow|medium|fast","event_hint":"所描述的球场事件(<=12字)"}。只输出 JSON 数组, 不解释。')
CAP = 120

def segs_of(md):
    t = md.read_text(encoding="utf-8", errors="replace")
    return [(m.group(1), m.group(2).strip())
            for m in re.finditer(r"\[(\d{2}:\d{2}:\d{2})[^\]]*\]\s*(.+)", t)
            if len(m.group(2).strip()) >= 8][:CAP]

def main(bvids):
    for bvid in bvids:
        md = SRC / f"{bvid}.md"
        if not md.exists():
            print(f"[skip] {bvid}")
            continue
        out = OUT / f"{bvid}.jsonl"
        done = set()
        if out.exists():
            for l in out.open(encoding="utf-8"):
                try:
                    r = json.loads(l)
                    done.add(f"{r.get('t')}|{r.get('text', '')[:30]}")
                except Exception:
                    pass
        segs = segs_of(md)
        todo = [(i, (t, s)) for i, (t, s) in enumerate(segs)
                if f"{t}|{s[:30]}" not in done]
        print(f"[{bvid}] segs={len(segs)} todo={len(todo)}", flush=True)
        if not todo:
            continue
        with out.open("a", encoding="utf-8") as w:
            for i in range(0, len(todo), 15):
                chunk = todo[i:i + 15]
                prompt = "\n".join(f"{k}. {s[:170]}" for k, (t, s) in enumerate(chunk))
                txt = chat("glm-5.3-flash", f"标注以下 {len(chunk)} 条解说:\n{prompt}", system=SYSTEM,
                           temperature=0.0, max_tokens=150 * len(chunk) + 150)
                arr = extract_json(txt)
                if isinstance(arr, dict):
                    arr = arr.get("items") or arr.get("results")
                if not isinstance(arr, list):
                    # 容错: GLM 常返回逐行 JSONL —— 逐行解析
                    arr = []
                    for line in txt.splitlines():
                        line = line.strip().rstrip(",")
                        if line.startswith("{") and line.endswith("}"):
                            try:
                                arr.append(json.loads(line))
                            except Exception:
                                pass
                if not isinstance(arr, list) or not arr:
                    print(f"  [skip batch {i}] 无有效标签", flush=True)
                    continue
                for k, tag in enumerate(arr[:len(chunk)]):
                    _, (t, s) = chunk[k]  # todo 元素是 (i,(t,s)),先丢弃 i 再解包时间戳/文本
                    w.write(json.dumps({"t": t, "text": s,
                                        "style": tag.get("style", ""), "emotion": tag.get("emotion", ""),
                                        "rate": tag.get("rate", ""), "event_hint": tag.get("event_hint", "")},
                                       ensure_ascii=False) + "\n")
                w.flush()
                time.sleep(2)
        print(f"[done] {bvid} -> {out.name}", flush=True)

if __name__ == "__main__":
    main(sys.argv[1:])
