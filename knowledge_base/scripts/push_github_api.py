# -*- coding: utf-8 -*-
"""GitHub 443 被断时的替代推送 v3: Git Data API 分批提交。
- 文件清单: -z + core.quotepath=false (中文路径不转义)
- 大树 502/504 规避: 每批 300 文件一个增量树提交, GitHub 端逐次拼装最终树
- blob sha 缓存断点续传
"""
import subprocess, json, base64, pathlib, sys, time
sys.path.insert(0, "D:/Tools/py_pkgs/rag_pkgs")
import requests

REPO = "CharlesLiuZC/NBA-AWS-CV-Agent"
API = "https://api.github.com"
ROOT = pathlib.Path(r"D:\Desktop\NBA AWS")
CACHE = ROOT / "knowledge_base" / "logs" / "blobs_cache.json"
BATCH = 300

def git(args):
    return subprocess.run(["git"] + args, capture_output=True, text=True, cwd=str(ROOT)).stdout

cred = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n",
                      capture_output=True, text=True).stdout
TOKEN = dict(l.split("=", 1) for l in cred.strip().splitlines() if "=" in l)["password"]
S = requests.Session()
S.headers.update({"Authorization": f"token {TOKEN}", "Accept": "application/vnd.github+json"})

rl = S.get(f"{API}/rate_limit", timeout=30).json()["resources"]["core"]
print(f"rate: {rl['remaining']}/{rl['limit']}", flush=True)

ref = S.get(f"{API}/repos/{REPO}/git/ref/heads/main", timeout=30)
base_sha = ref.json()["object"]["sha"] if ref.status_code == 200 else None
print(f"base={str(base_sha)[:10]}", flush=True)

raw = subprocess.run(["git", "-c", "core.quotepath=false", "diff-tree", "--no-commit-id",
                      "--name-only", "-z", "-r", "HEAD"], capture_output=True, cwd=str(ROOT)).stdout
files = [p.replace("\\", "/") for p in raw.decode("utf-8", "replace").split("\0") if p.strip()]
msg = git(["log", "-1", "--pretty=%B"]).strip()
print(f"files={len(files)}", flush=True)

cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
def head_tree():
    r = S.get(f"{API}/repos/{REPO}/git/commits/{base_sha}", timeout=30)
    return r.json()["tree"]["sha"]

def api_retry(fn, tag, tries=5):
    for k in range(tries):
        try:
            r = fn()
        except Exception as e:
            print(f"  {tag} exc{k}: {repr(e)[:80]}", flush=True)
            time.sleep(8)
            continue
        if r.status_code in (200, 201):
            return r
        print(f"  {tag} {k}: {r.status_code} {r.text[:140]}", flush=True)
        if r.status_code == 403:
            print("RATE LIMITED - resume later", flush=True)
            sys.exit(2)
        time.sleep(8)
    raise SystemExit(f"{tag} failed after {tries} tries")

n_blob = 0
batches = [files[i:i + BATCH] for i in range(0, len(files), BATCH)]
print(f"batches={len(batches)}", flush=True)
for bi, batch in enumerate(batches):
    entries = []
    for p in batch:
        if p in cache:
            entries.append({"path": p, "mode": "100644", "type": "blob", "sha": cache[p]})
            continue
        fp = ROOT / p
        if not fp.exists() or fp.stat().st_size > 90_000_000:
            print(f"  skip {p[:60]}", flush=True)
            continue
        b = fp.read_bytes()
        r = api_retry(lambda: S.post(f"{API}/repos/{REPO}/git/blobs",
                      json={"content": base64.b64encode(b).decode(), "encoding": "base64"},
                      timeout=60), f"blob[{p[:40]}]")
        sha = r.json()["sha"]
        cache[p] = sha
        entries.append({"path": p, "mode": "100644", "type": "blob", "sha": sha})
        n_blob += 1
    CACHE.write_text(json.dumps(cache), encoding="utf-8")
    bt = head_tree() if base_sha else None
    body = {"tree": entries} if not bt else {"base_tree": bt, "tree": entries}
    tr = api_retry(lambda: S.post(f"{API}/repos/{REPO}/git/trees", json=body, timeout=300), f"tree#{bi}")
    tree_sha = tr.json()["sha"]
    cbody = {"message": msg + f"\n\n(part {bi+1}/{len(batches)} via API)", "tree": tree_sha}
    if base_sha:
        cbody["parents"] = [base_sha]
    c = api_retry(lambda: S.post(f"{API}/repos/{REPO}/git/commits", json=cbody, timeout=60), f"commit#{bi}")
    base_sha = c.json()["sha"]
    rr = api_retry(lambda: S.patch(f"{API}/repos/{REPO}/git/refs/heads/main", json={"sha": base_sha}, timeout=60), f"ref#{bi}")
    print(f"batch {bi+1}/{len(batches)} ok head={base_sha[:10]} (blobs+{n_blob})", flush=True)

print(f"DONE commits={len(batches)} files={len(files)}", flush=True)
