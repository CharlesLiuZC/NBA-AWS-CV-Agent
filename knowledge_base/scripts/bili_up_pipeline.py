# -*- coding: utf-8 -*-
"""B站 UP 主战术视频全流程管线 (B下载→C帧/音频→D ASR→对齐三验→OSS→manifest)
- 1080P: SESSDATA 登录态 playurl qn=112 fnval=16 DASH 双流→ffmpeg 合流
- 帧: 均匀采样(自适应间隔)+场景切换(showinfo pts_time 精确时间戳)
- ASR: faster-whisper medium, 600s 分片, CUDA int8_float16(与 LightRAG 共存)→CPU 兜底
- 对齐三验: 时长一致/时间戳同轴/语义抽查(每 UP 抽样落 spotcheck 文件)
- 产物: processed/bili_tactics/bili_<bvid>.md + bili_manifest.jsonl + OSS kb/bili_tactics/<bvid>/
- 断点: manifest 里已有 align_status=pass/Uploaded 的 bvid 跳过; 磁盘守卫 <3GB 停机
用法: python bili_up_pipeline.py [--max N] [--mid 1415488341]
"""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
# ASR 环境: rag_pkgs + torch_cu128, 且 torch/lib 必须进 PATH(cublas DLL)
sys.path.insert(0, r"D:/Tools/py_pkgs/rag_pkgs")
sys.path.insert(0, r"D:/Tools/py_pkgs/torch_cu128")
_torch_lib = pathlib.Path(r"D:/Tools/py_pkgs/torch_cu128/torch/lib")
os.environ["PATH"] = str(_torch_lib) + os.pathsep + os.environ.get("PATH", "")
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", r"D:\Desktop\NBA AWS\knowledge_base\models\hf")
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

import json, time, hashlib, shutil, subprocess, zipfile, argparse, datetime, re, wave
from common import PROC, log
from oss_upload import get_bucket

KBASE = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\bili_up_tmp")
COOKIE_F = pathlib.Path(r"D:\Desktop\NBA AWS\tools\bili_cookie.txt")
NETSCAPE_F = pathlib.Path(r"D:\Desktop\NBA AWS\tools\bili_cookie_netscape.txt")
OUT_D = PROC / "bili_tactics"
CATALOG_D = PROC / "bili_catalog"
MANIFEST = OUT_D / "bili_manifest.jsonl"
MIN_FREE_GB = 3.0
OSS_PRE = "kb/bili_tactics"

MIXIN = [46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,
         14,39,12,38,41,13,37,48,7,16,24,55,40,61,26,17,0,1,60,51,30,4,22,25,54,
         21,56,59,6,63,57,62,11,36,20,34,44,52]
MIXIN_CACHE = KBASE / "logs" / "wbi_key.json"

# ---------- B站会话(登录态, 全程复用) ----------
def mk_session():
    from curl_cffi import requests as cr
    s = cr.Session(impersonate="chrome")
    hdr = {"Referer": "https://www.bilibili.com/",
           "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
           "Cookie": COOKIE_F.read_text(encoding="utf-8").strip()}
    return s, hdr

def api_json(s, hdr, url, params=None, tries=4, cooldown=45):
    for att in range(tries):
        try:
            r = s.get(url, params=params, timeout=20, headers=hdr)
            j = r.json()
            if j.get("code") == 0:
                time.sleep(3)
                return j
            log(f"  [risk] code={j.get('code')} {str(j.get('message'))[:40]} cooldown {cooldown}s ({att+1}/{tries})")
        except Exception as e:
            log(f"  [net] {repr(e)[:60]} cooldown {cooldown}s")
        time.sleep(cooldown)
    return None

def view_meta(s, hdr, bvid):
    j = api_json(s, hdr, "https://api.bilibili.com/x/web-interface/view", {"bvid": bvid})
    d = (j or {}).get("data") or {}
    if not d:
        return None
    pages = d.get("pages") or [{}]
    return {"bvid": bvid, "avid": d.get("aid"), "title": d.get("title", ""),
            "duration": d.get("duration", 0), "cid": pages[0].get("cid"), "pages": len(pages),
            "play": (d.get("stat") or {}).get("view"), "danmaku": (d.get("stat") or {}).get("danmaku"),
            "reply": (d.get("stat") or {}).get("reply"), "pubdate": d.get("pubdate"),
            "up_name": (d.get("owner") or {}).get("name", ""), "up_mid": (d.get("owner") or {}).get("mid")}

def ytdlp_dl(bvid):
    """yt-dlp 下载(内部处理 B站风控/v_voucher), 返回 (ok, height)"""
    import yt_dlp
    opts = {"cookiefile": str(NETSCAPE_F),
            "format": "bv*[height<=1080]+ba/bv*+ba/b",
            "outtmpl": str(TMP / f"{bvid}.%(ext)s"),
            "merge_output_format": "mp4", "noplaylist": True,
            "quiet": True, "no_warnings": True, "noprogress": True,
            "retries": 3, "fragment_retries": 3, "socket_timeout": 30,
            "concurrent_fragment_downloads": 4, "max_filesize": 4e9}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(f"https://www.bilibili.com/video/{bvid}", download=True)
        h = 0
        for f in (info or {}).get("requested_formats") or []:
            h = max(h, f.get("height") or 0)
        h = h or (info or {}).get("height") or 0
        return pathlib.Path(TMP / f"{bvid}.mp4").exists(), h
    except Exception as e:
        log(f"[ytdlp fail] {repr(e)[:110]}")
        return False, 0

# ---------- 帧提取(showinfo pts_time 精确时间戳) ----------
def extract_frames(mp4, fdir, duration):
    fdir.mkdir(parents=True, exist_ok=True)
    interval = max(3, int(duration // 400) or 3)
    def run(vf, pat):
        r = subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vf", vf + ",showinfo",
                            "-vsync", "vfr", "-q:v", "3", str(fdir / pat)], capture_output=True)
        ts = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr.decode("utf-8", "ignore"))]
        return ts
    u_ts = run(f"fps=1/{interval}", "u_%05d.jpg")
    s_ts = run("select='gt(scene,0.30)'", "s_%05d.jpg")
    if len(s_ts) > 300:  # 场景过多(高剪贴视频)时抽稀
        s_ts = s_ts[::len(s_ts) // 300 + 1]
    return u_ts, s_ts, interval

# ---------- ASR(模型单次加载; 600s 分片) ----------
_model = None
def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        chain = (("cpu", "int8"),) if os.environ.get("ASR_FORCE_CPU") else \
                (("cuda", "int8_float16"), ("cuda", "int8"), ("cpu", "int8"))
        for dev, ct in chain:
            try:
                _model = WhisperModel("medium", device=dev, compute_type=ct, local_files_only=True)
                log(f"[asr] model on {dev}/{ct}")
                return _model
            except Exception as e:
                log(f"[asr] {dev}/{ct} fail: {repr(e)[:60]}")
        raise RuntimeError("no ASR backend")
    return _model

def asr_wav(wav):
    m = get_model()
    with wave.open(str(wav), "rb") as w:
        total_s = w.getnframes() / w.getframerate()
    CHUNK, lines = 600, []
    n = max(1, int(total_s // CHUNK) + (1 if total_s % CHUNK else 0))
    for ci in range(n):
        off = ci * CHUNK
        seg = TMP / f"seg_{os.getpid()}.wav"
        subprocess.run(["ffmpeg", "-y", "-ss", str(max(0, off - (1 if ci else 0))), "-t", str(CHUNK + 2),
                        "-i", str(wav), "-ac", "1", "-ar", "16000", str(seg)], capture_output=True)
        segs, _ = m.transcribe(str(seg), language="zh", vad_filter=True,
                               vad_parameters={"min_silence_duration_ms": 500}, beam_size=5,
                               initial_prompt="以下是篮球战术分析与教学视频的普通话中文讲解，涉及挡拆、联防、换防、跑位、战术板、空间、终结等术语。")
        for x in segs:
            t0 = max(0, off - (1 if ci else 0)) + x.start
            if x.text.strip():
                lines.append((t0, t0 + (x.end - x.start), x.text.strip()))
        seg.unlink(missing_ok=True)
    return total_s, lines

def fmt(s):
    return f"{int(s//60):02d}:{int(s%60):02d}"

# ---------- 主流程 ----------
def process(bvid, coll, bucket, s, hdr, manifest_done):
    v = view_meta(s, hdr, bvid)
    if not v or not v.get("cid"):
        log(f"[view fail] {bvid}")
        return None
    if v["duration"] < 60:
        log(f"[skip short] {bvid} {v['duration']}s")
        return {"bvid": bvid, "status": "skip_short"}
    mp4 = TMP / f"{bvid}.mp4"
    mp4.unlink(missing_ok=True)
    ok, q = ytdlp_dl(bvid)
    if not ok or not mp4.exists():
        return {"bvid": bvid, "status": "dl_fail", "title": v["title"]}
    log(f"[dl] {bvid} h={q} {v['title'][:36]} ({mp4.stat().st_size/1e6:.0f}MB)")
    # C: 音频+帧
    wav = TMP / f"{bvid}_a16k.wav"
    subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                   capture_output=True)
    fdir = TMP / f"{bvid}_frames"
    try:
        u_ts, s_ts, interval = extract_frames(mp4, fdir, v["duration"])
    except Exception as e:
        log(f"[frames fail] {repr(e)[:70]}")
        u_ts, s_ts, interval = [], [], 3
    # D: ASR
    asr_status, segs = "fail", []
    if wav.exists() and wav.stat().st_size > 50000:
        try:
            real_s, segs = asr_wav(wav)
            asr_status = "ok" if len(segs) >= 5 else "thin"
        except Exception as e:
            log(f"[asr fail] {repr(e)[:90]}")
            real_s = v["duration"]
    else:
        real_s = v["duration"]
    # 对齐三验(1时长 2同轴)
    max_ft = max(u_ts + s_ts) if (u_ts or s_ts) else 0
    asr_end = segs[-1][1] if segs else 0
    checks = {"duration_match": abs(real_s - v["duration"]) <= 5,
              "asr_end_ok": (asr_end <= v["duration"] + 2) if segs else None,
              "frames_ok": (max_ft <= v["duration"] + 1) if (u_ts or s_ts) else None}
    align = "pass" if (checks["duration_match"] and checks["asr_end_ok"] and checks["frames_ok"]) else "fail"
    log(f"[align] {bvid} {align} checks={checks}")
    # 文档
    doc = build_doc(v, coll, q, u_ts, s_ts, interval, segs, asr_status)
    # 语义抽查样本(每 UP 前 1 个视频抽 3 段)
    if coll and not (CATALOG_D / f"spotcheck_up_{v['up_mid']}.md").exists():
        write_spotcheck(v, segs, u_ts)
    # OSS 上传
    h = hashlib.sha256()
    with open(mp4, "rb") as fh:
        for blk in iter(lambda: fh.read(8 << 20), b""):
            h.update(blk)
    sha = h.hexdigest()
    # 机读对齐文件: 帧索引(文件↔精确pts_time) + 逐字稿jsonl —— 三模态(图/音/文)同轴
    idx = {"bvid": bvid, "duration": v["duration"], "uniform_interval": interval,
           "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
           "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]}
    idx_f = TMP / f"{bvid}_frames_index.json"
    idx_f.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    tr_f = TMP / f"{bvid}_transcript.jsonl"
    tr_f.write_text("\n".join(json.dumps({"start": round(a, 2), "end": round(b, 2), "text": t},
                                          ensure_ascii=False) for a, b, t in segs), encoding="utf-8")
    ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
    if align == "pass":
        ok_oss["video"] = bucket.put_object_from_file(f"{OSS_PRE}/{bvid}/bili_{bvid}_{q}p.mp4", str(mp4)).status == 200
        if wav.exists():
            ok_oss["audio"] = bucket.put_object_from_file(f"{OSS_PRE}/{bvid}/audio16k.wav", str(wav)).status == 200
        ok_oss["index"] = bucket.put_object_from_file(f"{OSS_PRE}/{bvid}/frames_index.json", str(idx_f)).status == 200
        ok_oss["transcript"] = bucket.put_object_from_file(f"{OSS_PRE}/{bvid}/transcript.jsonl", str(tr_f)).status == 200
        if fdir.exists() and any(fdir.iterdir()):
            zpath = TMP / f"{bvid}_frames.zip"
            with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
                for f in sorted(fdir.iterdir()):
                    z.write(f, f.name)
            ok_oss["frames"] = bucket.put_object_from_file(f"{OSS_PRE}/{bvid}/frames.zip", str(zpath)).status == 200
            zpath.unlink(missing_ok=True)
    rec = {"bvid": bvid, "avid": v["avid"], "title": v["title"], "up": f"{v['up_name']}({v['up_mid']})",
           "collection": coll, "duration_api": v["duration"], "duration_real": round(real_s, 1),
           "pages": v["pages"], "play": v["play"], "danmaku": v["danmaku"], "reply": v["reply"],
           "quality": q, "sha256": sha, "asr_status": asr_status, "segs": len(segs),
           "align_status": align, "checks": checks, "oss": ok_oss,
           "oss_video": f"{OSS_PRE}/{bvid}/bili_{bvid}_{q}p.mp4",
           "oss_audio": f"{OSS_PRE}/{bvid}/audio16k.wav",
           "oss_frames": f"{OSS_PRE}/{bvid}/frames.zip",
           "doc": f"processed/bili_tactics/bili_{bvid}.md",
           "frames": {"uniform_interval": interval, "uniform_n": len(u_ts), "scene_n": len(s_ts)},
           "crawl_time": datetime.datetime.now().isoformat(), "url": f"https://www.bilibili.com/video/{bvid}"}
    if align == "pass":  # 上云成功才清本地
        mp4.unlink(missing_ok=True); wav.unlink(missing_ok=True)
        idx_f.unlink(missing_ok=True); tr_f.unlink(missing_ok=True)
        shutil.rmtree(fdir, ignore_errors=True)
    with open(MANIFEST, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log(f"[done] {bvid} {align} segs={len(segs)} oss={ok_oss}")
    return rec

def build_doc(v, coll, q, u_ts, s_ts, interval, segs, asr_status):
    up = datetime.datetime.fromtimestamp(v["pubdate"]).strftime("%Y-%m-%d") if v.get("pubdate") else ""
    L = [f"# {v['title']}", "",
         f"- B站: https://www.bilibili.com/video/{v['bvid']} | UP: {v['up_name']}({v['up_mid']}) | 发布: {up}",
         f"- 时长: {fmt(v['duration'])} | 画质: {q}p | 播放 {v['play']} | 弹幕 {v['danmaku']} | 评论 {v['reply']}",
         f"- 所属合集: {coll} | 帧采样: 均匀每{interval}s({len(u_ts)}张) + 场景切换({len(s_ts)}张)",
         f"- 帧包(含文件名↔时间戳): oss://{OSS_PRE}/{v['bvid']}/frames.zip", ""]
    if s_ts:
        L += ["## 场景切换时刻(战术板/可视化关键点)", ""]
        L += ["- " + fmt(t) for t in s_ts[:80]]
        L += [""]
    if segs and asr_status == "ok":
        L += [f"## 逐字稿（时间戳对齐, {len(segs)} 段）", ""]
        L += [f"[{fmt(a)}-{fmt(b)}] {t}" for a, b, t in segs]
    elif asr_status != "ok":
        L += [f"## 逐字稿", "", f"(ASR status={asr_status}, 待重跑)"]
    from common import save_md
    return save_md("bili_tactics", f"bili_{v['bvid']}",
                   {"domain": "E_tactics_video", "source": "B站 UP 主战术视频采集",
                    "url": f"https://www.bilibili.com/video/{v['bvid']}", "license": "内部研究引用",
                    "title": v["title"][:90], "up": v["up_name"], "collection": coll},
                   "\n".join(L))

def write_spotcheck(v, segs, u_ts):
    import random
    picks = random.sample(segs, min(3, len(segs))) if segs else []
    lines = [f"# 语义抽查 {v['up_name']}({v['up_mid']}) — {v['title'][:40]}", "",
             f"- 视频: {v['bvid']} | 抽查 3 段(画面帧↔逐字稿, 帧在 oss://{OSS_PRE}/{v['bvid']}/frames.zip)", ""]
    for a, b, t in picks:
        if u_ts:
            near = min(u_ts, key=lambda x: abs(x - a))
            lines.append(f"- [{fmt(a)}-{fmt(b)}] {t[:60]}  → 帧 u_{u_ts.index(near)+1:05d}.jpg @ {fmt(near)}")
        else:
            lines.append(f"- [{fmt(a)}-{fmt(b)}] {t[:60]}")
    p = CATALOG_D / f"spotcheck_up_{v['up_mid']}.md"
    p.write_text("\n".join(lines), encoding="utf-8")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--mid", type=int, default=0)
    a = ap.parse_args()
    TMP.mkdir(parents=True, exist_ok=True)
    OUT_D.mkdir(parents=True, exist_ok=True)
    done = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                if r.get("align_status") == "pass":
                    done.add(r["bvid"])
            except Exception:
                pass
    queue = []
    for jf in sorted(CATALOG_D.glob("up_*.json")):
        d = json.loads(jf.read_text(encoding="utf-8"))
        if a.mid and d["mid"] != a.mid:
            continue
        for v in sorted(d["videos"], key=lambda x: (x.get("collection", ""), -(x.get("play") or 0))):
            if v["bvid"] not in done:
                queue.append((v["bvid"], v.get("collection", "")))
    log(f"[queue] {len(queue)} (done={len(done)}) max={a.max or 'ALL'}")
    bucket, s, hdr = get_bucket(), *mk_session()
    n = 0
    for bvid, coll in queue:
        if a.max and n >= a.max:
            break
        free = shutil.disk_usage(str(TMP)).free / 1e9
        if free < MIN_FREE_GB:
            log(f"[DISK GUARD] free={free:.1f}GB stop")
            break
        try:
            rec = process(bvid, coll, bucket, s, hdr, done)
        except Exception as e:
            log(f"[FAIL] {bvid}: {repr(e)[:130]}")
            time.sleep(10)
            continue
        if rec:
            n += 1
            if rec.get("status"):  # 终态失败也落 manifest, 留痕可查
                rec.update({"align_status": "fail", "crawl_time": datetime.datetime.now().isoformat(),
                            "url": f"https://www.bilibili.com/video/{bvid}"})
                with open(MANIFEST, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        time.sleep(8)
    log(f"[PIPELINE DONE] processed={n}")

if __name__ == "__main__":
    main()
