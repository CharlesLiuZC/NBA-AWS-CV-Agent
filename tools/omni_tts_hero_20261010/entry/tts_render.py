# -*- coding: utf-8 -*-
"""Qwen2.5-Omni-7B 解说 TTS 渲染器(SageMaker 任务内运行)。

输入:
  SM_CHANNEL_MODEL  基座模型目录(config.json 所在层, 兼容一层子目录)
  SM_CHANNEL_CODE   script.json(分段解说词+风格+时间槽)
输出:
  $SM_OUTPUT_DIR/samples/seg_XX.wav (24kHz) + render_report.json
  /opt/ml/model/ 冗余副本(SageMaker 自动打包 model.tar.gz)
纪律: 单段失败不炸整任务——写占位静音并在 report 标 error; 全程结构化日志。
"""
import json
import os
import time
import traceback
import wave
from pathlib import Path

MODEL_DIR = Path(os.environ.get("SM_CHANNEL_MODEL", "/opt/ml/input/data/model"))
CODE_DIR = Path(os.environ.get("SM_CHANNEL_CODE", "/opt/ml/input/data/code"))
OUT_DIR = Path(os.environ.get("SM_OUTPUT_DIR", "/opt/ml/output/data"))
SAMPLES = OUT_DIR / "samples"
SAMPLES.mkdir(parents=True, exist_ok=True)
MODEL_ART = Path("/opt/ml/model")
MODEL_ART.mkdir(parents=True, exist_ok=True)
SR = 24000


def log(msg, **kw):
    print(json.dumps({"stage": "omni_tts", "msg": msg, **kw}, ensure_ascii=False), flush=True)


def find_model_dir(base: Path) -> Path:
    cands = [base, *sorted(base.glob("*/"))]
    for c in cands:
        if (c / "config.json").exists():
            return c
    raise FileNotFoundError(f"config.json not found under {base}: {[str(c) for c in cands]}")


def write_wav(path: Path, audio_f32, sr: int = SR):
    import numpy as np

    x = audio_f32.detach().cpu().numpy() if hasattr(audio_f32, "detach") else audio_f32
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def main():
    import torch
    import transformers
    from transformers import Qwen2_5OmniForConditionalGeneration, Qwen2_5OmniProcessor

    log("env", torch=torch.__version__, transformers=transformers.__version__,
        cuda=torch.cuda.is_available())

    script = json.loads((CODE_DIR / "script.json").read_text(encoding="utf-8"))
    model_dir = find_model_dir(MODEL_DIR)
    log("model_dir", path=str(model_dir))

    attn = "flash_attention_2"
    try:
        model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
            model_dir, torch_dtype=torch.bfloat16, device_map="cuda:0",
            attn_implementation=attn, low_cpu_mem_usage=True)
    except Exception as e:
        log("fa2_load_failed_fallback_sdpa", err=repr(e)[:300])
        attn = "sdpa"
        model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
            model_dir, torch_dtype=torch.bfloat16, device_map="cuda:0",
            attn_implementation=attn, low_cpu_mem_usage=True)
    model.eval()
    processor = Qwen2_5OmniProcessor.from_pretrained(model_dir)
    log("model_loaded", attn=attn)

    sys_base = script["system_base"]
    style_base = script["style_base"]
    default_speaker = script.get("speaker_default", "Ethan")
    report = {"schema": "omni_tts_render/v1", "attn": attn, "segments": []}

    for i, seg in enumerate(script["segments"]):
        t0 = time.time()
        sid = seg["id"]
        wav_path = SAMPLES / f"{sid}.wav"
        entry = {"id": sid, "text": seg["text"], "speaker": seg.get("speaker", default_speaker)}
        try:
            sys_txt = f"{sys_base} {style_base} 本句风格：{seg.get('style', '自然解说语气')}。"
            conv = [
                {"role": "system", "content": [{"type": "text", "text": sys_txt}]},
                {"role": "user", "content": [{"type": "text", "text": seg["text"]}]},
            ]
            text = processor.apply_chat_template(conv, add_generation_prompt=True, tokenize=False)
            inputs = processor(text=text, return_tensors="pt", padding=True)
            inputs = {k: (v.to(model.device) if hasattr(v, "to") else v) for k, v in inputs.items()}
            try:
                with torch.inference_mode():
                    _, audio = model.generate(
                        **inputs, return_audio=True, speaker=entry["speaker"],
                        do_sample=True, temperature=0.7, top_p=0.8, max_new_tokens=512)
            except Exception:
                log("sampled_gen_failed_retry_greedy", seg=sid, err=traceback.format_exc()[-300:])
                with torch.inference_mode():
                    _, audio = model.generate(
                        **inputs, return_audio=True, speaker=entry["speaker"],
                        do_sample=False, max_new_tokens=512)
            write_wav(wav_path, audio)
            import numpy as np
            dur = float(np.asarray(audio).shape[-1]) / SR
            entry.update({"wav": wav_path.name, "dur": round(dur, 3), "slot": round(seg["end"] - seg["start"], 3),
                          "ok": True, "gen_s": round(time.time() - t0, 1)})
            log("seg_done", **entry)
        except Exception as e:
            slot = max(0.5, seg["end"] - seg["start"])
            write_wav(wav_path, [0.0] * int(SR * slot))
            entry.update({"wav": wav_path.name, "ok": False, "error": repr(e)[:400],
                          "placeholder_silence": True})
            log("seg_failed", **entry)
        report["segments"].append(entry)
        import shutil
        shutil.copy2(wav_path, MODEL_ART / wav_path.name)

    (OUT_DIR / "render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (MODEL_ART / "render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    n_ok = sum(1 for r in report["segments"] if r.get("ok"))
    log("all_done", ok=f"{n_ok}/{len(report['segments'])}")
    if n_ok == 0:
        raise SystemExit("all segments failed")


if __name__ == "__main__":
    main()
