# -*- coding: utf-8 -*-
"""ESPN NBA 新闻战报 -> processed/espn_news/*.md; 新浪 NBA 中文战报 -> processed/sina_news/*.md"""
import sys, time, re, pathlib, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, http_get, save_md

def clean(t):
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"<[^>]+>", "", t or "")).strip()

def espn_news(cap=60):
    r = http_get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/news?limit=50", timeout=30)
    arts = (r.json() if r else {}).get("articles") or []
    n = 0
    for a in arts[:cap]:
        headline = a.get("headline", "")
        desc = a.get("description", "")
        story = a.get("links", {}).get("web", {}).get("href", "")
        body_txt = ""
        if story:
            hr = http_get(story, timeout=30, retries=1)
            if hr is not None:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(hr.text, "lxml")
                art = soup.find("article") or soup.find("div", class_="article-body") or soup.body
                if art:
                    body_txt = clean(art.get_text("\n"))[:12000]
        text = f"# {headline}\n\n{desc}\n\n{body_txt}".strip()
        if len(text) < 300:
            continue
        save_md("espn_news", f"espnnews_{a.get('id')}",
                {"domain": "D_commentary", "source": "ESPN NBA News",
                 "url": story, "license": "数据事实(内部研究用)", "title": headline}, text)
        n += 1
        time.sleep(0.5)
    log(f"[DONE] espn_news={n}")

def sina_news(pages=50, cap=2000):
    n0 = 0
    import pathlib
    seen_f = pathlib.Path(__file__).parent.parent / "logs" / "sina_seen.txt"
    seen = set(seen_f.read_text(encoding="utf-8").split()) if seen_f.exists() else set()
    n = len(seen)
    for pg in range(1, pages + 1):
        u = f"https://feed.mix.sina.com.cn/api/roll/get?pageid=155&lid=1686&num=50&page={pg}"
        r = http_get(u, timeout=30)
        items = ((r.json() if r else {}).get("result") or {}).get("data") or []
        if not items:
            break
        for it in items:
            title = it.get("title", "")
            url = it.get("url", "")
            if not title or not url or url in seen or n >= cap:
                continue
            seen.add(url)
            hr = http_get(url, timeout=30, retries=1)
            body_txt = ""
            if hr is not None:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(hr.text, "lxml")
                art = soup.find("div", id="artibody") or soup.find("div", class_="article") or soup.find("article")
                if art:
                    body_txt = clean(art.get_text("\n"))[:10000]
            intro = it.get("intro", "")
            text = f"# {title}\n\n{intro}\n\n{body_txt}".strip()
            if len(text) < 300:
                continue
            save_md("sina_news", f"sina_{abs(hash(url)) % 10**10}",
                    {"domain": "D_commentary", "source": "新浪体育 NBA(roll API)",
                     "url": url, "license": "内部研究引用", "title": title}, text)
            n += 1
            if n % 50 == 0:
                seen_f.write_text("\n".join(seen), encoding="utf-8")
            time.sleep(0.4)
        log(f"[sina] page{pg} total={n}")
    seen_f.write_text("\n".join(seen), encoding="utf-8")
    log(f"[DONE] sina_news total={n} new={n - n0}")

if __name__ == "__main__":
    import sys as _s
    if "--sina" in _s.argv:
        sina_news()
    else:
        espn_news()
        sina_news(pages=5, cap=200)
