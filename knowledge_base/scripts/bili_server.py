# -*- coding: utf-8 -*-
"""AutoDL 云端: B站 1080P 下载(登录态) + OSS 上传。跑在 /root/autodl-tmp/nba_dl/, 独立 venv。
用法: python3 bili_server.py [queue文件] [limit]
"""
import sys, os, json, time, re, pathlib, subprocess, shutil

BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
TMP = BASE / "tmp"
OUT = BASE / "videos"
COOKIE_F = BASE / "bili_cookie.txt"
DONE_F = BASE / "done.txt"
LOG = BASE / "bili_server.log"

def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)

def hdr():
    return {"Referer": "https://www.bilibili.com/", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0",
            "Cookie": COOKIE_F.read_text(encoding="utf-8").strip()}

def free_gb():
    return shutil.disk_usage(str(OUT)).free / 1e9

def dl_m4s(s, url, out):
    for att in range(3):
        try:
            with s.get(url, timeout=60, stream=True, headers=hdr()) as r:
                r.raise_for_status()
                with open(out, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            return True
        except Exception as e:
            log(f"  [m4s retry {att}] {repr(e)[:70]}")
            time.sleep(8)
    return False

def view_json(s, bvid):
    for att in range(5):
        r0 = s.get(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}", timeout=25, headers=hdr())
        try:
            j = r0.json()
            if j.get("code") == 0:
                return j
        except Exception:
            pass
        log(f"  [view risk] att={att} status={r0.status_code} len={len(r0.content)}, backoff")
        time.sleep(20 + att * 20)
    return None

def process_one(s, bvid, bucket):
    r = view_json(s, bvid)
    if r is None:
        log(f"[view fail] {bvid}")
        return None
    data = r.get("data") or {}
    title, cid = data.get("title", ""), (data.get("pages") or [{}])[0].get("cid")
    if not cid:
        log(f"[view fail] {bvid} {r.get('code')}")
        return None
    for att in range(3):
        rr = s.get("https://api.bilibili.com/x/player/wbi/playurl",
                   params={"bvid": bvid, "cid": cid, "qn": 112, "fnval": 16, "fnver": 0},
                   timeout=15, headers={**hdr(), "Referer": f"https://www.bilibili.com/video/{bvid}"}).json()
        dash = (rr.get("data") or {}).get("dash") if rr.get("code") == 0 else None
        if dash:
            break
        log(f"  [playurl retry {att}] code={rr.get('code')}"); time.sleep(30)
    if not dash:
        log(f"[no dash] {bvid}")
        return None
    v = (dash.get("video") or [{}])[0]
    a = (dash.get("audio") or [{}])[0]
    vf, af = TMP / f"{bvid}_v.m4s", TMP / f"{bvid}_a.m4s"
    if not dl_m4s(s, v.get("baseUrl"), vf, f"https://www.bilibili.com/video/{bvid}"):
        return None
    if not dl_m4s(s, a.get("baseUrl"), af, f"https://www.bilibili.com/video/{bvid}"):
        vf.unlink(missing_ok=True); return None
    out = OUT / f"bili_{bvid}_q{v.get('id')}.mp4"
    r2 = subprocess.run(["ffmpeg", "-y", "-i", str(vf), "-i", str(af), "-c", "copy",
                         "-movflags", "+faststart", str(out)], capture_output=True)
    vf.unlink(missing_ok=True); af.unlink(missing_ok=True)
    if r2.returncode != 0:
        log(f"[merge fail] {bvid}"); return None
    log(f"[got] {out.name} {out.stat().st_size/1e6:.0f}MB | {title[:40]}")
    return out, title

def main():
    queue_f = sys.argv[1] if len(sys.argv) > 1 else str(BASE / "queue.txt")
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    queue = [b for b in pathlib.Path(queue_f).read_text(encoding="utf-8").split() if b]
    done = set(DONE_F.read_text().split()) if DONE_F.exists() else set()
    todo = [b for b in queue if b not in done]
    log(f"todo={len(todo)} done={len(done)}")
    import oss2
    env = dict(l.split("=", 1) for l in (BASE / "oss_env.local").read_text().splitlines() if "=" in l)
    bucket = oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                         env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())
    n = 0
    for bvid in todo[:limit]:
        if free_gb() < 5:
            log("[DISK GUARD]"); break
        try:
            res = process_one(get_session(), bvid, bucket)
        except Exception as e:
            log(f"[FAIL] {bvid}: {repr(e)[:90]}"); time.sleep(10); continue
        if res:
            out, title = res
            key = f"kb/gameday_1010/{out.name}"
            ru = bucket.put_object_from_file(key, str(out))
            log(f"[oss] {out.name} status={ru.status}")
            if ru.status == 200:
                done.add(bvid); DONE_F.write_text("\n".join(done))
                out.unlink(missing_ok=True); n += 1
            else:
                time.sleep(10)
        time.sleep(15)
    log(f"[DONE] uploaded={n}")

PROXY = {"http": "http://127.0.0.1:17897", "https": "http://127.0.0.1:17897"}

def get_session():
    from curl_cffi import requests as cr
    s = cr.Session(impersonate="chrome", proxies=PROXY)
    s.headers.update({"User-Agent": hdr()["User-Agent"]})
    return s

if __name__ == "__main__":
    main()
