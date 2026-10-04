# -*- coding: utf-8 -*-
"""YouTube 篮球战术可视化解说采集 (多平台扩采 P0)
搜索(ytsearch)→去重→1080P下载→帧+16k音频→faster-whisper ASR(中英自动)→对齐三验
→文档 processed/tactics_yt/yt_<id>.md → OSS kb/tactics_yt/<id>/ 五件套 → yt_manifest.jsonl → 删本地
对齐标准与 B站管线同轴(0 基媒体秒): frames_index.json 图↔秒, transcript.jsonl 文↔秒。
用法: python fetch_yt_tactics.py [--max N] [--total N]
"""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bili_up_pipeline import extract_frames, get_model  # 复用帧提取/ASR模型(含 torch lib PATH 环境)

import json, time, hashlib, shutil, subprocess, zipfile, argparse, datetime, re, wave
from common import ROOT, PROC, log, save_md
from oss_upload import get_bucket

TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\yt_tactics_tmp")
OUT_D = PROC / "tactics_yt"
MANIFEST = OUT_D / "yt_manifest.jsonl"
SEEN_F = ROOT / "logs" / "yt_tactics_seen.txt"
MIN_FREE_GB = 3.0
OSS_PRE = "kb/tactics_yt"

QUERIES = [
    "NBA tactics film breakdown", "basketball X's and O's explained",
    "pick and roll coverages film", "zone defense basketball film breakdown",
    "NBA offense sets breakdown", "basketball plays diagram animation",
    "Half Court Hoops basketball", "Thinking Basketball offense breakdown",
    "Basketball Immersion coach", "篮球战术 分析 教学",
]
PER_QUERY, DUR_MIN, DUR_MAX = 8, 240, 3600

def fmt(s):
    return f"{int(s//60):02d}:{int(s%60):02d}"

def search_pool():
    import yt_dlp
    seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
    pool = {}
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True}
    for q in QUERIES:
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(f"ytsearch{PER_QUERY}:{q}", download=False)
        except Exception as e:
            log(f"[search fail] {q}: {repr(e)[:80]}")
            continue
        got = 0
        for e in (info or {}).get("entries") or []:
            vid = e.get("id")
            dur = e.get("duration") or 0
            if not vid or vid in seen or vid in pool:
                continue
            if dur and not (DUR_MIN <= dur <= DUR_MAX):
                continue
            pool[vid] = {"id": vid, "title": e.get("title", ""), "duration": dur or 0,
                         "channel": e.get("channel") or e.get("uploader") or ""}
            got += 1
        log(f"[search] '{q[:30]}' +{got} pool={len(pool)}")
        time.sleep(2)
    return list(pool.values())

def yt_dl(vid):
    import yt_dlp
    opts = {"format": "bv*[height<=1080]+ba/bv*+ba/b",
            "outtmpl": str(TMP / f"{vid}.%(ext)s"),
            "merge_output_format": "mp4", "noplaylist": True,
            "quiet": True, "no_warnings": True, "noprogress": True,
            "retries": 3, "fragment_retries": 3, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4, "max_filesize": 3e9, "proxy": ""}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
        h = 0
        for f in (info or {}).get("requested_formats") or []:
            h = max(h, f.get("height") or 0)
        meta = {"title": (info or {}).get("title", ""), "channel": (info or {}).get("channel", ""),
                "duration": (info or {}).get("duration") or 0, "height": h or (info or {}).get("height") or 0,
                "lang": (info or {}).get("language") or ""}
        return pathlib.Path(TMP / f"{vid}.mp4").exists(), meta
    except Exception as e:
        log(f"[ytdlp fail] {vid}: {repr(e)[:100]}")
        return False, {}

def asr_wav(wav, lang):
    m = get_model()
    with wave.open(str(wav), "rb") as w:
        total_s = w.getnframes() / w.getframerate()
    CHUNK, lines = 600, []
    n = max(1, int(total_s // CHUNK) + (1 if total_s % CHUNK else 0))
    zh = (lang or "") .startswith("zh")
    if zh:
        lp = "以下是篮球战术分析与教学视频的普通话中文讲解，涉及挡拆、联防、换防、跑位、战术板、空间、终结等术语。"
    else:
        lp = "Basketball tactics film session: pick and roll, coverages, zone defense, spacing, sets, rotations."
    for ci in range(n):
        off = ci * CHUNK
        seg = TMP / f"seg_{os.getpid()}.wav"
        subprocess.run(["ffmpeg", "-y", "-ss", str(max(0, off - (1 if ci else 0))), "-t", str(CHUNK + 2),
                        "-i", str(wav), "-ac", "1", "-ar", "16000", str(seg)], capture_output=True)
        segs, _ = m.transcribe(str(seg), language=("zh" if zh else ("en" if lang else None)),
                               vad_filter=True, vad_parameters={"min_silence_duration_ms": 500},
                               beam_size=5, initial_prompt=lp)
        for x in segs:
            t0 = max(0, off - (1 if ci else 0)) + x.start
            if x.text.strip():
                lines.append((t0, t0 + (x.end - x.start), x.text.strip()))
        seg.unlink(missing_ok=True)
    return total_s, lines

def process(vid, bucket):
    mp4 = TMP / f"{vid}.mp4"
    mp4.unlink(missing_ok=True)
    ok, meta = yt_dl(vid)
    if not ok or not mp4.exists():
        return {"id": vid, "status": "dl_fail"}
    log(f"[dl] {vid} h={meta.get('height')} {meta.get('title', '')[:40]} ({mp4.stat().st_size/1e6:.0f}MB)")
    dur = meta.get("duration") or 0
    wav = TMP / f"{vid}_a16k.wav"
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   capture_output=True)
    fdir = TMP / f"{vid}_frames"
    try:
        u_ts, s_ts, interval = extract_frames(mp4, fdir, dur)
    except Exception as e:
        log(f"[frames fail] {repr(e)[:70]}")
        u_ts, s_ts, interval = [], [], 3
    asr_status, segs = "fail", []
    if wav.exists() and wav.stat().st_size > 50000:
        try:
            real_s, segs = asr_wav(wav, meta.get("lang"))
            asr_status = "ok" if len(segs) >= 5 else "thin"
        except Exception as e:
            log(f"[asr fail] {repr(e)[:90]}")
            real_s = dur
    else:
        real_s = dur
    max_ft = max(u_ts + s_ts) if (u_ts or s_ts) else 0
    asr_end = segs[-1][1] if segs else 0
    checks = {"duration_match": abs(real_s - dur) <= 5,
              "asr_end_ok": (asr_end <= dur + 2) if segs else None,
              "frames_ok": (max_ft <= dur + 1) if (u_ts or s_ts) else None}
    align = "pass" if (checks["duration_match"] and checks["asr_end_ok"] and checks["frames_ok"]) else "fail"
    log(f"[align] {vid} {align} checks={checks}")
    idx = {"id": vid, "duration": dur, "uniform_interval": interval,
           "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
           "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]}
    idx_f = TMP / f"{vid}_frames_index.json"
    idx_f.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    tr_f = TMP / f"{vid}_transcript.jsonl"
    tr_f.write_text("\n".join(json.dumps({"start": round(a, 2), "end": round(b, 2), "text": t},
                                          ensure_ascii=False) for a, b, t in segs), encoding="utf-8")
    doc = build_doc(vid, meta, dur, meta.get("height"), u_ts, s_ts, interval, segs, asr_status)
    ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
    if align == "pass":
        p = f"{OSS_PRE}/{vid}/"
        ok_oss["video"] = bucket.put_object_from_file(f"{p}yt_{vid}_{meta.get('height')}p.mp4", str(mp4)).status == 200
        if wav.exists():
            ok_oss["audio"] = bucket.put_object_from_file(f"{p}audio16k.wav", str(wav)).status == 200
        if fdir.exists() and any(fdir.iterdir()):
            zpath = TMP / f"{vid}_frames.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(fdir.iterdir()):
                    z.write(f, f.name)
            ok_oss["frames"] = bucket.put_object_from_file(f"{p}frames.zip", str(zpath)).status == 200
            zpath.unlink(missing_ok=True)
        ok_oss["index"] = bucket.put_object_from_file(f"{p}frames_index.json", str(idx_f)).status == 200
        ok_oss["transcript"] = bucket.put_object_from_file(f"{p}transcript.jsonl", str(tr_f)).status == 200
    rec = {"id": vid, "platform": "youtube", "title": meta.get("title", ""), "channel": meta.get("channel", ""),
           "duration_api": dur, "duration_real": round(real_s, 1), "quality": meta.get("height"),
           "lang": meta.get("lang", ""), "asr_status": asr_status, "segs": len(segs),
           "align_status": align, "checks": checks, "oss": ok_oss,
           "oss_dir": f"oss://nba-aws/{OSS_PRE}/{vid}/",
           "doc": f"processed/tactics_yt/yt_{vid}.md",
           "frames": {"uniform_interval": interval, "uniform_n": len(u_ts), "scene_n": len(s_ts)},
           "crawl_time": datetime.datetime.now().isoformat(),
           "url": f"https://www.youtube.com/watch?v={vid}"}
    if align == "pass":
        mp4.unlink(missing_ok=True); wav.unlink(missing_ok=True)
        idx_f.unlink(missing_ok=True); tr_f.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
        seen = set(SEEN_F.read_text(encoding="utf-8").split()) if SEEN_F.exists() else set()
        seen.add(vid)
        SEEN_F.write_text("\n".join(seen), encoding="utf-8")
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"[done] {vid} {align} segs={len(segs)} oss={ok_oss}")
    return rec

def build_doc(vid, meta, dur, h, u_ts, s_ts, interval, segs, asr_status):
    L = [f"# {meta.get('title', vid)}", "",
         f"- YouTube: https://www.youtube.com/watch?v={vid} | 频道: {meta.get('channel', '')} | 画质: {h}p",
         f"- 时长: {fmt(dur)} | 帧采样: 均匀每{interval}s({len(u_ts)}张) + 场景切换({len(s_ts)}张)",
         f"- 五件套: oss://{OSS_PRE}/{vid}/", ""]
    if s_ts:
        L += ["## 场景切换时刻(战术板/可视化关键点)", ""]
        L += ["- " + fmt(t) for t in s_ts[:80]]
        L += [""]
    if segs and asr_status == "ok":
        L += [f"## 逐字稿（时间戳对齐, {len(segs)} 段）", ""]
        L += [f"[{fmt(a)}-{fmt(b)}] {t}" for a, b, t in segs]
    else:
        L += ["## 逐字稿", "", f"(ASR status={asr_status}, 待重跑)"]
    return save_md("tactics_yt", f"yt_{vid}",
                   {"domain": "E_tactics_video", "source": "YouTube 篮球战术可视化解说采集",
                    "url": f"https://www.youtube.com/watch?v={vid}", "license": "内部研究引用",
                    "title": (meta.get("title") or "")[:90], "channel": meta.get("channel", "")},
                   "\n".join(L))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0, help="本轮最多处理 N 支(0=全部)")
    a = ap.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    OUT_D.mkdir(parents=True, exist_ok=True)
    done = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                if r.get("align_status") == "pass":
                    done.add(r["id"])
            except Exception:
                pass
    pool = [v for v in search_pool() if v["id"] not in done]
    log(f"[queue] {len(pool)} (done={len(done)}) max={a.max or 'ALL'}")
    bucket = get_bucket()
    n = 0
    for v in pool:
        if a.max and n >= a.max:
            break
        free = shutil.disk_usage(str(TMP)).free / 1e9
        if free < MIN_FREE_GB:
            log(f"[DISK GUARD] free={free:.1f}GB stop")
            break
        try:
            rec = process(v["id"], bucket)
        except Exception as e:
            log(f"[FAIL] {v['id']}: {repr(e)[:130]}")
            time.sleep(10)
            continue
        if rec and rec.get("status"):
            rec.update({"align_status": "fail", "crawl_time": datetime.datetime.now().isoformat(),
                        "url": f"https://www.youtube.com/watch?v={v['id']}", "platform": "youtube"})
            with open(MANIFEST, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if rec:
            n += 1
        time.sleep(5)
    log(f"[YT TACTICS DONE] processed={n}")

if __name__ == "__main__":
    main()
