# -*- coding: utf-8 -*-
"""houdal(火箭vs独行侠) B站视频本地采集 — bilisearch→yt-dlp(cookie)→帧+音频→CPU ASR→三验→五件套 OSS
本地住宅IP直连B站(服务器DC IP搜索被风控); GPU 让给 B站 UP 管线, ASR_FORCE_CPU=1 启动。
OSS: kb/houdal_bili/<bvid>/ ; manifest: processed/houdal_bili/houdal_bili_manifest.jsonl
用法: ASR_FORCE_CPU=1 python houdal_bili_local.py [--max N]
"""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bili_up_pipeline import extract_frames, get_model, mk_session, view_meta  # 含 torch lib PATH 环境
os.environ.setdefault("ASR_SEG_DIR", r"D:\Desktop\NBA AWS\videos\houdal_bili_tmp")
os.environ.setdefault("HF_YT_ASR_ROOT", r"D:\Desktop\NBA AWS\knowledge_base\models\hf")
from yt_asr_server import asr_wav  # (wav, lang) 签名; seg/模型目录已按本地环境变量落位

import json, time, shutil, subprocess, zipfile, argparse, datetime, wave
from common import ROOT, PROC, log, save_md
from oss_upload import get_bucket

TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_bili_tmp")
OUT_D = PROC / "houdal_bili"
MANIFEST = OUT_D / "houdal_bili_manifest.jsonl"
SEEN_F = ROOT / "logs" / "houdal_bili_seen.txt"
NETSCAPE_F = pathlib.Path(r"D:\Desktop\NBA AWS\tools\bili_cookie_netscape.txt")
OSS_PRE = "kb/houdal_bili"
MIN_FREE_GB = 3.0
QUERIES = ["火箭 独行侠", "火箭vs独行侠 全场回放", "火箭 战术分析", "独行侠 战术",
           "杜兰特 火箭 首秀", "弗拉格 独行侠", "火箭 独行侠 集锦 解说"]

KEYS = ("火箭", "独行侠", "小牛", "申京", "杜兰特", "弗拉格")

def search_pool():
    """搜索结果页 SSR HTML 提 BV 号(bilisearch API 412 时的已验证绕法)"""
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    from wbi_bili_search import Bili, search_videos
    b = None
    for att in range(4):
        try:
            b = Bili()
            break
        except Exception as e:
            log(f"[bili init retry {att+1}/4] {repr(e)[:60]}")
            time.sleep(15)
    if b is None:
        log("[search] Bili init failed, exit")
        return []
    pool = {}
    for q in QUERIES:
        items = search_videos(b, q, pages=2)
        got = 0
        for it in items:
            vid = it["bvid"]
            if vid in seen or vid in pool:
                continue
            pool[vid] = {"id": vid, "title": "", "duration": 0, "query": q}
            got += 1
        log(f"[search] '{q}' +{got} pool={len(pool)}")
        time.sleep(3)
    return list(pool.values())

def bili_dl(vid):
    import yt_dlp
    url = f"https://www.bilibili.com/video/{vid}" if vid.upper().startswith("BV") else f"https://www.bilibili.com/av{vid.lstrip('av')}"
    opts = {"format": "bv*[height<=1080]+ba/bv*+ba/b",
            "outtmpl": str(TMP / f"{vid}.%(ext)s"),
            "merge_output_format": "mp4", "noplaylist": True,
            "quiet": True, "no_warnings": True, "noprogress": True,
            "retries": 3, "fragment_retries": 3, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4, "max_filesize": 3e9,
            "cookiefile": str(NETSCAPE_F)}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=True)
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

def process(item, b, s, hdr):
    vid = item["id"]
    v = view_meta(s, hdr, vid)
    if not v:
        return {"id": vid, "status": "view_fail"}
    if not any(k in v["title"] for k in KEYS):
        return {"id": vid, "status": "offtopic", "title": v["title"]}
    if v["duration"] and v["duration"] < 60:
        return {"id": vid, "status": "skip_short", "title": v["title"]}
    mp4 = TMP / f"{vid}.mp4"
    mp4.unlink(missing_ok=True)
    ok, meta = bili_dl(vid)
    if not ok or not mp4.exists():
        return {"id": vid, "status": "dl_fail", "title": item.get("title", "")}
    dur = meta.get("duration") or item.get("duration") or v.get("duration") or 0
    if dur and dur < 60:
        mp4.unlink(missing_ok=True)
        return {"id": vid, "status": "skip_short"}
    meta.setdefault("title", v["title"])
    log(f"[dl] {vid} h={meta.get('height')} {meta.get('title','')[:36]} ({mp4.stat().st_size/1e6:.0f}MB)")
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
    doc = save_md("houdal_bili", f"houdal_{vid}",
                  {"domain": "E_houdal_video", "source": "B站 火箭vs独行侠专项采集",
                   "url": f"https://www.bilibili.com/video/{vid}", "license": "内部研究引用",
                   "title": (meta.get("title") or item.get("title", ""))[:90],
                   "uploader": meta.get("uploader", "")},
                  f"# {meta.get('title', vid)}\n\n- 链接: https://www.bilibili.com/video/{vid} | UP: {meta.get('uploader','')}"
                  f"\n- 时长: {real_s:.0f}s | 帧采样: 每{interval}s({len(u_ts)})+场景切换({len(s_ts)})"
                  f"\n- 五件套: oss://{OSS_PRE}/{vid}/\n\n## 逐字稿\n\n" +
                  "\n".join(f"[{int(x//60):02d}:{int(x%60):02d}-{int(y//60):02d}:{int(y%60):02d}] {t}" for x, y, t in segs))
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
           "oss": ok_oss, "oss_dir": f"oss://nba-aws/{OSS_PRE}/{vid}/", "doc": f"processed/houdal_bili/{doc.name}",
           "crawl_time": datetime.datetime.now().isoformat(),
           "url": f"https://www.bilibili.com/video/{vid}"}
    if align == "pass":
        mp4.unlink(missing_ok=True); wav.unlink(missing_ok=True)
        idx_f.unlink(missing_ok=True); tr_f.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
        seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
        seen.add(vid)
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"[done] {vid} {align}")
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    OUT_D.mkdir(parents=True, exist_ok=True)
    b = get_bucket()
    s, hdr = mk_session()
    pool = search_pool()
    # 丢失件补救: manifest 里 align-fail(已下载后被删)的 bvid 强制并回队列
    if MANIFEST.exists():
        in_pool = {x["id"] for x in pool}
        n_retry = 0
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("align_status") == "fail" and not r.get("status") and r["id"] not in in_pool:
                pool.append({"id": r["id"], "title": r.get("title", ""), "duration": 0, "query": "manifest_retry"})
                n_retry += 1
        log(f"[manifest-retry] +{n_retry}")
    log(f"[queue] {len(pool)} max={a.max or 'ALL'}")
    n = 0
    for item in pool:
        if a.max and n >= a.max:
            break
        if shutil.disk_usage(str(TMP)).free / 1e9 < MIN_FREE_GB:
            log("[DISK GUARD] stop")
            break
        try:
            rec = process(item, b, s, hdr)
        except Exception as e:
            log(f"[FAIL] {item['id']}: {repr(e)[:120]}")
            time.sleep(8)
            continue
        if rec and rec.get("status"):
            rec.update({"align_status": "fail", "crawl_time": datetime.datetime.now().isoformat(),
                        "url": f"https://www.bilibili.com/video/{item['id']}"})
            with open(MANIFEST, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if rec:
            n += 1
        time.sleep(6)
    log(f"[HOUDAL BILI LOCAL DONE] processed={n}")

if __name__ == "__main__":
    main()
