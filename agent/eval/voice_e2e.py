# -*- coding: utf-8 -*-
"""语音链端到端验收：真实比赛事件总线 → v2人格解说 → Polly 合成 → 字幕/时长核对 → 成片。

链路（解说语音三级降级的①②级真跑实证；字幕保底③同步落盘）：
  commentate(style, stance) → PollyFallback.synth(每条, rate 走 SSML) → ffprobe 时长
  → CaptionSink captions.json → ffmpeg 成片（原声压低 + TTS 按 t 对位混音 + ASS 字幕烧录）

用法（cwd=agent/，需 Polly 可用凭据——实测 AWS_PROFILE=nba 可用、Team41 SSO 拒绝 Polly；
模型侧避开思考型 deepseek-flash 的空 content 坑，显式 DEEPSEEK_MODEL=deepseek-chat）：
  DEEPSEEK_MODEL=deepseek-chat AWS_PROFILE=nba python -m eval.voice_e2e \
      [--style passionate.zh] [--stance HOU] [--no-clip] [--bus eval/fixtures/plays_0362da728ad6_real.json]

产物：eval/voice_e2e/<run_id>/ narration.json captions.json durations.json tts_XX.mp3 [clip.mp4 clip.ass]
"""
import argparse
import json
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VIDEO = HERE.parent.parent / "videos" / "NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4"


def ffprobe_dur(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=noprint_wrappers=1:nokey=1", str(p)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def build_ass(lines, t0: float) -> str:
    header = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
        "BackColour, Bold, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Def,Microsoft YaHei,22,&H00FFFFFF,&H00101010,&H80000000,-1,2,1,2,40,40,26,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Text\n")

    def ts(sec: float) -> str:
        h = int(sec // 3600)
        m = int(sec % 3600 // 60)
        s = sec % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    evs = []
    for i, l in enumerate(lines):
        start = max(l.get("start_t", l["t"]) - t0, 0.0)  # 调度起点(排队后), 原t保留回链
        end = start + l["dur_s"] + 0.4
        if i + 1 < len(lines):
            end = min(end, max(lines[i + 1].get("start_t", lines[i + 1]["t"]) - t0, start + 1.0))
        end = max(end, start + 1.0)
        evs.append(f"Dialogue: 0,{ts(start)},{ts(end)},Def,{l['text']}")
    return header + "\n".join(evs) + "\n"


def render_clip(run_dir: Path, lines, t0: float, span: float):
    """切源片段(从 t0 起 span 秒)，TTS 按 (t-t0) 对位混音，ASS 字幕烧录，720p。"""
    ass = run_dir / "clip.ass"
    ass.write_text(build_ass(lines, t0), encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-ss", f"{t0:.3f}", "-t", f"{span:.3f}", "-i", str(VIDEO)]
    for l in lines:
        cmd += ["-i", l["mp3"]]
    n = len(lines)
    fc = [(f"[0:a]volume=0.25,aformat=sample_fmts=fltp:sample_rates=44100:"
           f"channel_layouts=stereo[bg]")]
    mix_labels = "[bg]"
    for i, l in enumerate(lines):
        ms = int(max(l.get("start_t", l["t"]) - t0, 0.0) * 1000)  # 排队后的调度起点
        fc.append(f"[{i+1}:a]aformat=sample_fmts=fltp:sample_rates=44100:"
                  f"channel_layouts=stereo,adelay={ms}:all=1,volume=1.7[a{i}]")
        mix_labels += f"[a{i}]"
    fc.append(f"{mix_labels}amix=inputs={n+1}:duration=first:normalize=0[aout]")
    fc.append("[0:v]scale=1280:-2,subtitles=clip.ass[vout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "23", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "128k", "clip.mp4"]
    subprocess.run(cmd, cwd=run_dir, check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", default="passionate.zh")
    ap.add_argument("--stance", default="HOU")
    ap.add_argument("--no-clip", action="store_true")
    ap.add_argument("--bus", default="eval/fixtures/plays_0362da728ad6_real.json")
    args = ap.parse_args()

    from commentator.agent import commentate
    from commentator.hero.duration import serialize_by_budget
    from commentator.voice.caption import CaptionSink
    from commentator.voice.tts_fallback import PollyFallback

    bus = json.loads((HERE.parent / args.bus).resolve().read_text(encoding="utf-8"))
    out = commentate(bus, style=args.style, stance=args.stance)
    narration = out["narration"]
    assert narration, f"解说为空: raw={out['raw'][:200]}"

    run_id = time.strftime("%Y%m%d-%H%M%S")
    run_dir = HERE / "voice_e2e" / f"run-{run_id}-{args.stance or 'nostance'}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "narration.json").write_text(
        json.dumps({"style": args.style, "stance": args.stance, "bus": args.bus,
                    "gate_blocked": out.get("gate_blocked", 0),
                    "narration": narration}, ensure_ascii=False, indent=1), encoding="utf-8")

    # 密集段预算①: 字率估时 → 窗口裁句(合成前); ②: 合成实测 → 排队调度(消灭叠音)
    sched = serialize_by_budget(narration)
    n_trimmed = sum(1 for s in sched if s.get("trimmed"))
    pf = PollyFallback(args.style)
    sink = CaptionSink()
    lines = []
    for i, n in enumerate(sched):
        mp3 = run_dir / f"tts_{i:02d}.mp3"
        mp3.write_bytes(pf.synth(n["text"]))
        d = ffprobe_dur(mp3)
        lines.append({"t": n["t"], "text": n["text"], "trimmed": bool(n.get("trimmed")),
                      "dur_s": round(d, 2), "mp3": mp3.name})
        sink.push(n["t"], n["text"])
        print(f"[tts {i:02d}] t={n['t']:.1f}s dur={d:.2f}s{' [裁]' if n.get('trimmed') else ''} {n['text'][:24]}")
    final = serialize_by_budget(lines, durs=[l["dur_s"] for l in lines], trim=False)
    overlap = sum(1 for i in range(len(final) - 1)
                  if final[i]["start_t"] + final[i]["dur_s"] > final[i + 1]["start_t"] + 1e-6)
    print(f"[budget] 裁句 {n_trimmed} 条; 实测排队后叠音对数={overlap}(应为0)")
    sink.dump(run_dir / "captions.json")
    (run_dir / "durations.json").write_text(
        json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = final

    if not args.no_clip:
        if not VIDEO.exists():
            print(f"[clip] 源视频不存在，跳过: {VIDEO}")
            return
        t0 = min(l.get("start_t", l["t"]) for l in lines) - 3.0
        span = max(l.get("start_t", l["t"]) + l["dur_s"] for l in lines) - t0 + 2.0
        render_clip(run_dir, lines, t0, span)
        clip = run_dir / "clip.mp4"
        print(f"[clip] {clip.name} dur={ffprobe_dur(clip):.1f}s size={clip.stat().st_size/1e6:.1f}MB")


if __name__ == "__main__":
    main()
