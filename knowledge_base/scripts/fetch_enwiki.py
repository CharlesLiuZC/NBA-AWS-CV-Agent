# -*- coding: utf-8 -*-
"""英文维基百科篮球语料 (en.wikipedia API, Clash 打通后可用) -> processed/enwiki/*.md
类目: strategy/terminology/positions/coaches/teams + 关键词条; CC BY-SA 4.0。
"""
import sys, time, urllib.parse, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

API = "https://en.wikipedia.org/w/api.php"
UA = {"Api-User-Agent": "NBA-KB-research/0.1 (hackathon; contact: local)"}
CATEGORIES = ["Category:Basketball strategy", "Category:Basketball terminology",
              "Category:Basketball positions", "Category:NBA coaches",
              "Category:Basketball in the United States", "Category:Basketball plays"]
CAP_PER_CAT = 80

def api(params, retries=3):
    p = {**params, "format": "json", "formatversion": 2}
    url = API + "?" + urllib.parse.urlencode(p)
    for i in range(retries):
        r = http_get(url, timeout=25, retries=1, headers=UA)
        if r is not None:
            try:
                return r.json()
            except Exception:
                pass
        time.sleep(1.5 * (i + 1))
    return None

def members(cat, cap):
    got, cont = [], {}
    while len(got) < cap:
        p = {"action": "query", "list": "categorymembers", "cmtitle": cat,
             "cmtype": "page", "cmlimit": 50}
        p.update(cont)
        d = api(p)
        if not d:
            break
        got += [m["title"] for m in (d.get("query", {}).get("categorymembers") or [])]
        cont = d.get("continue") or {}
        if not cont:
            break
        time.sleep(0.2)
    return got[:cap]

def extract(title):
    d = api({"action": "query", "titles": title, "prop": "extracts", "explaintext": 1, "redirects": 1})
    pages = (d or {}).get("query", {}).get("pages") or []
    if not pages:
        return None
    p = pages[0]
    return p.get("title"), (p.get("extract") or "")

def main():
    seen = set()
    n = 0
    for cat in CATEGORIES:
        ms = members(cat, CAP_PER_CAT)
        log(f"[cat] {cat}: {len(ms)}")
        for t in ms:
            if t in seen:
                continue
            r = extract(t)
            time.sleep(0.3)
            if not r:
                continue
            title, text = r
            if not text or len(text) < 400:
                continue
            seen.add(t)
            url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
            save_md("enwiki", title,
                    {"domain": "A_tactics_en", "source": "English Wikipedia (en.wikipedia.org)",
                     "url": url, "license": "CC BY-SA 4.0", "title": title}, text)
            n += 1
    log(f"[DONE] enwiki docs={n}")

if __name__ == "__main__":
    main()
