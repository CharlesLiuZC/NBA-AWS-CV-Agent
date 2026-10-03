from curl_cffi import requests as cr
P = {"http": "http://127.0.0.1:17897", "https": "http://127.0.0.1:17897"}
s = cr.Session(impersonate="chrome", proxies=P)
try:
    r = s.get("https://api.bilibili.com/x/web-interface/view?bvid=BV1EAtZ6eEMJ", timeout=25)
    print("status:", r.status_code, "| head:", r.text[:110].replace("\n", " "))
except Exception as e:
    print("EXC:", repr(e)[:140])
# 对照: 无伪装
try:
    s2 = cr.Session(proxies=P)
    r2 = s2.get("https://api.bilibili.com/x/web-interface/view?bvid=BV1EAtZ6eEMJ", timeout=25)
    print("no-imp status:", r2.status_code, "| head:", r2.text[:110].replace("\n", " "))
except Exception as e:
    print("EXC2:", repr(e)[:140])

import pathlib as pl
cookie = pl.Path("/root/autodl-tmp/nba_dl/bili_cookie.txt").read_text(encoding="utf-8").strip()
s3 = cr.Session(impersonate="chrome", proxies=P)
r3 = s3.get("https://api.bilibili.com/x/web-interface/view?bvid=BV1EAtZ6eEMJ", timeout=25,
            headers={"Cookie": cookie, "Referer": "https://www.bilibili.com/"})
print("with-cookie status:", r3.status_code, "len:", len(r3.content), "| json:", r3.text[:1] in "{[")

try:
    j = r3.json()
    print("json OK, code:", j.get("code"), "| title:", (j.get("data") or {}).get("title", "")[:40])
except Exception as e:
    print("json FAIL:", repr(e)[:120])
    print("first 60 bytes:", r3.content[:60])
