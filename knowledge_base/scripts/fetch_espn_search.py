# -*- coding: utf-8 -*-
"""ESPN 站内搜索 API 挖 NBA 技战术分析文章 -> processed/espn_tactics/*.md (直连可达, 无需代理)"""
import sys, time, re, urllib.parse, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

QUERIES = ["Houston Rockets analysis", "Dallas Mavericks analysis",
           "Houston Rockets season preview", "Dallas Mavericks season preview",
           "Houston Rockets defense", "Mavericks Cooper Flagg",
           "Alperen Sengun Rockets", "Kevin Durant Rockets",
           "Amen Thompson Rockets", "Kyrie Irving Mavericks",
           "Ime Udoka Rockets coach", "Jason Kidd Mavericks coach",
           "Rockets Mavericks rivalry", "NBA pick and roll coverage",
           "NBA switching defense"]

def clean(t):
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "", t or "")).strip()

def main():
    seen_f = pathlib.Path(__file__).parent.parent / "logs" / "espn_tactics_seen.txt"
    seen = set(seen_f.read_text(encoding="utf-8").split()) if seen_f.exists() else set()
    n = len(seen)
    for q in QUERIES:
        u = ("https://site.web.api.espn.com/apis/search/v2?query=" + urllib.parse.quote(q) +
             f"&limit=30")
        r = http_get(u, timeout=30)
        results = (r.json() if r else {}).get("results") or []
        arts = []
        for rt in results:
            if rt.get("type") == "article":
                arts.extend(rt.get("contents") or [])
        got = 0
        for a in arts:
            link = (a.get("link") or {}).get("web", "")
            if not link or "/nba/" not in link or link in seen:
                continue
            body = ""
            try:
                from curl_cffi import requests as cr
                hr = cr.get(link, impersonate="chrome", timeout=25)  # espn 文章页有 202 反爬, 需浏览器指纹
                if hr.status_code == 200:
                    from bs4 import BeautifulSoup
                    soup = BeautifulSoup(hr.text, "lxml")
                    art = soup.find("article") or soup.find("div", class_="article-body") or soup.body
                    if art:
                        body = clean(art.get_text("\n"))[:14000]
            except Exception:
                pass
            title = a.get("displayName", "")
            desc = a.get("description", "")
            text = f"# {title}\n\n{desc}\n\n{body}".strip()
            if len(text) < 400:
                continue  # 正文没抓到: 不烧链接, 下轮重试
            seen.add(link)
            save_md("espn_tactics", f"espntac_{a.get('id')}",
                    {"domain": "A_tactics", "source": "ESPN 站内搜索(技战术分析)",
                     "url": link, "license": "内部研究引用", "title": title}, text)
            got += 1
            n += 1
            time.sleep(0.5)
        seen_f.write_text("\n".join(seen), encoding="utf-8")
        log(f"[espn_tactics] '{q}' +{got} total={n}")
    log(f"[DONE] espn_tactics total={n}")

if __name__ == "__main__":
    main()
