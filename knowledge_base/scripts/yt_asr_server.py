# -*- coding: utf-8 -*-
"""[AutoDL] YouTube 战术视频云端 ASR 管线 — 与本地倒序并行
队列: /root/autodl-tmp/nba_dl/yt_queue.json (本地导出, 云端从队尾倒序处理)
防撞: ①本地已完成清单 yt_local_done.txt 跳过 ②OSS 已有 transcript.jsonl 跳过(幂等)
流程: yt-dlp(经 mihomo 7890)→ffmpeg 帧+16k音频→faster-whisper(cuda→cpu 兜底)→对齐三验
      →五件套上传 OSS kb/tactics_yt/<id>/ → yt_server_manifest.jsonl → 删本地
用法: venv_ytasr/bin/python yt_asr_server.py [--max N]
"""
import os, sys, pathlib
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(BASE / "models" / "hf"))
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

import json, time, shutil, subprocess, zipfile, argparse, datetime, re, wave

QUEUE_F = BASE / "yt_queue.json"
LOCAL_DONE_F = BASE / "yt_local_done.txt"
DONE_F = BASE / "logs" / "yt_server_done.txt"
MANIFEST = BASE / "yt_server_manifest.jsonl"
TMP = BASE / "yt_tmp"
OSS_PRE = "kb/tactics_yt"
MIN_FREE_GB = 8.0
PROXY = "http://127.0.0.1:7890"

def log(*a):
    print(*a, flush=True)

def bucket():
    import oss2
    env = dict(l.split("=", 1) for l in (BASE / "oss_env.local").read_text().splitlines() if "=" in l)
    return oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                       env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())

def yt_dl(vid):
    import yt_dlp
    opts = {"format": "bv*[height<=1080]+ba/bv*+ba/b",
            "outtmpl": str(TMP / f"{vid}.%(ext)s"),
            "merge_output_format": "mp4", "noplaylist": True,
            "quiet": True, "no_warnings": True, "noprogress": True,
            "retries": 3, "fragment_retries": 3, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4, "max_filesize": 3e9, "proxy": PROXY}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=True)
        h = 0
        for f in (info or {}).get("requested_formats") or []:
            h = max(h, f.get("height") or 0)
        return (pathlib.Path(TMP / f"{vid}.mp4").exists(),
                {"title": (info or {}).get("title", ""), "channel": (info or {}).get("channel", ""),
                 "duration": (info or {}).get("duration") or 0,
                 "height": h or (info or {}).get("height") or 0,
                 "lang": (info or {}).get("language") or ""})
    except Exception as e:
        log(f"[ytdlp fail] {vid}: {repr(e)[:100]}")
        return False, {}

def extract_frames(mp4, fdir, duration):
    fdir.mkdir(parents=True, exist_ok=True)
    interval = max(3, int(duration // 400) or 3)
    def run(vf, pat):
        r = subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vf", vf + ",showinfo",
                            "-vsync", "vfr", "-q:v", "3", str(fdir / pat)], capture_output=True)
        return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr.decode("utf-8", "ignore"))]
    u_ts = run(f"fps=1/{interval}", "u_%05d.jpg")
    s_ts = run("select='gt(scene,0.30)'", "s_%05d.jpg")
    if len(s_ts) > 300:
        s_ts = s_ts[::len(s_ts) // 300 + 1]
    return u_ts, s_ts, interval

_model = None
def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        root = os.environ.get("HF_YT_ASR_ROOT") or str(BASE / "models" / "hf")
        chain = (("cpu", "int8"),) if os.environ.get("ASR_FORCE_CPU") else \
                (("cuda", "float16"), ("cuda", "int8_float16"), ("cpu", "int8"))
        # 布局尝试: download_root 平铺(服务器) -> HF_HOME hub/(本地) -> 在线(hf-mirror)
        for attempt in ("dl_root", "hf_home", "online"):
            old_hf_home = os.environ.get("HF_HOME")
            try:
                for dev, ct in chain:
                    try:
                        if attempt == "dl_root":
                            m = WhisperModel("medium", device=dev, compute_type=ct,
                                             download_root=root, local_files_only=True)
                        elif attempt == "hf_home":
                            os.environ["HF_HOME"] = root  # 仅本次尝试内生效, finally 恢复
                            m = WhisperModel("medium", device=dev, compute_type=ct, local_files_only=True)
                        else:
                            m = WhisperModel("medium", device=dev, compute_type=ct, download_root=root)
                        _model = m
                        log(f"[asr] model on {dev}/{ct} ({attempt})")
                        return _model
                    except Exception as e:
                        log(f"[asr] {attempt}/{dev}/{ct}: {repr(e)[:70]}")
            except Exception as e:
                log(f"[asr] {attempt} outer fail: {repr(e)[:70]}")
            finally:
                if old_hf_home is None:
                    os.environ.pop("HF_HOME", None)
                else:
                    os.environ["HF_HOME"] = old_hf_home
        raise RuntimeError("no ASR backend")
    return _model

def asr_wav(wav, lang):
    m = get_model()
    seg_dir = pathlib.Path(os.environ.get("ASR_SEG_DIR") or str(TMP))
    seg_dir.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav), "rb") as w:
        total_s = w.getnframes() / w.getframerate()
    CHUNK, lines = 600, []
    n = max(1, int(total_s // CHUNK) + (1 if total_s % CHUNK else 0))
    zh = (lang or "").startswith("zh")
    lp = "以下是篮球战术分析与教学视频的普通话中文讲解，涉及挡拆、联防、换防、跑位、战术板、空间、终结等术语。" if zh \
        else "Basketball tactics film session: pick and roll, coverages, zone defense, spacing, sets, rotations."
    for ci in range(n):
        off = ci * CHUNK
        seg = seg_dir / f"seg_{os.getpid()}_{ci}.wav"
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

def fmt(s):
    return f"{int(s//60):02d}:{int(s%60):02d}"

def process(vid, meta0, b):
    if b.object_exists(f"{OSS_PRE}/{vid}/transcript.jsonl"):
        log(f"[skip oss] {vid} 已有五件套(本地或其他实例完成)")
        return {"id": vid, "status": "already_on_oss"}
    mp4 = TMP / f"{vid}.mp4"
    mp4.unlink(missing_ok=True)
    ok, meta = yt_dl(vid)
    if not ok or not mp4.exists():
        return {"id": vid, "status": "dl_fail"}
    dur = meta.get("duration") or meta0.get("duration") or 0
    log(f"[dl] {vid} h={meta.get('height')} {meta.get('title', '')[:40]} ({mp4.stat().st_size/1e6:.0f}MB)")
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
    idx_f = TMP / f"{vid}_frames_index.json"
    idx_f.write_text(json.dumps({"id": vid, "duration": dur, "uniform_interval": interval,
                                 "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
                                 "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]},
                                ensure_ascii=False), encoding="utf-8")
    tr_f = TMP / f"{vid}_transcript.jsonl"
    tr_f.write_text("\n".join(json.dumps({"start": round(x, 2), "end": round(y, 2), "text": t},
                                          ensure_ascii=False) for x, y, t in segs), encoding="utf-8")
    ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
    if align == "pass":
        p = f"{OSS_PRE}/{vid}/"
        ok_oss["video"] = b.put_object_from_file(f"{p}yt_{vid}_{meta.get('height')}p.mp4", str(mp4)).status == 200
        if wav.exists():
            ok_oss["audio"] = b.put_object_from_file(f"{p}audio16k.wav", str(wav)).status == 200
        if fdir.exists() and any(fdir.iterdir()):
            zpath = TMP / f"{vid}_frames.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(fdir.iterdir()):
                    z.write(f, f.name)
            ok_oss["frames"] = b.put_object_from_file(f"{p}frames.zip", str(zpath)).status == 200
            zpath.unlink(missing_ok=True)
        ok_oss["index"] = b.put_object_from_file(f"{p}frames_index.json", str(idx_f)).status == 200
        ok_oss["transcript"] = b.put_object_from_file(f"{p}transcript.jsonl", str(tr_f)).status == 200
    rec = {"id": vid, "platform": "youtube", "worker": "autodl", "title": meta.get("title", ""),
           "channel": meta.get("channel", ""), "duration_api": dur, "duration_real": round(real_s, 1),
           "quality": meta.get("height"), "lang": meta.get("lang", ""), "asr_status": asr_status,
           "segs": len(segs), "align_status": align, "checks": checks, "oss": ok_oss,
           "oss_dir": f"oss://nba-aws/{OSS_PRE}/{vid}/",
           "crawl_time": datetime.datetime.now().isoformat(),
           "url": f"https://www.youtube.com/watch?v={vid}"}
    if align == "pass":
        mp4.unlink(missing_ok=True); wav.unlink(missing_ok=True)
        idx_f.unlink(missing_ok=True); tr_f.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"[done] {vid} {align} segs={len(segs)} oss={ok_oss}")
    return rec

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0)
    a = ap.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    (BASE / "logs").mkdir(exist_ok=True)
    queue = json.loads(QUEUE_F.read_text(encoding="utf-8"))
    queue.reverse()  # 与本地倒序
    done = set(DONE_F.read_text().split()) if DONE_F.exists() else set()
    if LOCAL_DONE_F.exists():
        done |= set(LOCAL_DONE_F.read_text().split())
    todo = [v for v in queue if v["id"] not in done]
    log(f"[queue] {len(todo)} reversed (done={len(done)}) max={a.max or 'ALL'}")
    b = bucket()
    n = 0
    for v in todo:
        if a.max and n >= a.max:
            break
        free = shutil.disk_usage(str(TMP)).free / 1e9
        if free < MIN_FREE_GB:
            log(f"[DISK GUARD] free={free:.1f}GB stop")
            break
        try:
            rec = process(v["id"], v, b)
        except Exception as e:
            log(f"[FAIL] {v['id']}: {repr(e)[:130]}")
            time.sleep(10)
            continue
        if rec:
            n += 1
            if rec.get("status"):
                rec.update({"align_status": "fail", "crawl_time": datetime.datetime.now().isoformat(),
                            "url": f"https://www.youtube.com/watch?v={v['id']}", "platform": "youtube"})
                with open(MANIFEST, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            elif rec.get("align_status") == "pass":
                done.add(v["id"])
                DONE_F.write_text("\n".join(done))
        time.sleep(5)
    log(f"[SERVER YT DONE] processed={n}")

if __name__ == "__main__":
    main()
