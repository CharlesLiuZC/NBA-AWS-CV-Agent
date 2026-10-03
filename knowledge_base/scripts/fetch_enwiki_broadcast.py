# -*- coding: utf-8 -*-
"""enwiki 转播/解说员专项词条 -> processed/enwiki_broadcast/*.md"""
import sys, urllib.parse, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import http_get, save_md, log

API = "https://en.wikipedia.org/w/api.php"
UA = {"Api-User-Agent": "NBA-KB-research/0.1"}
TITLES = [
    "NBA on ESPN", "NBA on ABC", "NBA on TNT", "NBA on TBS", "NBA League Pass",
    "List of NBA on ESPN commentators", "List of NBA on TNT commentators",
    "List of current NBA on television broadcasters",
    "List of NBA Finals broadcasters", "List of NBA playoff broadcasters",
    "Mike Breen", "Kevin Harlan", "Marv Albert", "Hubie Brown", "Jeff Van Gundy",
    "Mark Jackson (basketball)", "Ian Eagle", "Ahmad Rashad", "Kevin Frazier",
    "Play-by-play", "Color commentator", "Sports commentator",
    "Al McCoy", "Mike Gorman", "Tommy Heinsohn", "Mike Breen (disambiguation)",
    "NBA Countdown", "Inside the NBA", "ESPN National Basketball Association broadcasts",
]

def main():
    n = 0
    for t in TITLES:
        p = {"action": "query", "titles": t, "prop": "extracts", "explaintext": 1, "redirects": 1,
             "format": "json", "formatversion": 2}
        r = http_get(API + "?" + urllib.parse.urlencode(p), timeout=25, headers=UA)
        time.sleep(0.3)
        if r is None:
            log(f"[fail] {t}")
            continue
        try:
            d = r.json()
        except Exception:
            continue
        pages = (d.get("query") or {}).get("pages") or []
        if not pages:
            continue
        pg = pages[0]
        title, text = pg.get("title"), pg.get("extract") or ""
        if not text or len(text) < 400:
            log(f"[thin] {title} {len(text)}")
            continue
        url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
        save_md("enwiki_broadcast", title,
                {"domain": "D_commentary_en", "source": "English Wikipedia (转播/解说员专项)",
                 "url": url, "license": "CC BY-SA 4.0", "title": title}, text)
        n += 1
    log(f"[DONE] enwiki_broadcast saved={n}")

if __name__ == "__main__":
    main()
