# -*- coding: utf-8 -*-
"""火箭vs独行侠 视频下载→OSS→清理 流水线 (磁盘守卫: 剩余<2GB跳过清理后再续)
源: youtube_houdal_index.md 的交锋视频 + B站 houdal 专搜(匿名 playurl 低清)。
"""
import sys, re, time, pathlib, subprocess, shutil
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log
from oss_upload import get_bucket

TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_tmp")
IDX = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\processed\gameday_1010\youtube_houdal_index.md")
DONE_F = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\logs\houdal_oss_done.txt")
MIN_FREE_GB = 1.5

def free_gb():
    return shutil.disk_usage(str(TMP)).free / 1e9

def yt_ids():
    ids = []
    if IDX.exists():
        ids += re.findall(r"watch\?v=([A-Za-z0-9_-]{11})", IDX.read_text(encoding="utf-8"))
    return list(dict.fromkeys(ids))

def free_check():
    if free_gb() < MIN_FREE_GB:
        # 清理本目录残留 part
        for p in TMP.glob("*.part"):
            p.unlink(missing_ok=True)
        return free_gb() >= MIN_FREE_GB
    return True

def yt_one(vid):
    import yt_dlp
    TMP.mkdir(parents=True, exist_ok=True)
    o = {"quiet": True, "no_warnings": True, "outtmpl": str(TMP / "%(id)s.%(ext)s"),
         "format": "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
         "merge_output_format": "mp4", "retries": 5, "proxy": "", "continuedl": True,
         "concurrent_fragment_downloads": 4, "socket_timeout": 30}
    with yt_dlp.YoutubeDL(o) as y:
        info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
    for p in TMP.glob(f"{vid}.*"):
        if p.suffix in (".mp4", ".webm", ".mkv"):
            return p, info.get("title", "")
    return None, info.get("title", "")

def main():
    TMP.mkdir(parents=True, exist_ok=True)
    done = set(DONE_F.read_text(encoding="utf-8").split()) if DONE_F.exists() else set()
    bucket = get_bucket()
    n = 0
    for vid in yt_ids():
        if vid in done:
            continue
        if not free_check():
            log("[DISK] no space, stop")
            break
        try:
            f, title = yt_one(vid)
        except Exception as e:
            log(f"[dl fail] {vid}: {repr(e)[:90]}")
            time.sleep(5)
            continue
        if not f:
            continue
        key = f"kb/gameday_1010/houdal_yt_{vid}.mp4"
        try:
            r = bucket.put_object_from_file(key, str(f))
            log(f"[oss] {vid} status={r.status} title={title[:40]}")
            if r.status == 200:
                done.add(vid)
                DONE_F.write_text("\n".join(done), encoding="utf-8")
                n += 1
        except Exception as e:
            log(f"[oss fail] {vid}: {repr(e)[:90]}")
            time.sleep(5)
            continue
        f.unlink(missing_ok=True)  # 上云后删本地
    log(f"[DONE] yt uploaded={n}")

if __name__ == "__main__":
    main()
