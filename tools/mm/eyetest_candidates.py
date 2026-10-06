#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T1 候选目验臂: qwen3-vl-plus 对每个候选窗口 4 帧打分(建议性质, 冻结权在人工)"""
import base64, json, os, re, sys, time, urllib.request
env = {}
for ln in open(os.path.expanduser("~/nba-annot/bailian_env.local"), encoding="utf-8"):
    if "=" in ln and not ln.startswith("#"):
        k, v = ln.split("=", 1); env[k.strip()] = v.strip()
key, base = env["BAILIAN_API_KEY"], env["BAILIAN_OPENAI"].rstrip("/")
cands = json.load(open(sys.argv[1], encoding="utf-8"))
FR = os.path.expanduser("~/nba-annot/sample_frames")
out = []
for c in cands:
    t0, t1 = c["window"]
    picks = [t0 + 2, (t0 + t1)//2, t1 - 6, t1 - 1]
    content = [{"type": "text", "text":
        f"评估 NBA 回合候选(帧时刻 {t0}-{t1}s, 持球 {c['holder']}({c['team']}))。四帧按时间序。"
        "判: ①攻防战术清晰度0-10 ②球员号码/球衣可辨度0-10 ③是否含回放横幅/cut/死球(有则降分) ④适不适合作为黄金回合金标段(0-10)。"
        '只输出 JSON: {"t0":%d,"clarity":n,"identity":n,"contamination":"yes|no|partial","suit":n,"reason":"一句"}' % t0}]
    for sec in picks:
        p = os.path.join(FR, f"frame_{sec:06d}.jpg")
        if not os.path.exists(p):
            continue
        with open(p, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
    body = json.dumps({"model": "qwen3-vl-plus", "max_tokens": 400, "temperature": 0.1,
                       "messages": [{"role": "user", "content": content}]}).encode()
    req = urllib.request.Request(base + "/chat/completions", data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    for att in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                txt = json.loads(r.read())["choices"][0]["message"].get("content", "") or ""
            m = re.search(r"\{.*\}", txt, re.S)
            if m:
                d = json.loads(m.group(0)); d["cand"] = c["cand"]; d["t"] = c["t"]
                out.append(d); print(json.dumps(d, ensure_ascii=False), flush=True)
                break
        except Exception as e:
            print(f"cand{c['cand']} att{att+1}: {repr(e)[:60]}", flush=True)
            time.sleep(10)
json.dump(out, open(os.path.expanduser("~/nba-annot/eyetest.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("EYETEST_DONE", len(out), flush=True)
