# -*- coding: utf-8 -*-
"""求闻百科(qiuwenbaike.cn, zh wiki CC BY-SA 镜像, 国内可达)类目批量抓取 -> processed/qiuwen/*.md
扩充域B/C/D: NBA球员/教练/球队/战术/解说员条目。
"""
import sys, time, urllib.parse, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

API = "https://www.qiuwenbaike.cn/w/api.php"
UA_HDR = {"Api-User-Agent": "NBA-KB-research/0.1 (hackathon)"}
CATEGORIES = ["Category:NBA球员", "Category:NBA主教练", "Category:NBA球队", "Category:篮球战术",
              "Category:篮球位置", "Category:篮球术语", "Category:篮球教练", "Category:体育主播",
              "Category:篮球运动员", "Category:NBA", "Category:篮球"]
CAP_PER_CAT = 130

def api(params, retries=3):
    params.update({"format": "json", "formatversion": 2})
    url = API + "?" + urllib.parse.urlencode(params)
    for i in range(retries):
        r = http_get(url, timeout=25, retries=1, headers=UA_HDR)
        if r is not None:
            try:
                return r.json()
            except Exception:
                pass
        time.sleep(1.5 * (i + 1))
    return None

def cat_size(title):
    d = api({"action": "query", "titles": title, "prop": "categoryinfo"})
    pages = ((d or {}).get("query", {}).get("pages") or [{}])[0]
    return ((pages.get("categoryinfo") or {}).get("pages")) or 0

def members(title, cap):
    got, cont = [], {}
    while len(got) < cap:
        p = {"action": "query", "list": "categorymembers", "cmtitle": title,
             "cmtype": "page", "cmlimit": 50}
        p.update(cont)
        d = api(p)
        for m in ((d or {}).get("query", {}).get("members") or []):
            got.append(m["title"])
        cont = ((d or {}).get("continue") or {})
        if not cont:
            break
        time.sleep(0.3)
    return got[:cap]

def fetch_extract(title):
    d = api({"action": "query", "titles": title, "prop": "extracts", "explaintext": 1,
             "redirects": 1})
    pages = (d or {}).get("query", {}).get("pages") or []
    if not pages:
        return None
    p = pages[0]
    return p.get("title"), (p.get("extract") or "")

def main():
    seen = set()
    n = 0
    for cat in CATEGORIES:
        sz = cat_size(cat)
        if not sz:
            log(f"[skip] {cat} (empty)")
            continue
        cap = min(CAP_PER_CAT, sz)
        log(f"[cat] {cat} size={sz} cap={cap}")
        for t in members(cat, cap):
            if t in seen:
                continue
            r = fetch_extract(t)
            time.sleep(0.35)
            if not r:
                continue
            title, text = r
            if not text or len(text) < 300:
                continue
            seen.add(t)
            url = "https://www.qiuwenbaike.cn/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
            save_md("qiuwen", title,
                    {"domain": "wiki_zh_qiuwen", "source": "求闻百科(CC BY-SA 4.0, zh wiki 派生)",
                     "url": url, "license": "CC BY-SA 4.0", "title": title}, text)
            n += 1
    log(f"[DONE] qiuwen docs={n}")

if __name__ == "__main__":
    main()
