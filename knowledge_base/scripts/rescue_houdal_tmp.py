# -*- coding: utf-8 -*-
"""houdal_bili_tmp 积压件离线拯救: 已下载的 mp4/wav 补 ASR→三验→五件套上 OSS→manifest 记 pass
只新增不删除: 处理完留 <bvid>.rescued 标记, 原件全保留(删除禁令)。
噪音黑名单跳过(NBALIVE/2K/自旋翼/商业航天/XZ5058/游戏攻略)。
用法: ASR_FORCE_CPU=1 HF_YT_ASR_ROOT=<本地模型缓存> python rescue_houdal_tmp.py
"""
import os, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from bili_up_pipeline import extract_frames, mk_session, view_meta
os.environ.setdefault("ASR_SEG_DIR", r"D:\Desktop\NBA AWS\videos\houdal_bili_tmp")
from yt_asr_server import asr_wav

import json, time, shutil, subprocess, zipfile, datetime, re, wave
from common import ROOT, PROC, log, save_md
from oss_upload import get_bucket

TMP = pathlib.Path(r"D:\Desktop\NBA AWS\videos\houdal_bili_tmp")
OUT_D = PROC / "houdal_bili"
MANIFEST = OUT_D / "houdal_bili_manifest.jsonl"
OSS_PRE = "kb/houdal_bili"
NOISE = {"BV1SsfPYEEGJ", "BV1Ep411Z7zj", "BV1r7Yc6xEZ6", "BV16W4y1X7NE",
         "BV1dMHz6dEVj", "BV1MuHk6XENg", "BV1HQhE6uEYk"}

def fmt(s):
    return f"{int(s//60):02d}:{int(s%60):02d}"

def main():
    TMP.mkdir(exist_ok=True)
    b = get_bucket()
    s, hdr = mk_session()
    # 扫描候选: 有 mp4 且无 rescued 标记
    cands = []
    # 已 pass 的跳过(以 manifest 最新状态为准, 标记文件仅作提示)
    done_ok = set()
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                if r.get("align_status") == "pass":
                    done_ok.add(r.get("id") or r.get("bvid"))
            except Exception:
                pass
    for f in sorted(TMP.glob("BV*.mp4"), key=lambda x: -x.stat().st_size):
        if f.stem in NOISE or f.stem in done_ok:
            continue
        cands.append(f)
    log(f"[rescue] candidates={len(cands)}: {[f.stem for f in cands]}")
    for mp4 in cands:
        bvid = mp4.stem
        try:
            v = view_meta(s, hdr, bvid)
            if not v:
                log(f"[skip] {bvid} view fail")
                continue
            if b.object_exists(f"{OSS_PRE}/{bvid}/transcript.jsonl"):
                log(f"[skip oss] {bvid} 已在 OSS")
                (TMP / f"{bvid}.rescued").touch()
                continue
            dur = v["duration"] or 0
            wav = TMP / f"{bvid}_a16k.wav"
            if not wav.exists():
                subprocess.run(["ffmpeg", "-y", "-i", str(mp4), "-vn", "-ac", "1", "-ar", "16000",
                                str(wav)], capture_output=True)
            fdir = TMP / f"{bvid}_frames"
            if not (fdir.exists() and any(fdir.iterdir())):
                try:
                    extract_frames(mp4, fdir, dur or 600)
                except Exception as e:
                    log(f"[frames fail] {repr(e)[:60]}")
            asr_status, segs = "fail", []
            real_s = dur
            if wav.exists() and wav.stat().st_size > 50000:
                try:
                    real_s, segs = asr_wav(wav, "zh")
                    asr_status = "ok" if len(segs) >= 5 else "thin"
                except Exception as e:
                    log(f"[asr fail] {bvid}: {repr(e)[:90]}")
            # 对齐检查(用已有 index 或现算)
            idx_f = TMP / f"{bvid}_index.json"
            u_ts, s_ts, interval = [], [], 3
            if idx_f.exists():
                idx = json.loads(idx_f.read_text(encoding="utf-8"))
                interval = idx.get("uniform_interval", 3)
                u_ts = [t for _, t in idx.get("uniform", [])]
                s_ts = [t for _, t in idx.get("scene", [])]
            else:
                try:
                    u_ts, s_ts, interval = extract_frames(mp4, fdir, dur or 600)
                    idx_f.write_text(json.dumps({"id": bvid, "duration": real_s,
                        "uniform_interval": interval,
                        "uniform": [[f"u_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(u_ts)],
                        "scene": [[f"s_{i+1:05d}.jpg", round(t, 3)] for i, t in enumerate(s_ts)]},
                        ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
            max_ft = max(u_ts + s_ts) if (u_ts or s_ts) else 0
            asr_end = segs[-1][1] if segs else 0
            checks = {"duration_match": abs(real_s - (dur or real_s)) <= 5,
                      "asr_end_ok": (asr_end <= real_s + 2) if segs else None,
                      "frames_ok": (max_ft <= real_s + 1) if (u_ts or s_ts) else None}
            align = "pass" if (checks["duration_match"] and checks["asr_end_ok"] and checks["frames_ok"]) else "fail"
            log(f"[align] {bvid} {align} segs={len(segs)} checks={checks}")
            ok_oss = {"video": False, "audio": False, "frames": False, "index": False, "transcript": False}
            tr_f = TMP / f"{bvid}_tr.jsonl"
            tr_f.write_text("\n".join(json.dumps({"start": round(x, 2), "end": round(y, 2), "text": t},
                                                  ensure_ascii=False) for x, y, t in segs), encoding="utf-8")
            if align == "pass":
                r0 = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                     "-show_entries", "stream=height", "-of", "csv=p=0", str(mp4)],
                                    capture_output=True)
                try:
                    h = int(r0.stdout.decode().strip() or 1080)
                except Exception:
                    h = 1080
                p = f"{OSS_PRE}/{bvid}/"
                ok_oss["video"] = b.put_object_from_file(f"{p}bili_{bvid}_{h}p.mp4", str(mp4)).status == 200
                if wav.exists():
                    ok_oss["audio"] = b.put_object_from_file(f"{p}audio16k.wav", str(wav)).status == 200
                if fdir.exists() and any(fdir.iterdir()):
                    zp = TMP / f"{bvid}_frames.zip"
                    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
                        for f in sorted(fdir.iterdir()):
                            z.write(f, f.name)
                    ok_oss["frames"] = b.put_object_from_file(f"{p}frames.zip", str(zp)).status == 200
                    # zip 副本删除属"自产临时件", 原件保留
                ok_oss["index"] = b.put_object_from_file(f"{p}frames_index.json", str(idx_f)).status == 200
                ok_oss["transcript"] = b.put_object_from_file(f"{p}transcript.jsonl", str(tr_f)).status == 200
                save_md("houdal_bili", f"houdal_{bvid}",
                        {"domain": "E_houdal_video", "source": "B站 火箭vs独行侠专项(离线拯救)",
                         "url": f"https://www.bilibili.com/video/{bvid}", "license": "内部研究引用",
                         "title": v["title"][:90], "uploader": v.get("up_name", "")},
                        f"# {v['title']}\n\n- 链接: https://www.bilibili.com/video/{bvid} | UP: {v.get('up_name','')}"
                        f"\n- 时长: {fmt(real_s)} | 帧采样: 每{interval}s({len(u_ts)})+场景({len(s_ts)})"
                        f"\n- 五件套: oss://{OSS_PRE}/{bvid}/\n\n## 逐字稿\n\n" +
                        "\n".join(f"[{fmt(a)}-{fmt(x)}] {t}" for a, x, t in segs))
            rec = {"id": bvid, "platform": "bilibili", "line": "houdal_rescue", "title": v["title"],
                   "uploader": v.get("up_name", ""), "duration": round(real_s, 1),
                   "asr_status": asr_status, "segs": len(segs), "align_status": align,
                   "checks": checks, "oss": ok_oss, "oss_dir": f"oss://nba-aws/{OSS_PRE}/{bvid}/",
                   "crawl_time": datetime.datetime.now().isoformat(),
                   "url": f"https://www.bilibili.com/video/{bvid}"}
            with open(MANIFEST, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            (TMP / f"{bvid}.rescued").touch()
            log(f"[done] {bvid} {align} oss={ok_oss}")
        except Exception as e:
            log(f"[FAIL] {bvid}: {repr(e)[:130]}")
        time.sleep(3)
    log("[RESCUE DONE]")

if __name__ == "__main__":
    main()
