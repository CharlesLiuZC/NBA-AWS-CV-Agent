# -*- coding: utf-8 -*-
"""虎扑 NBA 社区战术讨论帖 -> processed/hupu_tactics/*.md (curl_cffi 伪装, 标题关键词过滤)"""
import sys, re, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md
from curl_cffi import requests as cr

KW = re.compile(r"战术|进攻|防守|体系|打法|挡拆|联防|换防|分析|教练|布置|空间|小球|阵容|复盘|深度")
SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "hupu_seen.txt"

def get(url):
    for i in range(2):
        try:
            r = cr.get(url, impersonate="chrome", timeout=25)
            if r.status_code == 200:
                return r.text
        except Exception:
            time.sleep(2)
    return None

def extract_post(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    title = soup.find("h1")
    title = title.get_text(strip=True) if title else ""
    floors = soup.select(".quote-content") or soup.select("[class*=post-content]") or soup.select("[class*=content]")
    parts = [f.get_text("\n", strip=True) for f in floors[:40]]
    if not parts:
        return title, ""
    return title, "\n\n".join(parts)[:15000]

def main():
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    n = len(seen)
    for page in range(1, 13):
        u = f"https://bbs.hupu.com/nba-p{page}" if page > 1 else "https://bbs.hupu.com/nba"
        html = get(u)
        if not html:
            continue
        posts = re.findall(r'href="(/[\w\-]+\.html)"', html)
        posts = [p for p in dict.fromkeys(posts) if re.match(r"^/\d{6,}", p)]
        log(f"[hupu] page{page}: {len(posts)} posts")
        for p in posts:
            if p in seen:
                continue
            seen.add(p)
            full = "https://bbs.hupu.com" + p
            html = get(full)
            time.sleep(0.6)
            if not html:
                continue
            title, body = extract_post(html)
            if len(body) < 400 or not KW.search(title + body[:500]):
                continue
            save_md("hupu_tactics", f"hupu_{p.strip('/').split('.')[0]}",
                    {"domain": "D_tactics_cn", "source": "虎扑步行街(社区讨论)",
                     "url": full, "license": "内部研究引用", "title": title[:80]}, f"# {title}\n\n{body}")
            n += 1
            if n % 20 == 0:
                SEEN_F.write_text("\n".join(seen), encoding="utf-8")
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    log(f"[DONE] hupu_tactics total={n}")

if __name__ == "__main__":
    main()
