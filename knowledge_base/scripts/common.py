# -*- coding: utf-8 -*-
"""共享工具：路径、HTTP(重试+限速)、文件保存。"""
import json, os, re, sys, time, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "raw"
PROC = ROOT / "processed"
LOGS = ROOT / "logs"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 KBResearch/0.1")

def log(*a):
    print(*a, flush=True)

def load_env():
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip()
    return env

def http_get(url, timeout=30, retries=3, backoff=2.0, headers=None):
    """带重试的 GET，返回 response 对象（未抛异常）。"""
    import requests
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, timeout=timeout, headers=h)
            if r.status_code == 200:
                return r
            last = f"status {r.status_code}"
        except Exception as e:
            last = repr(e)
        time.sleep(backoff * (i + 1))
    log(f"[http_get FAIL] {url} -> {last}")
    return None

def http_json(url, **kw):
    r = http_get(url, **kw)
    if r is None:
        return None
    try:
        return r.json()
    except Exception as e:
        log(f"[json FAIL] {url}: {e}")
        return None

def sanitize(name, cap=80):
    name = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", name).strip(" ._")
    return (name[:cap] or "untitled")

def save_md(subdir, name, meta, text):
    """写 markdown：YAML 头 + 正文，文件名自动去重。"""
    d = PROC / subdir
    d.mkdir(parents=True, exist_ok=True)
    base = sanitize(name)
    p = d / f"{base}.md"
    i = 1
    while p.exists():
        i += 1
        p = d / f"{base}__{i}.md"
    lines = ["---"]
    for k, v in meta.items():
        v = str(v).replace("\n", " ")
        lines.append(f"{k}: {v}")
    lines += ["---", "", text.strip(), ""]
    p.write_text("\n".join(lines), encoding="utf-8")
    return p

def read_env_path(key):
    v = os.environ.get(key) or load_env().get(key)
    if not v:
        raise SystemExit(f"missing env {key}; put it in knowledge_base/.env")
    return v
