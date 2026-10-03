# -*- coding: utf-8 -*-
"""直播吧 NBA 新闻/报道收割 -> processed/zhibo8/*.md
news.zhibo8.com/nba/ 首页聚合近几日文章; 翻日期归档页扩大覆盖。curl_cffi 伪装。
"""
import sys, re, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md
from curl_cffi import requests as cr

SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "zhibo8_seen.txt"

def get(url):
    for i in range(2):
        try:
            r = cr.get(url, impersonate="chrome", timeout=20)
            if r.status_code == 200:
                return r.text
        except Exception:
            time.sleep(2)
    return None

def extract(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["script", "style"]):
        t.decompose()
    art = (soup.find("div", class_="content") or soup.find("article")
           or soup.find("div", id="cont") or soup.body)
    if not art:
        return ""
    txt = "\n".join(l for l in art.get_text("\n").splitlines() if len(l.strip()) > 10)
    return re.sub(r"\n{3,}", "\n\n", txt)[:12000]

def collect_links():
    urls = set()
    # 首页(近几日) + 按日期回溯
    for page in ["https://news.zhibo8.com/nba/", ]:
        html = get(page)
        if html:
            urls.update("https:" + h for h in re.findall(r'href="(//news\.zhibo8\.com/nba/\d{4}-\d{2}-\d{2}/\w+\.htm)"', html))
    return sorted(urls)

def main():
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    links = [u for u in collect_links() if u not in seen]
    log(f"[zhibo8] links={len(links)} seen={len(seen)}")
    n = 0
    for i, u in enumerate(links):
        seen.add(u)
        html = get(u)
        time.sleep(0.35)
        if not html:
            continue
        title = re.search(r"<title>([^<]+)</title>", html)
        title = title.group(1).strip().replace("_NBA", "").replace("_直播吧", "").strip() if title else u.rsplit("/", 1)[-1]
        body = extract(html)
        if len(body) < 300:
            continue
        save_md("zhibo8", f"z8_{abs(hash(u)) % 10**10}",
                {"domain": "D_news_cn", "source": "直播吧 NBA(中文体育媒体)",
                 "url": u, "license": "内部研究引用", "title": title[:80]}, f"# {title}\n\n{body}")
        n += 1
        if i % 50 == 0:
            SEEN_F.write_text("\n".join(seen), encoding="utf-8")
            log(f"[zhibo8] {i}/{len(links)} saved={n}")
    SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    log(f"[DONE] zhibo8 saved={n}")

if __name__ == "__main__":
    main()
