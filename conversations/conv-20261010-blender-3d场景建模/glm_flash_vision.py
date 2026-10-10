# -*- coding: utf-8 -*-
"""GLM-5.3-flash 视觉识别助手 — Anthropic 兼容端点 + thinking 块(5.3系必带)
用法: python glm_flash_vision.py <image_path> <prompt>   (prompt 可省略用默认描述)
依赖环境变量 ZHIPU_API_KEY (Git Bash 未继承时自动从 PowerShell 用户级读取, 不回显)"""
import base64, json, os, sys, time, urllib.request

ENDPOINT = "https://open.bigmodel.cn/api/anthropic/v1/messages"
MODEL = "glm-5.3-flash"

def get_key():
    key = os.environ.get("ZHIPU_API_KEY", "")
    if key:
        return key
    # Git Bash 未继承 → PowerShell 用户级注入
    import subprocess
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Environment]::GetEnvironmentVariable('ZHIPU_API_KEY','User')"],
            capture_output=True, text=True, timeout=15)
        return out.stdout.strip()
    except Exception:
        return ""

def ask(image_path, prompt, retries=4):
    key = get_key()
    if not key:
        return "ERROR: ZHIPU_API_KEY unavailable"
    mime = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    body = {
        "model": MODEL,
        "max_tokens": 4096,
        "thinking": {"type": "enabled"},
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}},
                {"type": "text", "text": prompt},
            ],
        }],
    }
    for attempt in range(retries):
        req = urllib.request.Request(
            ENDPOINT,
            data=json.dumps(body).encode(),
            headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode())
            texts = [b.get("text", "") for b in data.get("content", [])
                     if b.get("type") == "text"]
            return "\n".join(t for t in texts if t)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                time.sleep(3 * (attempt + 1)); continue
            return f"HTTP {e.code}: {e.read().decode()[:300]}"
        except Exception as e:
            if attempt < retries - 1:
                time.sleep(2); continue
            return f"ERROR: {e}"
    return "ERROR: retries exhausted"

if __name__ == "__main__":
    img = sys.argv[1]
    p = sys.argv[2] if len(sys.argv) > 2 else "详细描述这张图的内容。"
    print(ask(img, p))
