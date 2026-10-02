# -*- coding: utf-8 -*-
"""统一语料：processed/**/*.md -> corpus.jsonl + 统计 + 源清单。"""
import sys, json, pathlib, hashlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import PROC, ROOT, log

MIN_CHARS = 280

def parse_md(p):
    text = p.read_text(encoding="utf-8", errors="replace")
    meta, body = {}, text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[4:end].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            body = text[end + 4:]
    return meta, body.strip()

def main():
    out = ROOT / "corpus.jsonl"
    stats = {}
    n = 0
    seen_titles = set()
    RELEVANCE = ("basketball", "nba", "basket ball", "篮")  # 学术源相关性门槛
    with out.open("w", encoding="utf-8") as w:
        for p in sorted(PROC.rglob("*.md")):
            rel = p.relative_to(PROC).as_posix()
            sub = rel.split("/", 1)[0]
            meta, body = parse_md(p)
            if len(body) < MIN_CHARS:
                stats.setdefault(sub, [0, 0])
                continue
            title = meta.get("title", p.stem)
            # 精炼: 学术源(arxiv/openalex/doaj)标题去重 + 相关性过滤
            if sub in ("arxiv", "openalex", "doaj"):
                key = "".join(ch for ch in title.lower() if ch.isalnum())
                if key in seen_titles:
                    s = stats.setdefault(sub + "_dedup", [0, 0]); s[0] += 1
                    continue
                head = (title + body[:600]).lower()
                if not any(r in head for r in RELEVANCE):
                    s = stats.setdefault(sub + "_irrelevant", [0, 0]); s[0] += 1
                    continue
                seen_titles.add(key)
            doc_id = hashlib.sha1(rel.encode()).hexdigest()[:12]
            rec = {"id": doc_id, "path": rel, "group": sub,
                   "title": meta.get("title", p.stem),
                   "domain": meta.get("domain", sub),
                   "source": meta.get("source", ""),
                   "url": meta.get("url", ""),
                   "license": meta.get("license", ""),
                   "chars": len(body), "text": body}
            w.write(json.dumps(rec, ensure_ascii=False) + "\n")
            s = stats.setdefault(sub, [0, 0])
            s[0] += 1; s[1] += len(body)
            n += 1
    log(f"corpus docs={n} -> {out}")
    for k, (c, ch) in sorted(stats.items()):
        log(f"  {k}: {c} docs, {ch} chars")
    (ROOT / "corpus_stats.json").write_text(
        json.dumps({k: {"docs": v[0], "chars": v[1]} for k, v in stats.items()},
                   ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
