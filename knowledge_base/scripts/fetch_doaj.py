# -*- coding: utf-8 -*-
"""DOAJ 开放期刊文章（篮球相关）-> processed/doaj/*.md"""
import sys, time, pathlib, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_json, save_md

QUERIES = ["basketball", "basketball training", "basketball tactics", "basketball performance"]

def main():
    seen, n = set(), 0
    for q in QUERIES:
        for page in (1, 2, 3):
            url = ("https://doaj.org/api/search/articles/" + urllib.parse.quote(q) +
                   f"?pageSize=100&page={page}")
            data = http_json(url, timeout=40)
            if not data or not data.get("results"):
                break
            for it in data["results"]:
                b = it.get("bibjson", {})
                title = b.get("title", "")
                ab = (b.get("abstract") or "").strip()
                if not title or title in seen or len(ab) < 150:
                    continue
                seen.add(title)
                journal = (b.get("journal") or {}).get("title", "")
                year = b.get("year", "")
                lic = ""
                for l in b.get("license", []):
                    lic = l.get("title", "") or lic
                link = ""
                for l in b.get("link", []):
                    if l.get("type") == "fulltext":
                        link = l.get("url", "")
                body = (f"# {title}\n\n- 期刊: {journal} ({year})\n- 许可: {lic}\n- 全文: {link}\n"
                        f"- DOI: {b.get('id','')}\n\n## 摘要\n\n{ab}\n")
                save_md("doaj", f"doaj_{abs(hash(title))%10**10}",
                        {"domain": "A_literature", "source": "DOAJ", "url": link,
                         "license": lic or "CC (DOAJ)", "title": title}, body)
                n += 1
            time.sleep(1)
        log(f"[doaj] '{q}' total={n}")
    log(f"[DONE] doaj docs={n}")

if __name__ == "__main__":
    main()
