# -*- coding: utf-8 -*-
"""[AutoDL] 抖音视频对齐处理器: douyin_raw/*.mp4 → 五件套 OSS kb/tactics_dy/<id>/
复用 yt_asr_server 的帧提取/ASR; 轮询 douyin_meta.jsonl 增量; 断点=done 文件+OSS 存在性。
用法: venv_ytasr/bin/python dy_asr_server.py [--once]
"""
import os, sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(BASE / "models" / "hf"))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("ASR_FORCE_CPU", "1")  # 抖音走CPU: GPU留给训练与YouTube管线
sys.path.insert(0, str(BASE))

import json, time, shutil, subprocess, zipfile, argparse, datetime, wave
from yt_asr_server import extract_frames, get_model, asr_wav, fmt, bucket, log

RAW = BASE / "douyin_raw"
META_F = BASE / "douyin_meta.jsonl"
DONE_F = BASE / "logs" / "douyin_align_done.txt"
MANIFEST = BASE / "douyin_manifest.jsonl"
OSS_PRE = "kb/tactics_dy"
MIN_FREE_GB = 8.0

def process(rec, b):
    aid = rec["aweme_id"]
    if b.object_exists(f"{OSS_PRE}/{aid}/transcript.jsonl"):
        return "already"
    mp4 = RAW / f"{aid}.mp4"
    if not mp4.exists() or mp4.stat().st_size < 1e6:
        return "no_file"
    dur = int(rec.get("duration") or 0)
    tmp = BASE / "dy_tmp"
    tmp.mkdir(exist_ok=True)
    wav = tmp / f"{aid}_a16k.wav"
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   capture_output=True)
    fdir = tmp / f"{aid}_frames"
    try:
        u_ts, s_ts, interval = extract_frames(mp4, fdir, dur or 300)
    except Exception as e:
        log(f"[frames fail] {aid}: {repr(e)[:70]}")
        u_ts, s_ts, interval = [], [], 3
    asr_status, segs = "fail", []
    if wav.exists() and wav.stat().st_size > 30000:
        try:
            real_s, segs = asr_wav(wav, "zh")
            asr_status = "ok" if len(segs) >= 3 else "thin"
        except Exception as e:
            log(f"[asr fail] {aid}: {repr(e)[:90]}")
            real_s = dur
    else:
        real_s = dur
    max_ft = max(u_ts + s_ts) if (u_ts or s_ts) else 0
    asr_end = segs[-1][1] if segs else 0
    checks = {"duration_match": (abs(real_s - dur) <= 5) if dur else True,
              "asr_end_ok": (asr_end <= real_s + 2) if segs else None,
              "frames_ok": (max_ft <= real_s + 1) if (u_ts or s_ts) else None}
    align = "pass" if (checks["duration_match"] and checks["asr_end_ok"] and checks["frames_ok"]) else "fail"
    log(f"[align] {aid} {align} segs={len(segs)} checks={checks}")
    ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
    if align == "pass":
        p = f"{OSS_PRE}/{aid}/"
        ok_oss["video"] = b.put_object_from_file(f"{p}dy_{aid}.mp4", str(mp4)).status == 200
        if wav.exists():
            ok_oss["audio"] = b.put_object_from_file(f"{p}audio16k.wav", str(wav)).status == 200
        if fdir.exists() and any(fdir.iterdir()):
            zp = tmp / f"{aid}_frames.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(fdir.iterdir()):
                    z.write(f, f.name)
            ok_oss["frames"] = b.put_object_from_file(f"{p}frames.zip", str(zp)).status == 200
            zp.unlink(missing_ok=True)
        idx = tmp / f"{aid}_index.json"
        idx.write_text(json.dumps({"id": aid, "duration": real_s, "uniform_interval": interval,
                                   "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
                                   "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]},
                                  ensure_ascii=False), encoding="utf-8")
        ok_oss["index"] = b.put_object_from_file(f"{p}frames_index.json", str(idx)).status == 200
        tr = tmp / f"{aid}_transcript.jsonl"
        tr.write_text("\n".join(json.dumps({"start": round(x, 2), "end": round(y, 2), "text": t},
                                            ensure_ascii=False) for x, y, t in segs), encoding="utf-8")
        ok_oss["transcript"] = b.put_object_from_file(f"{p}transcript.jsonl", str(tr)).status == 200
        idx.unlink(missing_ok=True); tr.unlink(missing_ok=True)
    out = {"aweme_id": aid, "platform": "douyin", "desc": rec.get("desc", ""), "author": rec.get("author", ""),
           "duration": round(real_s, 1), "asr_status": asr_status, "segs": len(segs),
           "align_status": align, "checks": checks, "oss": ok_oss,
           "oss_dir": f"oss://nba-aws/{OSS_PRE}/{aid}/", "query": rec.get("query", ""),
           "crawl_time": rec.get("crawl_time", ""), "align_time": datetime.datetime.now().isoformat(),
           "url": f"https://www.douyin.com/video/{aid}"}
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(out, ensure_ascii=False) + "\n")
    if align == "pass":
        wav.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
        return "pass"
    return align

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    done = set(DONE_F.read_text().split()) if DONE_F.exists() else set()
    b = bucket()
    while True:
        recs = {}
        if META_F.exists():
            for line in META_F.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    recs[r["aweme_id"]] = r
                except Exception:
                    pass
        todo = [r for aid, r in sorted(recs.items()) if aid not in done]
        log(f"[scan] meta={len(recs)} todo={len(todo)}")
        for r in todo:
            free = shutil.disk_usage(str(BASE)).free / 1e9
            if free < MIN_FREE_GB:
                log("[DISK GUARD] stop")
                return
            try:
                st = process(r, b)
            except Exception as e:
                log(f"[FAIL] {r['aweme_id']}: {repr(e)[:120]}")
                time.sleep(5)
                continue
            if st in ("pass", "already"):
                done.add(r["aweme_id"])
                DONE_F.write_text("\n".join(done))
            time.sleep(3)
        if a.once:
            return
        time.sleep(120)

if __name__ == "__main__":
    main()
