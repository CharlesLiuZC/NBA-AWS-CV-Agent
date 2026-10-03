# -*- coding: utf-8 -*-
"""爬取 AWS 官方文档（AgentCore / Nova Sonic / Strands）→ knowledge_base/aws_kb/raw/
用法: Python312 fetch_aws_docs.py [--max-per-seed 250]
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "aws_kb" / "raw"

SEEDS = [
    # (空间名, 种子URL, URL前缀限制)
    ("agentcore", "https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/what-is-bedrock-agentcore.html",
     "https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/"),
    ("nova-sonic", "https://docs.aws.amazon.com/nova/latest/userguide/what-is-nova.html",
     "https://docs.aws.amazon.com/nova/latest/userguide/"),
    ("strands", "https://strandsagents.com/docs",
     "https://strandsagents.com/"),
]

UA = "Mozilla/5.0 (X11; Linux x86_64) NBA-AWS-hackathon-kb/1.0 (research; contact via github)"
DELAY = 0.4
PROXY = "http://127.0.0.1:7897"  # 本机 Clash Verge mixed 口；docs.aws.amazon.com 直连会被 TLS 重置

_opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))


class TextExtract(HTMLParser):
    SKIP = {"script", "style", "svg", "noscript", "header", "footer", "nav"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.links, self._skip, self._in_main = [], [], 0, 0

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
        if tag == "main":
            self._in_main += 1
        if tag == "a" and d.get("href"):
            self.links.append(d["href"])

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        if tag == "main" and self._in_main:
            self._in_main -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def fetch(url: str, timeout=25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    for attempt in range(3):
        try:
            with _opener.open(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception:
            if attempt == 2:  # 兜底：curl 走同一代理（urllib 与 Clash 的 CONNECT 偶发不兼容）
                import subprocess
                r = subprocess.run(["curl", "-sS", "-L", "-x", PROXY, "-m", str(timeout),
                                    "-A", UA, url], capture_output=True)
                if r.returncode == 0 and r.stdout:
                    return r.stdout.decode("utf-8", errors="replace")
                raise
            time.sleep(1.0)


def page_text(html: str):
    p = TextExtract()
    p.feed(html)
    text = re.sub(r"[ \t]+", " ", "\n".join(x.strip() for x in p.parts if x.strip()))
    text = re.sub(r"\n{3,}", "\n\n", text)
    title = ""
    m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    return title, text, p.links


def same_site_abs(base: str, href: str, prefix: str):
    u = urljoin(base, href).split("#")[0].split("?")[0]
    if u.startswith(prefix) and u.endswith((".html", "/", "htm")) and u != base:
        return u
    return None


def crawl(seed: str, prefix: str, space: str, max_pages: int):
    seen, queue, saved = set(), [seed], 0
    (OUT / space).mkdir(parents=True, exist_ok=True)
    while queue and saved < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            html = fetch(url)
        except Exception as e:
            print(f"  [skip] {url} {type(e).__name__}")
            continue
        title, text, links = page_text(html)
        if len(text) > 400:
            slug = re.sub(r"[^a-zA-Z0-9]+", "_", urlsplit(url).path)[-90:].strip("_") or "index"
            body = {"url": url, "title": title, "space": space, "text": text}
            (OUT / space / f"{slug}.json").write_text(
                json.dumps(body, ensure_ascii=False), encoding="utf-8")
            saved += 1
            if saved % 25 == 0:
                print(f"  [{space}] {saved} pages")
        time.sleep(DELAY)
        for h in links:
            u = same_site_abs(url, h, prefix)
            if u and u not in seen and len(queue) < max_pages * 3:
                queue.append(u)
    print(f"[{space}] done: {saved} pages ({len(seen)} visited)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-per-seed", type=int, default=250)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    for space, seed, prefix in SEEDS:
        print(f"[{space}] crawling {seed}")
        crawl(seed, prefix, space, args.max_per_seed)
    print("ALL DONE")


if __name__ == "__main__":
    main()
