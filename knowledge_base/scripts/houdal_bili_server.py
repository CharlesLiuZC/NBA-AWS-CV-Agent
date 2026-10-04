# -*- coding: utf-8 -*-
"""[AutoDL] houdal(火箭vs独行侠) B站视频服务器直采 — bilisearch→yt-dlp(cookie)→五件套 OSS kb/houdal_bili/
yt-dlp 直连 B站在 AutoDL 实证正常(内部处理风控); ASR 走 CPU(ASR_FORCE_CPU 由启动环境决定)。
用法: venv_ytasr/bin/python houdal_bili_server.py [--max N]
"""
import os, sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(BASE / "models" / "hf"))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("ASR_FORCE_CPU", "1")
sys.path.insert(0, str(BASE))

import json, time, shutil, subprocess, zipfile, argparse, datetime, wave
from yt_asr_server import extract_frames, get_model, asr_wav, fmt, bucket, log

TMP = BASE / "bilihoudal_tmp"
DONE_F = BASE / "logs" / "bilihoudal_done.txt"
MANIFEST = BASE / "bilihoudal_manifest.jsonl"
OSS_PRE = "kb/houdal_bili"
COOKIE = str(BASE / "bili_cookie_netscape.txt")
QUERIES = ["火箭 独行侠", "火箭vs独行侠 全场回放", "火箭 战术分析", "独行侠 战术",
           "杜兰特 火箭 首秀", "弗拉格 独行侠", "火箭 独行侠 集锦 解说"]
MIN_FREE_GB = 8.0

def bili_search_pool():
    import yt_dlp
    done = set(DONE_F.read_text().split()) if DONE_F.exists() else set()
    pool = {}
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
            "skip_download": True, "cookiefile": COOKIE}
    for q in QUERIES:
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(f"bilisearch12:{q}", download=False)
        except Exception as e:
            log(f"[search fail] {q}: {repr(e)[:80]}")
            continue
        got = 0
        for e in (info or {}).get("entries") or []:
            vid = e.get("id")  # av 纯数字号
            if not vid or vid in pool:
                continue
            title = e.get("title") or ""
            if vid in done or "火箭" not in title and "独行侠" not in title and "小牛" not in title:
                continue
            pool[vid] = {"id": vid, "title": title, "duration": e.get("duration") or 0, "query": q}
            got += 1
        log(f"[search] '{q}' +{got} pool={len(pool)}")
        time.sleep(4)
    return list(pool.values())

def bili_dl(vid):
    import yt_dlp
    opts = {"format": "bv*[height<=1080]+ba/bv*+ba/b",
            "outtmpl": str(TMP / f"{vid}.%(ext)s"),
            "merge_output_format": "mp4", "noplaylist": True,
            "quiet": True, "no_warnings": True, "noprogress": True,
            "retries": 3, "fragment_retries": 3, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4, "max_filesize": 3e9,
            "cookiefile": COOKIE}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.bilibili.com/{vid}", download=True)
        h = 0
        for f in (info or {}).get("requested_formats") or []:
            h = max(h, f.get("height") or 0)
        return (pathlib.Path(TMP / f"{vid}.mp4").exists(),
                {"title": (info or {}).get("title", ""), "duration": (info or {}).get("duration") or 0,
                 "height": h or (info or {}).get("height") or 0,
                 "uploader": (info or {}).get("uploader") or ""})
    except Exception as e:
        log(f"[ytdlp fail] {vid}: {repr(e)[:100]}")
        return False, {}

def process(item, b):
    vid = item["id"]
    if b.object_exists(f"{OSS_PRE}/{vid}/transcript.jsonl"):
        log(f"[skip oss] {vid}")
        return {"id": vid, "status": "already_on_oss"}
    mp4 = TMP / f"{vid}.mp4"
    mp4.unlink(missing_ok=True)
    ok, meta = bili_dl(vid)
    if not ok or not mp4.exists():
        return {"id": vid, "status": "dl_fail", "title": item.get("title", "")}
    dur = meta.get("duration") or item.get("duration") or 0
    if dur and dur < 60:
        mp4.unlink(missing_ok=True)
        return {"id": vid, "status": "skip_short"}
    log(f"[dl] {vid} h={meta.get('height')} {meta.get('title', '')[:36]} ({mp4.stat().st_size/1e6:.0f}MB)")
    wav = TMP / f"{vid}_a16k.wav"
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   capture_output=True)
    fdir = TMP / f"{vid}_frames"
    try:
        u_ts, s_ts, interval = extract_frames(mp4, fdir, dur or 600)
    except Exception as e:
        log(f"[frames fail] {repr(e)[:70]}")
        u_ts, s_ts, interval = [], [], 3
    asr_status, segs = "fail", []
    if wav.exists() and wav.stat().st_size > 50000:
        try:
            real_s, segs = asr_wav(wav, "zh")
            asr_status = "ok" if len(segs) >= 5 else "thin"
        except Exception as e:
            log(f"[asr fail] {repr(e)[:90]}")
            real_s = dur
    else:
        real_s = dur
    max_ft = max(u_ts + s_ts) if (u_ts or s_ts) else 0
    asr_end = segs[-1][1] if segs else 0
    checks = {"duration_match": abs(real_s - (dur or real_s)) <= 5,
              "asr_end_ok": (asr_end <= real_s + 2) if segs else None,
              "frames_ok": (max_ft <= real_s + 1) if (u_ts or s_ts) else None}
    align = "pass" if (checks["duration_match"] and checks["asr_end_ok"] and checks["frames_ok"]) else "fail"
    log(f"[align] {vid} {align} segs={len(segs)} checks={checks}")
    idx_f = TMP / f"{vid}_index.json"
    idx_f.write_text(json.dumps({"id": vid, "duration": real_s, "uniform_interval": interval,
                                 "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
                                 "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]},
                                ensure_ascii=False), encoding="utf-8")
    tr_f = TMP / f"{vid}_tr.jsonl"
    tr_f.write_text("\n".join(json.dumps({"start": round(x, 2), "end": round(y, 2), "text": t},
                                          ensure_ascii=False) for x, y, t in segs), encoding="utf-8")
    ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
    if align == "pass":
        p = f"{OSS_PRE}/{vid}/"
        ok_oss["video"] = b.put_object_from_file(f"{p}bili_{vid}_{meta.get('height')}p.mp4", str(mp4)).status == 200
        if wav.exists():
            ok_oss["audio"] = b.put_object_from_file(f"{p}audio16k.wav", str(wav)).status == 200
        if fdir.exists() and any(fdir.iterdir()):
            zp = TMP / f"{vid}_frames.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(fdir.iterdir()):
                    z.write(f, f.name)
            ok_oss["frames"] = b.put_object_from_file(f"{p}frames.zip", str(zp)).status == 200
            zp.unlink(missing_ok=True)
        ok_oss["index"] = b.put_object_from_file(f"{p}frames_index.json", str(idx_f)).status == 200
        ok_oss["transcript"] = b.put_object_from_file(f"{p}transcript.jsonl", str(tr_f)).status == 200
    rec = {"id": vid, "platform": "bilibili", "line": "houdal", "title": meta.get("title", item.get("title", "")),
           "uploader": meta.get("uploader", ""), "duration": round(real_s, 1), "quality": meta.get("height"),
           "asr_status": asr_status, "segs": len(segs), "align_status": align, "checks": checks,
           "oss": ok_oss, "oss_dir": f"oss://nba-aws/{OSS_PRE}/{vid}/",
           "crawl_time": datetime.datetime.now().isoformat(),
           "url": f"https://www.bilibili.com/{vid}"}
    if align == "pass":
        mp4.unlink(missing_ok=True); wav.unlink(missing_ok=True)
        idx_f.unlink(missing_ok=True); tr_f.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
        done = set(DONE_F.read_text().split()) if DONE_F.exists() else set()
        done.add(vid)
        DONE_F.write_text("\n".join(done))
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"[done] {vid} {align}")
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    (BASE / "logs").mkdir(exist_ok=True)
    b = bucket()
    pool = bili_search_pool()
    log(f"[queue] {len(pool)} max={a.max or 'ALL'}")
    n = 0
    for item in pool:
        if a.max and n >= a.max:
            break
        if shutil.disk_usage(str(TMP)).free / 1e9 < MIN_FREE_GB:
            log("[DISK GUARD] stop")
            break
        try:
            rec = process(item, b)
        except Exception as e:
            log(f"[FAIL] {item['id']}: {repr(e)[:120]}")
            time.sleep(8)
            continue
        if rec and rec.get("status"):
            rec.update({"align_status": "fail", "crawl_time": datetime.datetime.now().isoformat(),
                        "url": f"https://www.bilibili.com/{item['id']}"})
            with open(MANIFEST, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if rec:
            n += 1
        time.sleep(6)
    log(f"[HOUDAL BILI DONE] processed={n}")

if __name__ == "__main__":
    main()
