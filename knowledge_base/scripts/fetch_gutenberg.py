# -*- coding: utf-8 -*-
"""Gutenberg 公有领域篮球古书 -> processed/gutenberg/*.md"""
import sys, time, pathlib, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

KNOWN_IDS = ["19015", "37912", "40721", "40908", "4945"]

def search_ids(query):
    url = f"https://www.gutenberg.org/ebooks/search/?query={query.replace(' ', '+')}"
    r = http_get(url, timeout=30)
    if r is None:
        return []
    return sorted(set(re.findall(r"/ebooks/(\d+)", r.text)))

def fetch_book(eid):
    for tpl in (f"https://www.gutenberg.org/cache/epub/{eid}/pg{eid}.txt",
                f"https://www.gutenberg.org/files/{eid}/{eid}-0.txt"):
        r = http_get(tpl, timeout=60)
        if r is not None and len(r.content) > 5000:
            return r.content.decode("utf-8", errors="replace"), tpl
    return None, None

def main():
    ids = list(dict.fromkeys(KNOWN_IDS + search_ids("basketball") + search_ids("basket ball")))
    n = 0
    for eid in ids:
        text, src = fetch_book(eid)
        if not text:
            continue
        low = text.lower()
        if "basket" not in low:
            continue
        m = re.search(r"Title: (.+)", text)
        a = re.search(r"Author: (.+)", text)
        d = re.search(r"Release Date: ([^,\n]+)", text)
        title = (m.group(1).strip() if m else f"gutenberg_{eid}")
        author = (a.group(1).strip() if a else "unknown")
        rel = (d.group(1).strip() if d else "")
        body = (f"# {title}\n\n- 作者: {author}\n- Gutenberg#: {eid}\n- 发行: {rel}\n"
                f"- 许可: Project Gutenberg 公有领域\n- 来源: {src}\n\n"
                f"---\n\n{text[:600_000]}\n")
        save_md("gutenberg", f"gutenberg_{eid}",
                {"domain": "A_literature", "source": "Project Gutenberg",
                 "url": f"https://www.gutenberg.org/ebooks/{eid}",
                 "license": "Public domain", "title": f"{title} ({author})"}, body)
        n += 1
        time.sleep(1)
    log(f"[DONE] gutenberg docs={n}")

if __name__ == "__main__":
    main()
