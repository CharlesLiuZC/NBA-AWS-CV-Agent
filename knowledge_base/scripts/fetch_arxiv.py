# -*- coding: utf-8 -*-
"""arXiv 开放论文语料（篮球/体育分析）-> processed/arxiv/*.md"""
import sys, time, pathlib, re
import xml.etree.ElementTree as ET
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

NS = {"a": "http://www.w3.org/2005/Atom"}
QUERIES = [
    ("all:basketball", 300),
    ('all:"basketball" AND all:"tactics"', 60),
    ('all:"basketball" AND all:"strategy" AND all:"coaching"', 60),
    ('all:"sports analytics" AND all:"ball"', 60),
]
BASE = "http://export.arxiv.org/api/query"

def fetch(q, n):
    import urllib.parse
    url = f"{BASE}?search_query={urllib.parse.quote(q)}&max_results={n}&sortBy=relevance"
    r = http_get(url, timeout=60)
    if r is None:
        return []
    root = ET.fromstring(r.content)
    out = []
    for e in root.findall("a:entry", NS):
        title = re.sub(r"\s+", " ", e.findtext("a:title", "", NS)).strip()
        summary = re.sub(r"\s+", " ", e.findtext("a:summary", "", NS)).strip()
        eid = e.findtext("a:id", "", NS)
        authors = [a.findtext("a:name", "", NS) for a in e.findall("a:author", NS)]
        pub = (e.findtext("a:published", "", NS) or "")[:10]
        cats = [c.get("term") for c in e.findall("a:category", NS)]
        out.append({"title": title, "summary": summary, "id": eid,
                    "authors": authors, "published": pub, "cats": cats})
    return out

def main():
    seen = set()
    n = 0
    for q, cap in QUERIES:
        log(f"[arxiv] {q}")
        for p in fetch(q, cap):
            aid = p["id"].rsplit("/", 1)[-1]
            if aid in seen or not p["summary"] or len(p["summary"]) < 120:
                continue
            seen.add(aid)
            body = (f"# {p['title']}\n\n- arXiv: {p['id']}\n- 作者: {', '.join(p['authors'][:8])}\n"
                    f"- 发布: {p['published']}\n- 分类: {', '.join(p['cats'])}\n\n"
                    f"## 摘要\n\n{p['summary']}\n")
            save_md("arxiv", f"arxiv_{aid}", {"domain": "A_literature", "source": "arXiv",
                    "url": p["id"], "license": "arXiv (开放获取摘要)", "title": p["title"]}, body)
            n += 1
        time.sleep(3)
    log(f"[DONE] arxiv docs={n}")

if __name__ == "__main__":
    main()
