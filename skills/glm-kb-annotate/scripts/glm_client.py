# -*- coding: utf-8 -*-
"""GLM 双通道客户端(文本+视觉), 供标注 jobs 复用。
glm-5.3* → Coding Plan Anthropic 兼容端点(套餐额度, thinking 块);
其余 → v4 按量端点。视觉: Anthropic image block(base64)。
来源: .env 的 ZHIPU_API_KEY。429/超时自动退避。
"""
import sys, json, time, base64, pathlib, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parents[3] / "knowledge_base"
API_V4 = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
API_ANTH = "https://open.bigmodel.cn/api/anthropic/v1/messages"

def _key():
    env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if "=" in l)
    return env["ZHIPU_API_KEY"].strip()

def _post(url, body, headers, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    for att in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                wait = 20 + att * 25
                print(f"  [backoff {e.code}] {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise
        except Exception as e:
            wait = 5 + att * 10
            print(f"  [retry] {repr(e)[:60]} {wait}s", flush=True)
            time.sleep(wait)
    raise RuntimeError("glm post failed after retries")

def chat(model, prompt, image_path=None, temperature=0.2, max_tokens=2048, system=None):
    """文本或视觉调用。glm-5.3* 走 Anthropic 端点。返回文本。"""
    key = _key()
    if model.startswith("glm-5.3"):
        content = [{"type": "text", "text": prompt}]
        if image_path:
            b64 = base64.b64encode(pathlib.Path(image_path).read_bytes()).decode()
            media = "image/jpeg" if str(image_path).lower().endswith((".jpg", ".jpeg")) else "image/png"
            content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}})
        body = {"model": model, "max_tokens": max_tokens, "temperature": temperature,
                "messages": [{"role": "user", "content": content}]}
        if system:
            body["system"] = system
        d = _post(API_ANTH, body, {"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "Content-Type": "application/json"}, timeout=180)
        blocks = d.get("content") or []
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
    content = [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64.b64encode(pathlib.Path(image_path).read_bytes()).decode()}"}}
               ] if image_path else []
    msgs = ([{"role": "system", "content": system}] if system else []) + \
           [{"role": "user", "content": (content + [{"type": "text", "text": prompt}]) if image_path else prompt}]
    body = {"model": model, "messages": msgs, "temperature": temperature, "max_tokens": max_tokens,
            "thinking": {"type": "disabled"}}
    d = _post(API_V4, body, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, timeout=180)
    return d["choices"][0]["message"]["content"]

def extract_json(text):
    """从模型输出提取 JSON(容错 ```json 围栏/前后噪声)。"""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None

import re  # noqa: E402
