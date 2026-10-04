#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Coding Plan 并发上限探测: 在既有负载(链占4路)之上测额外可用并发
方法: 阶梯级别 barrier 同步爆发, 30s 级间冷却; 429>30% 即认为击穿上限, 回退一级确认
产出: /root/autodl-tmp/mm/probe_conc.json + 终端摘要
"""
import json
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

KEY = re.search(r"ZHIPU_API_KEY=(\S+)", open("/root/.bashrc").read()).group(1)
ANT = "https://open.bigmodel.cn/api/anthropic/v1/messages"
LEVELS = [2, 4, 6, 8, 10, 14, 18, 24]
CHAIN_BASE = 0  # 干净测量: 链已暂停


def one(i, barrier, results):
    barrier.wait()
    t0 = time.time()
    body = json.dumps({"model": "glm-5.3-flash", "max_tokens": 512,
                       "messages": [{"role": "user", "content": f"只回复两个字:收到{i}"}]}).encode()
    req = urllib.request.Request(ANT, data=body, headers={
        "x-api-key": KEY, "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read())
        ok = any(b.get("type") == "text" for b in d.get("content", []))
        results.append({"code": 200 if ok else 204, "lat": time.time() - t0, "retry_after": None})
    except urllib.error.HTTPError as e:
        ra = e.headers.get("retry-after") if e.headers else None
        results.append({"code": e.code, "lat": time.time() - t0, "retry_after": ra})
    except Exception as e:
        results.append({"code": f"ERR:{str(e)[:30]}", "lat": time.time() - t0, "retry_after": None})


summary = []
ceiling_extra = None
for lv in LEVELS:
    barrier, results = threading.Barrier(lv), []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=lv) as ex:
        for i in range(lv):
            ex.submit(one, i, barrier, results)
        # submit 后等全部完成
        while len(results) < lv:
            time.sleep(0.5)
    dur = time.time() - t0
    n429 = sum(1 for r in results if r["code"] == 429)
    ok = sum(1 for r in results if r["code"] == 200)
    lats = sorted(r["lat"] for r in results if r["code"] == 200)
    lat_p50 = lats[len(lats) // 2] if lats else -1
    row = {"level": lv, "total": lv + CHAIN_BASE, "ok": ok, "http429": n429,
           "other": lv - ok - n429, "dur_s": round(dur, 1), "lat_p50": round(lat_p50, 1),
           "retry_after": next((r["retry_after"] for r in results if r["retry_after"]), None)}
    summary.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
    json.dump(summary, open("/root/autodl-tmp/mm/probe_conc.json", "w"), ensure_ascii=False, indent=1)
    if n429 > lv * 0.3:
        ceiling_extra = lv
        prev = LEVELS[LEVELS.index(lv) - 1] if LEVELS.index(lv) > 0 else 0
        print(f"击穿: {lv}路并发出现 {n429}/{lv} 个429 → 上限在 {prev}~{lv} 路", flush=True)
        break
    time.sleep(30)  # 级间冷却, 避免 RPM 混淆

if ceiling_extra is None:
    print(f"全部级别通过, 并发上限 ≥{LEVELS[-1]} 路", flush=True)
else:
    prev = LEVELS[LEVELS.index(ceiling_extra) - 1] if LEVELS.index(ceiling_extra) > 0 else 0
    print(f"结论: Coding Plan 并发上限 ≈ {prev}~{ceiling_extra} 路", flush=True)
