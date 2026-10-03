# -*- coding: utf-8 -*-
"""本地补齐英文解说转写: 8 场缺 yt_<id>.md 的 mp4 → faster-whisper medium(en)
输出与既有 yt_commentary 格式一致(带 frontmatter + [HH:MM:SS] 行)。断点续跑。
"""
import json, os, pathlib, subprocess, sys, time

VID = pathlib.Path(r"D:\Desktop\NBA AWS\videos\commentary_2526_en")
YT = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\processed\yt_commentary")
DONE = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\logs\yt_asr_done.json")

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", str(pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\models\hf")))


def fmt(sec):
    h, m, s = int(sec // 3600), int(sec % 3600 // 60), int(sec % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def main():
    done = json.loads(DONE.read_text()) if DONE.exists() else {}
    todo = []
    for mp4 in sorted(VID.glob("*.mp4")):
        vid = mp4.stem
        if YT.joinpath(f"yt_{vid}.md").exists() or done.get(vid):
            continue
        todo.append(mp4)
    print(f"todo={len(todo)}")
    if not todo:
        return
    from faster_whisper import WhisperModel
    model = WhisperModel("medium", device="cuda", compute_type="float16")
    for mp4 in todo:
        vid = mp4.stem
        t0 = time.time()
        try:
            # 16k mono 预抽(HEVC/杂编码兼容)
            wav = VID / f"{vid}_16k.wav"
            if not wav.exists():
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp4),
                                "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True, timeout=1800)
            segs, info = model.transcribe(str(wav), language="en", vad_filter=True, beam_size=5)
            lines = [f"[{fmt(s.start)}] {s.text.strip()}" for s in segs]
            dur = fmt(info.duration)
            title = vid  # 标题留 vid(后续可从 manifest 补)
            YT.joinpath(f"yt_{vid}.md").write_text(
                "---\ndomain: D_commentary_en\n"
                f"source: YouTube 整场转播本地faster-whisper转写(medium,en)\n"
                f"url: https://www.youtube.com/watch?v={vid}\n"
                "license: 内部研究引用\n"
                f"title: {title}\n---\n\n# {title}\n\n"
                f"- YouTube: https://www.youtube.com/watch?v={vid}\n"
                f"- 时长: {dur} | 转写行: {len(lines)} (faster-whisper medium)\n\n"
                + "\n".join(lines) + "\n", encoding="utf-8")
            done[vid] = {"lines": len(lines), "dur": dur}
            DONE.write_text(json.dumps(done, ensure_ascii=False, indent=1))
            try:
                wav.unlink(missing_ok=True)  # 省盘
            except OSError:
                pass
            print(f"[ok] {vid} lines={len(lines)} {time.time()-t0:.0f}s")
        except Exception as e:
            print(f"[fail] {vid}: {str(e)[:120]}")
    print("ASR-EN DONE")


if __name__ == "__main__":
    main()
