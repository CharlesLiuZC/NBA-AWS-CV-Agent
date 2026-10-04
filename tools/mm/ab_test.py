#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A/B 测试: 同批 ASR 修复任务 glm-5.3-flash vs glm-5.3 对比(AutoDL 上跑)
产出: /root/autodl-tmp/mm/ab_test_fixasr.json + 终端对比摘要"""
import json
import re
import time
import urllib.request

KEY = re.search(r"ZHIPU_API_KEY=(\S+)", open("/root/.bashrc").read()).group(1)
ANT = "https://open.bigmodel.cn/api/anthropic/v1/messages"
FIX = """你是 NBA 中文解说的转写修复器。修复这一条 ASR 转写(源为 CCTV5 转播,whisper 产出常为繁体且人名音译错误)。
原文: {text}
规则: ①繁体→简体 ②人名/队名纠错 ③不增删语义 ④若无意义幻觉(重复口头禅/无实义),输出 junk=true
只输出 JSON: {{"text": "修复后", "junk": false, "fix_note": "≤15字"}}"""

rows = [json.loads(l) for l in open(
    "/root/autodl-tmp/datasets/pairs/cctv_dal_hou_asr.jsonl", encoding="utf-8")][:30]


def call(model, text):
    body = json.dumps({"model": model, "max_tokens": 4096,
                       "messages": [{"role": "user", "content": FIX.format(text=text)}]}).encode()
    req = urllib.request.Request(ANT, data=body, headers={
        "x-api-key": KEY, "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        blocks = json.loads(r.read()).get("content", [])
    txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
    txt = txt.removeprefix("```json").removesuffix("```").strip()
    return json.loads(txt) if txt else {}


out, timing = {}, {}
for model in ("glm-5.3-flash", "glm-5.3"):
    t0 = time.time()
    out[model] = []
    for r in rows:
        try:
            out[model].append(call(model, r["text"]))
        except Exception as e:
            out[model].append({"error": str(e)[:60]})
    timing[model] = time.time() - t0
    time.sleep(1)

print("=" * 50)
for model, res in out.items():
    junk = sum(1 for x in res if isinstance(x, dict) and x.get("junk"))
    changed = sum(1 for x, r in zip(res, rows)
                  if isinstance(x, dict) and x.get("text") and x["text"] != r["text"])
    err = sum(1 for x in res if not isinstance(x, dict) or "error" in x)
    print(f"{model}: 幻觉检出 {junk}/30 | 字面修复 {changed}/30 | 错误 {err} | 总耗时 {timing[model]:.0f}s")
    for x, r in zip(res, rows):
        if isinstance(x, dict) and x.get("text") and x["text"] != r["text"]:
            print(f"   {r['text'][:14]} → {x['text'][:14]} | {x.get('fix_note','')}")
json.dump({"results": out, "timing": timing},
          open("/root/autodl-tmp/mm/ab_test_fixasr.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("明细 → /root/autodl-tmp/mm/ab_test_fixasr.json")
