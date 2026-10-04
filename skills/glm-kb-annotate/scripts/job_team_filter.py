# -*- coding: utf-8 -*-
"""Job C: HOU/DAL RAG 纯度过滤 — 语料逐篇按队相关度分类, 修复'跨对手混入'。
输出: processed/team_filter/index.jsonl {path, teams:[HOU/DAL/both/none], confidence, reason}
供 RAG 检索按队过滤(路线图 #18)。
"""
import sys, json, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from glm_client import chat, extract_json
sys.path.insert(0, r'D:/Desktop/NBA AWS/knowledge_base/scripts')
from common import ROOT, log

MODEL = "glm-5.3-flash"
OUT = ROOT / "processed" / "team_filter"
SYSTEM = ("你是 NBA 语料分类器。判断文档与哪队强相关: 输出 JSON "
          '{"teams":["HOU","DAL","both","none"],"confidence":0-1,"reason":"<=20字"}。'
          "HOU=休斯顿火箭, DAL=达拉斯独行侠。只依据文本内容。")

def classify(path, head=1200):
    text = path.read_text(encoding="utf-8", errors="replace")[:head]
    txt = chat(MODEL, f"文档标题与正文:\n{path.stem}\n{text}", system=SYSTEM, temperature=0.0, max_tokens=200)
    j = extract_json(txt)
    return j if j and j.get("teams") else None

def main(groups, limit=200):
    OUT.mkdir(parents=True, exist_ok=True)
    done_f = OUT / "index.jsonl"
    done = {json.loads(l)["path"] for l in done_f.open(encoding="utf-8")} if done_f.exists() else set()
    files = []
    for g in groups:
        files += list((ROOT / "processed" / g).rglob("*.md"))
    files = [f for f in files if str(f.relative_to(ROOT / "processed")) not in done][:limit]
    n = 0
    with done_f.open("a", encoding="utf-8") as w:
        for p in files:
            rel = str(p.relative_to(ROOT / "processed"))
            try:
                j = classify(p)
            except Exception as e:
                log(f"[FAIL] {rel[:40]}: {repr(e)[:60]}"); continue
            if j:
                w.write(json.dumps({"path": rel, **j}, ensure_ascii=False) + "\n")
                n += 1
                if n % 20 == 0:
                    w.flush(); log(f"[progress] {n}")
            time.sleep(0.8)
    log(f"[DONE] classified={n}")

if __name__ == "__main__":
    groups = sys.argv[1].split(",") if len(sys.argv) > 1 else ["gameday_1010", "espn_tactics", "hou_dal", "hou_dal_enwiki"]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 200
    main(groups, limit)
