# -*- coding: utf-8 -*-
"""OpenAlex 学术语料（篮球战术/分析,OA 优先）-> processed/openalex/*.md"""
import sys, time, pathlib, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_json, save_md

QUERIES = ["basketball tactics", "basketball strategy", "basketball coaching",
           "basketball analytics", "basketball performance analysis",
           "basketball defense", "basketball offense", "basketball game intelligence"]
CAP_PER_Q = 150

def abstract_from_inv(inv):
    if not inv:
        return ""
    pos = {}
    for w, idxs in inv.items():
        for i in idxs:
            pos[i] = w
    return " ".join(pos[i] for i in sorted(pos))

def main():
    seen, n = set(), 0
    for q in QUERIES:
        cursor = "*"
        got = 0
        while cursor and got < CAP_PER_Q:
            url = ("https://api.openalex.org/works?search=" + urllib.parse.quote(q) +
                   f"&per-page=100&cursor={cursor}&mailto=kb-research@example.com")
            data = http_json(url, timeout=40)
            if not data or "results" not in data:
                break
            for w in data["results"]:
                wid = w.get("id", "")
                if wid in seen:
                    continue
                ab = abstract_from_inv(w.get("abstract_inverted_index"))
                if len(ab) < 150:
                    continue
                seen.add(wid)
                title = w.get("title") or wid
                oa = (w.get("open_access") or {}).get("oa_url") or (w.get("primary_location") or {}).get("landing_page_url") or wid
                src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name", "")
                year = w.get("publication_year", "")
                body = (f"# {title}\n\n- OpenAlex: {wid}\n- 年份: {year}\n- 期刊: {src}\n"
                        f"- 链接: {oa}\n- 是否OA: {(w.get('open_access') or {}).get('is_oa')}\n\n"
                        f"## 摘要\n\n{ab}\n")
                save_md("openalex", f"oa_{abs(hash(wid))%10**10}",
                        {"domain": "A_literature", "source": "OpenAlex", "url": oa,
                         "license": "开放获取(见链接)", "title": title}, body)
                n += 1
                got += 1
                if got >= CAP_PER_Q:
                    break
            cursor = data.get("meta", {}).get("next_cursor")
            time.sleep(0.4)
        log(f"[openalex] '{q}' total={n}")
    log(f"[DONE] openalex docs={n}")

if __name__ == "__main__":
    main()
