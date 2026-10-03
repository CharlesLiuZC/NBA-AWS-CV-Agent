# -*- coding: utf-8 -*-
"""cn.bing 搜索 -> 中文技战术长文 -> processed/bing_tactics/*.md (国内直连, 白名单域名)"""
import sys, time, pathlib, random
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log, save_md
from urllib.parse import unquote
from curl_cffi import requests as cr

QUERIES = ["site:bbs.hupu.com NBA 战术 分析", "site:bbs.hupu.com 进攻 体系 深度",
           "site:bbs.hupu.com 防守 策略 复盘", "site:bbs.hupu.com 教练 战术 布置",
           "NBA 挡拆 战术 讲解 site:bbs.hupu.com", "NBA 战术板 分析 site:bbs.hupu.com",
           "篮球 空间 原理 分析", "NBA 时代 战术 演变 小球"]
ALLOW = ("bbs.hupu.com", "nba.hupu.com", "m.hupu.com", "www.hupu.com", "zhuanlan.zhihu.com", "www.zhihu.com",
         "www.sohu.com", "www.163.com", "sports.163.com", "sports.sina.com.cn", "baijiahao.baidu.com",
         "www.dongqiudi.com", "www.zhibo8.cc", "news.zhibo8.cc", "sports.qq.com", "new.qq.com",
         "china.nba.cn", "www.nba.com", "sports.cctv.com", "www.thepaper.cn", "www.360doc.com",
         "www.jianshu.com", "www.sohu.com")
SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "bing_seen.txt"

def get(url):
    for i in range(2):
        try:
            r = cr.get(url, impersonate="chrome", timeout=25)
            if r.status_code == 200:
                return r.text
        except Exception:
            time.sleep(2)
    return None

def bing_links(query, n=20):
    html = get(f"https://cn.bing.com/search?q={query}&count={n}&setlang=zh-hans")
    if not html:
        return []
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    out = []
    for h in soup.select("li.b_algo h2 a[href]"):
        href = h.get("href", "")
        if href.startswith("http") and "bing.com" not in href and "microsoft" not in href:
            out.append((href, h.get_text(strip=True)))
    return out

def extract(url):
    html = get(url)
    if not html:
        return ""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    art = (soup.find("article") or soup.find("div", id="artibody")
           or soup.find("div", class_="article") or soup.find("div", class_="quote-content")
           or soup.find("main") or soup.body)
    if not art:
        return ""
    txt = art.get_text("\n")
    txt = "\n".join(l for l in txt.splitlines() if len(l.strip()) > 12)
    import re
    return re.sub(r"\n{3,}", "\n\n", txt)[:14000]

def main():
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    n = len(seen)
    for q in QUERIES:
        links = bing_links(q)
        log(f"[bing] '{q[:20]}' -> {len(links)} links")
        for href, title in links:
            dom = href.split("/")[2] if "/" in href[8:] else ""
            if dom not in ALLOW or href in seen:
                continue
            seen.add(href)
            body = extract(href)
            time.sleep(random.uniform(0.8, 1.6))
            if len(body) < 500:
                continue
            save_md("bing_tactics", f"bing_{abs(hash(href)) % 10**10}",
                    {"domain": "A_tactics_cn", "source": f"cn.bing 检索({dom})",
                     "url": href, "license": "内部研究引用", "title": title[:80]}, f"# {title}\n\n{body}")
            n += 1
            if n % 10 == 0:
                SEEN_F.write_text("\n".join(seen), encoding="utf-8")
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    log(f"[DONE] bing_tactics total={n}")

if __name__ == "__main__":
    main()
