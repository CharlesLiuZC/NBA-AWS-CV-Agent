# -*- coding: utf-8 -*-
"""精确复现 frame_003221 counterfactual_pro 调用, dump 完整原始响应诊断 500/空text。"""
import sys, json, base64, pathlib, time
SKILL = pathlib.Path(r"D:\Desktop\NBA AWS\skills\pro-annotate\scripts")
sys.path.insert(0, str(SKILL))
sys.path.insert(0, r"D:\Desktop\NBA AWS\skills\glm-kb-annotate\scripts")
import glm_client
from glm_client import _key, _post, API_ANTH
from pro_run import JOBS
from pro_common import player_lookup

img = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_0201_frames\frame_003221.jpg")
cfg = JOBS["counterfactual_pro"]
prompt = cfg["prompt"] + "\n" + player_lookup()
b64 = base64.b64encode(img.read_bytes()).decode()
content = [
    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
    {"type": "text", "text": prompt},
]
key = _key()

for att in range(3):
    body = {"model": "glm-5.3-flash", "max_tokens": 2600, "temperature": 0.1,
            "messages": [{"role": "user", "content": content}], "system": cfg["system"]}
    try:
        d = _post(API_ANTH, body, {"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "Content-Type": "application/json"}, timeout=180)
        types = [(b.get("type"), len(b.get("text", "") or ""), b.get("thinking", "")[:0]) for b in d.get("content", [])]
        print(f"att{att}: stop={d.get('stop_reason')} usage={d.get('usage', {}).get('output_tokens')} blocks={types}")
        for b in d.get("content", []):
            t = b.get("text", "")
            if t:
                print(f"  text head: {t[:150]!r}")
        break
    except Exception as e:
        print(f"att{att}: EXC {repr(e)[:150]}")
        time.sleep(10)
