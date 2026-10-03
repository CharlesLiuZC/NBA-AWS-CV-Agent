# -*- coding: utf-8 -*-
"""YouTube 英文解说整场 MP4 归档 -> videos/commentary_2526_en/
源=公开可看的整场上传(非会员/无DRM); 480P+最佳音轨(音频质量优先给 Qwen-Audio)。
磁盘守卫: 剩余<15GB 自动降 360P, <8GB 停。断点: yt_mp4_done.txt。
"""
import sys, time, pathlib, shutil, subprocess, re
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import log

VIDEOS_OUT = pathlib.Path(r"D:\Desktop\NBA AWS\videos\commentary_2526_en")
SEEN_F = pathlib.Path(__file__).parent.parent / "logs" / "yt_seen.txt"       # 已有转写的视频
DONE_F = pathlib.Path(__file__).parent.parent / "logs" / "yt_mp4_done.txt"
QUERIES = [
    "NBA full game broadcast english commentary",
    "NBA Finals full game", "NBA playoff full game broadcast",
    "NBA classic full game commentary", "NBA Christmas game full broadcast",
    "NBA Eastern Conference Finals full game", "NBA Western Conference Finals full game",
    "MLK day NBA full broadcast", "NBA Finals Game 7 full broadcast",
    "NBA play-in tournament full game", "NBA opening night full game broadcast",
    "NBA All-Star Game full broadcast",
]
MAX_PER_QUERY = 8
MAX_DOCS = 200
MIN_DUR = 5400

def free_gb(path):
    return shutil.disk_usage(str(path)).free / 1e9

def fmt_for(free):
    if free < 8:
        return None
    if free < 15:
        return "best[height<=360]/bestvideo[height<=360]+bestaudio"
    return "bestvideo[height<=480]+bestaudio/best[height<=480]/best"

def search_ids(n_per=MAX_PER_QUERY):
    import yt_dlp
    ids = []
    for q in QUERIES:
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True}) as y:
                r = y.extract_info(f"ytsearch{n_per}:{q}", download=False)
            for e in (r or {}).get("entries", []):
                vid = e.get("id")
                dur = e.get("duration") or 0
                if vid and dur >= MIN_DUR:
                    ids.append(vid)
        except Exception as ex:
            log(f"[search fail] {q[:30]}: {repr(ex)[:60]}")
        time.sleep(1)
    return list(dict.fromkeys(ids))

def download(vid):
    import yt_dlp
    free = free_gb(VIDEOS_OUT)
    fmt = fmt_for(free)
    if fmt is None:
        log("[DISK GUARD] <8GB, stop")
        return "diskfull"
    last = None
    for attempt in range(3):  # Clash 偶发断流: 重试+.part 自动续传; proxy="" 绕过系统代理探测(TUN接管)
        o = {"quiet": True, "no_warnings": True, "outtmpl": str(VIDEOS_OUT / "%(id)s.%(ext)s"),
             "format": fmt, "merge_output_format": "mp4",
             "concurrent_fragment_downloads": 4, "retries": 5, "proxy": "",
             "continuedl": True, "socket_timeout": 30}
        try:
            with yt_dlp.YoutubeDL(o) as y:
                y.download([f"https://www.youtube.com/watch?v={vid}"])
            return "ok"
        except Exception as e:
            last = repr(e)[:100]
            log(f"[retry {attempt}] {vid}: {last}")
            time.sleep(10)
    log(f"[dl fail] {vid}: {last}")
    return "fail"

def main():
    VIDEOS_OUT.mkdir(parents=True, exist_ok=True)
    done = set(DONE_F.read_text(encoding="utf-8").split()) if DONE_F.exists() else set()
    have = {p.stem for p in VIDEOS_OUT.glob("*.mp4")} | {p.stem for p in VIDEOS_OUT.glob("*.webm")} | {p.stem for p in VIDEOS_OUT.glob("*.mkv")}
    todo = [v for v in search_ids() if v not in done and v not in have]
    log(f"todo={len(todo)} done={len(done)} have={len(have)}")
    ok = fail = 0
    for i, vid in enumerate(todo):
        r = download(vid)
        if r == "diskfull":
            break
        if r == "ok":
            done.add(vid); ok += 1
            DONE_F.write_text("\n".join(done), encoding="utf-8")
        else:
            fail += 1
        if (i + 1) % 5 == 0:
            log(f"[progress] {i+1}/{len(todo)} ok={ok} fail={fail} free={free_gb(VIDEOS_OUT):.0f}GB")
        time.sleep(2)
    log(f"[DONE] ok={ok} fail={fail}")

if __name__ == "__main__":
    main()
