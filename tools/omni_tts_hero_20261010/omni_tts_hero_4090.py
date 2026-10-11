# -*- coding: utf-8 -*-
"""Qwen2.5-Omni-7B 情感化解说 TTS 渲染 — 4090(westb:24485) 本地执行版。

与 SageMaker 版同构(tts_render.py);差异:
  - 基座 = /root/autodl-tmp/models/Qwen2.5-Omni-7B(本机已存)
  - bf16 + device_map=auto(15.4G 空闲显存装不下 22G, 溢出层自动落 453G RAM)
  - OOM 时自动降级 4bit nf4(本机 omni_say.py 同款已验证)
  - flash-attn 可经 PYTHONPATH 隔离目录注入, 不污染 yolo env; 不可用则 sdpa
  - 队友 GPU 锁纪律: flock runs/gpu_training.lock(渲染全程持锁, 防训练并发互撞)
用法: python omni_tts_hero_4090.py <script_json> <out_dir>
"""
import fcntl
import json
import sys
import time
import traceback
import wave
from pathlib import Path

MODEL = "/root/autodl-tmp/models/Qwen2.5-Omni-7B"
LOCK = "/root/autodl-tmp/nba/runs/gpu_training.lock"
SR = 24000


def log(msg, **kw):
    print(json.dumps({"stage": "omni_tts_4090", "msg": msg, **kw}, ensure_ascii=False), flush=True)


def write_wav(path: Path, audio, sr=SR):
    import numpy as np

    x = audio.detach().cpu().numpy() if hasattr(audio, "detach") else audio
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def load_model():
    import torch
    from transformers import Qwen2_5OmniForConditionalGeneration

    common = dict(device_map="auto", low_cpu_mem_usage=True)
    attn = "flash_attention_2"
    try:
        import flash_attn  # noqa: F401
    except ImportError:
        attn = "sdpa"
    try:
        model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
            MODEL, torch_dtype=torch.bfloat16, attn_implementation=attn, **common)
        return model, attn, "bf16"
    except Exception as e:
        log("bf16_load_failed_try_4bit", err=repr(e)[:300])
    from transformers import BitsAndBytesConfig

    q4 = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16,
                            bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True)
    attn2 = "sdpa"
    try:
        import flash_attn  # noqa: F401
        attn2 = "flash_attention_2"
    except ImportError:
        pass
    model = Qwen2_5OmniForConditionalGeneration.from_pretrained(
        MODEL, quantization_config=q4, attn_implementation=attn2, **common)
    return model, attn2, "4bit_nf4"


def main():
    script_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    script = json.loads(script_path.read_text(encoding="utf-8"))

    lock_fh = open(LOCK, "w")
    log("acquiring gpu lock", lock=LOCK)
    t_lock = time.time()
    fcntl.flock(lock_fh, fcntl.LOCK_EX)
    log("gpu lock acquired", waited_s=round(time.time() - t_lock, 1))

    try:
        import numpy as np
        import torch
        import transformers
        from transformers import Qwen2_5OmniForConditionalGeneration, Qwen2_5OmniProcessor

        log("env", torch=torch.__version__, transformers=transformers.__version__)
        model, attn, prec = load_model()
        model.eval()
        processor = Qwen2_5OmniProcessor.from_pretrained(MODEL)
        log("model_loaded", attn=attn, precision=prec)

        sys_base = script["system_base"]
        style_base = script["style_base"]
        default_speaker = script.get("speaker_default", "Ethan")
        report = {"schema": "omni_tts_render/v1", "attn": attn, "precision": prec, "segments": []}

        for i, seg in enumerate(script["segments"]):
            t0 = time.time()
            sid = seg["id"]
            wav_path = out_dir / f"{sid}.wav"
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
                dur = float(np.asarray(audio).shape[-1]) / SR
                entry.update({"wav": wav_path.name, "dur": round(dur, 3),
                              "slot": round(seg["end"] - seg["start"], 3), "ok": True,
                              "gen_s": round(time.time() - t0, 1)})
                log("seg_done", **entry)
            except Exception as e:
                slot = max(0.5, seg["end"] - seg["start"])
                write_wav(wav_path, [0.0] * int(SR * slot))
                entry.update({"wav": wav_path.name, "ok": False, "error": repr(e)[:400],
                              "placeholder_silence": True})
                log("seg_failed", **entry)
            report["segments"].append(entry)

        (out_dir / "render_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        n_ok = sum(1 for r in report["segments"] if r.get("ok"))
        log("all_done", ok=f"{n_ok}/{len(report['segments'])}")
    finally:
        fcntl.flock(lock_fh, fcntl.LOCK_UN)
        lock_fh.close()
        log("gpu lock released")


if __name__ == "__main__":
    main()
