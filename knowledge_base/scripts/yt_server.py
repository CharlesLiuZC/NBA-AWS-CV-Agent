# -*- coding: utf-8 -*-
"""AutoDL: YouTube 交锋视频 1080P -> OSS (经 mihomo 7890)。逐场: 下载->上传->删本地。"""
import sys, time, pathlib, subprocess, shutil

BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
TMP = BASE / "tmp"
OUT = BASE / "videos"
QUEUE = BASE / "yt_queue.txt"
DONE = BASE / "yt_done.txt"
LOG = BASE / "yt_server.log"
PROXY = "http://127.0.0.1:7890"
MIN_FREE_GB = 2.0

def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)

def free_gb():
    return shutil.disk_usage(str(OUT)).free / 1e9

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    ids = [x.strip() for x in QUEUE.read_text().split() if x.strip()]
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    todo = [v for v in ids if v not in done]
    log(f"todo={len(todo)} of {len(ids)}")
    import oss2
    env = dict(l.split("=", 1) for l in (BASE / "oss_env.local").read_text().splitlines() if "=" in l)
    bucket = oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                         env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())
    n = 0
    for vid in todo:
        if free_gb() < MIN_FREE_GB:
            log("[DISK GUARD]"); break
        f = None
        for att in range(3):
            try:
                log(f"[dl] {vid} att={att}")
                r = subprocess.run(["/root/autodl-tmp/nba_dl/venv/bin/yt-dlp",
                                    "--proxy", PROXY, "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
                                    "--merge-output-format", "mp4", "--retries", "5",
                                    "--socket-timeout", "30", "--concurrent-fragments", "4",
                                    "-o", str(TMP / "%(id)s.%(ext)s"),
                                    f"https://www.youtube.com/watch?v={vid}"], capture_output=True, timeout=3600)
                got = list(TMP.glob(f"{vid}.*"))
                got = [p for p in got if p.suffix in (".mp4", ".webm", ".mkv")]
                if got:
                    f = got[0]; break
                log(f"  [no file] att={att} stderr={r.stderr.decode(errors='replace')[-120:]}")
            except Exception as e:
                log(f"  [exc] {repr(e)[:90]}")
            time.sleep(10)
        if not f:
            continue
        key = f"kb/gameday_1010/houdal_yt_{vid}.mp4"
        ru = bucket.put_object_from_file(key, str(f))
        log(f"[oss] {vid} status={ru.status} {f.stat().st_size/1e6:.0f}MB")
        f.unlink(missing_ok=True)
        if ru.status == 200:
            done.add(vid); DONE.write_text("\n".join(done)); n += 1
        else:
            time.sleep(10)
    log(f"[DONE] uploaded={n}")

if __name__ == "__main__":
    main()
