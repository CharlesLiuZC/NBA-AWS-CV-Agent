#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 SageMaker 产出的分段 TTS wav 回填到 v2 视频时间轴 → match_final_narrated_v3.mp4。

流程:
  1. 读 script.json 的槽位(start/end) + samples/*.wav
  2. 能量法掐头去尾静音; 超槽位者 atempo 压缩(上限 1.32)适配原槽
  3. 11 段按原起点叠上时间轴, loudnorm 归一(-16 LUFS / 峰值≤-1.5dB)
  4. 与 v2 视频流(-c:v copy 不重编码)合成 v3
用法: python mux_v3.py <samples_dir> <script.json> <src_video> <out_mp4>
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"cmd failed: {' '.join(cmd)}\n{r.stderr[-800:]}")
    return r


def wav_dur(p):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "csv=p=0", str(p)])
    return float(r.stdout.strip())


def trim_silence(src, dst, keep_head=0.06, keep_tail=0.10):
    """能量法掐头去尾(silenceremove), 保留少量气口防爆音。"""
    vf = (f"silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:"
          f"start_silence={keep_head},"
          f"areverse,silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:"
          f"start_silence={keep_tail},areverse")
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", vf, "-ar", "24000", "-ac", "1", str(dst)])
    return wav_dur(dst)


def main():
    samples_dir = Path(sys.argv[1])
    script_path = Path(sys.argv[2])
    src_video = Path(sys.argv[3])
    out_mp4 = Path(sys.argv[4])

    script = json.loads(script_path.read_text(encoding="utf-8"))
    segs = script["segments"]
    total = segs[-1]["end"]
    tmp = Path(tempfile.mkdtemp(prefix="omni_tts_mux_"))

    inputs = []  # (start, processed_wav)
    for i, seg in enumerate(segs):
        raw = samples_dir / f"{seg['id']}.wav"
        if not raw.exists():
            raise FileNotFoundError(raw)
        trimmed = tmp / f"{seg['id']}_t.wav"
        dur = trim_silence(raw, trimmed)
        slot = seg["end"] - seg["start"]
        fit = trimmed
        if dur > slot + 0.03:
            tempo = min(1.32, dur / (slot - 0.02))
            fit = tmp / f"{seg['id']}_f.wav"
            sh(["ffmpeg", "-y", "-v", "error", "-i", str(trimmed),
                "-af", f"atempo={tempo:.4f}", str(fit)])
            print(f"[mux] {seg['id']} dur={dur:.2f}s slot={slot:.2f}s atempo={tempo:.3f}")
        else:
            print(f"[mux] {seg['id']} dur={dur:.2f}s slot={slot:.2f}s fits")
        inputs.append((seg["start"], fit))

    # 时间轴叠加: 每段 adelay 到原起点, amix 合成
    fc_parts, mix_labels = [], []
    for i, (start, wav) in enumerate(inputs):
        delay_ms = int(round(start * 1000))
        fc_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[a{i}]")
        mix_labels.append(f"[a{i}]")
    fc = (";".join(fc_parts) + ";" + "".join(mix_labels) +
          f"amix=inputs={len(inputs)}:normalize=0:duration=longest,"
          "loudnorm=I=-16:TP=-1.5:LRA=11,aformat=sample_rates=44100:channel_layouts=stereo[aout]")
    new_audio = tmp / "new_audio.wav"
    sh(["ffmpeg", "-y", "-v", "error", *[x for s, w in inputs for x in ("-i", str(w))],
        "-filter_complex", fc, "-map", "[aout]", "-t", f"{total:.3f}", str(new_audio)])

    # 视频流直拷(不重编码, 91Mbps 原样) + 新音轨
    sh(["ffmpeg", "-y", "-v", "error", "-i", str(src_video), "-i", str(new_audio),
        "-map", "0:v:0", "-c:v", "copy", "-map", "1:a:0",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        "-t", f"{total:.3f}", str(out_mp4)])
    print(f"[mux] done: {out_mp4} ({out_mp4.stat().st_size/1e6:.1f} MB)")


if __name__ == "__main__":
    main()
