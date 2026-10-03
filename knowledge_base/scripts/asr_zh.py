# -*- coding: utf-8 -*-
"""本地中文解说视频 ASR -> processed/asr_zh/*.md
faster-whisper(medium, CUDA, VAD, zh) + ffmpeg 16k mono; 断点续跑(logs/asr_zh_done.json)。
优先级: CCTV全场 -> official_nba_cn -> B站切片。HF 经 hf-mirror 下模型。
"""
import os, sys, json, time, pathlib, subprocess
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from common import ROOT, log, save_md

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(ROOT / "models" / "hf"))
KBASE = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base")
VID = pathlib.Path(r"D:\Desktop\NBA AWS\videos")
OUT_D = "asr_zh"
DONE_F = KBASE / "logs" / "asr_zh_done.json"
TMP = KBASE / "logs" / "asr_tmp"
MODEL = "medium"  # 4070: medium ~6x realtime

def targets():
    t = []
    cctv = VID / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"
    if cctv.exists():
        t.append((cctv, "cctv_full_0022500491", "CCTV/腾讯体育转播 全场 3h15m(DAL 110-104 HOU)"))
    off = VID / "official_nba_cn"
    if off.exists():
        for p in sorted(off.glob("*.mp4")):
            gid = p.name.split("_")[0]
            t.append((p, f"nbacn_{gid}_{p.stem[-30:]}", f"官方中文 {p.name}"))
    for p in sorted(VID.glob("*.mp4")):
        if p.name.startswith("NBA常规赛_独行侠"):
            continue
        t.append((p, f"bili_{p.stem[:40]}", f"B站切片 {p.name}"))
    return t

def fmt(s):
    return f"{int(s//3600):02d}:{int(s%3600//60):02d}:{int(s%60):02d}"

_model = None
def get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        try:
            _model = WhisperModel(MODEL, device="cuda", compute_type="float16", local_files_only=True)
        except Exception:
            _model = WhisperModel(MODEL, device="cuda", compute_type="float16")
    return _model

def asr_one(video, key, desc, model):
    TMP.mkdir(parents=True, exist_ok=True)
    wav = TMP / f"{key[:50]}.wav"
    if not wav.exists():
        log(f"[extract] {video.name}")
        r = subprocess.run(["ffmpeg", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                            "-threads", "4", str(wav)], capture_output=True)
        if r.returncode != 0 or not wav.exists():
            log(f"[ffmpeg fail] {video.name}: {r.stderr[-150:]}")
            return None
    m = get_model()
    # 长音频分片(10min, 1s overlap), 避免整段进内存
    import wave
    with wave.open(str(wav), "rb") as w:
        total_s = w.getnframes() / w.getframerate()
    CHUNK = 600
    lines = []
    n_chunks = max(1, int(total_s // CHUNK) + (1 if total_s % CHUNK else 0))
    log(f"[asr] {key[:44]} total={total_s/60:.0f}min chunks={n_chunks}")
    for ci in range(n_chunks):
        off = ci * CHUNK
        seg_out = TMP / f"seg_{ci:03d}.wav"
        subprocess.run(["ffmpeg", "-y", "-ss", str(max(0, off - (1 if ci else 0))), "-t", str(CHUNK + 2),
                        "-i", str(wav), "-ac", "1", "-ar", "16000", str(seg_out)], capture_output=True)
        segs, _ = m.transcribe(str(seg_out), language="zh", vad_filter=True,
                               vad_parameters={"min_silence_duration_ms": 500},
                               beam_size=5,
                               initial_prompt="以下是NBA篮球比赛的普通话中文解说，涉及球队如火箭、雷霆、湖人，球员如杜兰特、库里、申京，以及挡拆、快攻、三分等战术术语。")
        for s in segs:
            t0 = max(0, off - (1 if ci else 0)) + s.start
            txt = s.text.strip()
            if txt:
                lines.append((t0, t0 + (s.end - s.start), txt))
        seg_out.unlink(missing_ok=True)
        if ci % 3 == 0:
            log(f"  chunk {ci+1}/{n_chunks}")
    if len(lines) < 20:
        log(f"[thin] {video.name} {len(lines)} segs")
        return None
    body = [f"# {desc}", "", f"- 源视频: {video.name}",
            f"- ASR: faster-whisper {model}/CUDA, 时长 {fmt(total_s)}, {n_chunks} 片段", "",
            "## 转写（时间戳对齐）", ""]
    body += [f"[{fmt(a)}-{fmt(b)}] {t}" for a, b, t in lines]
    p = save_md(OUT_D, key,
                {"domain": "D_commentary_zh", "source": f"本地视频 ASR ({video.name})",
                 "url": f"file://{video}", "license": "自有语料/内部研究",
                 "title": f"中文解说转写 {video.stem[:50]}"}, "\n".join(body))
    log(f"[ok] {video.name} segs={len(lines)} -> {p.name[:40]}")
    return {"segs": len(lines), "hours": round(total_s / 3600, 2)}

def main():
    done = json.loads(DONE_F.read_text(encoding="utf-8")) if DONE_F.exists() else {}
    jobs = [(v, k, d) for v, k, d in targets() if k not in done]
    log(f"todo={len(jobs)} done={len(done)}")
    tot_h = sum(d.get("hours", 0) for d in done.values())
    for v, k, d in jobs:
        try:
            r = asr_one(v, k, d, MODEL)
        except Exception as e:
            log(f"[FAIL] {v.name}: {repr(e)[:120]}")
            continue
        if r:
            done[k] = {"file": v.name, **r}
            tot_h += r["hours"]
            DONE_F.write_text(json.dumps(done, ensure_ascii=False), encoding="utf-8")
            log(f"[total] {tot_h:.1f}h transcribed")
    log(f"[DONE] asr_zh files={len(done)} total={tot_h:.1f}h")

if __name__ == "__main__":
    main()
