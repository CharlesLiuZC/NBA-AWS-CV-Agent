# -*- coding: utf-8 -*-
"""活体探测: glm-5.3-flash 视觉调用原始响应 dump, 诊断 Q4 空 text 问题。"""
import sys, json, base64, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "skills" / "glm-kb-annotate" / "scripts"))
import glm_client

img = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_0201_frames\frame_004271.jpg")
key = glm_client._key()

content = [
    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                 "data": base64.b64encode(img.read_bytes()).decode()}},
    {"type": "text", "text": "用一句话说明这张篮球画面里发生了什么,并输出JSON:{\"desc\":\"...\"}"},
]

for mt in (2048, 8192):
    body = {"model": "glm-5.3-flash", "max_tokens": mt, "temperature": 0.2,
            "messages": [{"role": "user", "content": content}]}
    d = glm_client._post(glm_client.API_ANTH, body,
                         {"x-api-key": key, "anthropic-version": "2023-06-01",
                          "Content-Type": "application/json"}, timeout=180)
    print(f"=== max_tokens={mt} ===")
    print(json.dumps({k: v for k, v in d.items() if k != "content"}, ensure_ascii=False))
    for b in d.get("content", []):
        t = b.get("text", "")
        print(f"  block type={b.get('type')} len={len(t)} head={t[:120]!r}")
    # 也试带 thinking 显式开关
    if mt == 2048:
        body2 = dict(body)
        body2["thinking"] = {"type": "disabled"}
        try:
            d2 = glm_client._post(glm_client.API_ANTH, body2,
                                  {"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "Content-Type": "application/json"}, timeout=180)
            print("=== thinking disabled ===")
            for b in d2.get("content", []):
                t = b.get("text", "")
                print(f"  block type={b.get('type')} len={len(t)} head={t[:120]!r}")
        except Exception as e:
            print(f"  thinking disabled error: {repr(e)[:200]}")
