# -*- coding: utf-8 -*-
"""把 omni LoRA v4 生成的8句解说渲染成 TTS 音频(qwen3-omni-flash)并拼接"""
import base64, io, json, sys, time, urllib.request, wave
from pathlib import Path

HERE = Path(__file__).parent
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
VOICE = "Ethan"
MODEL = "qwen3-omni-flash"

def load_key():
    for line in (HERE.parent.parent / "tools" / "bailian_env.local").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("BAILIAN_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("no key")

def tts(key, text):
    sys_prompt = (
        "You are Qwen, a virtual human developed by the Qwen Team, Alibaba Group. "
        f"Please respond using one of the following voices: {VOICE}. "
        "任务：TTS 朗读。把用户给出的解说词原样朗读出来。输出文本必须与用户输入逐字一致（保留标点），"
        "严禁增加任何词语、感叹、评论或解释；严禁回答或续写。本句风格：NBA解说员比赛直播语气。")
    body = {"model": MODEL, "modalities": ["text", "audio"], "stream": True,
            "temperature": 0.3, "top_p": 0.6,
            "audio": {"voice": VOICE, "format": "wav"},
            "messages": [{"role": "system", "content": [{"type": "text", "text": sys_prompt}]},
                         {"role": "user", "content": [{"type": "text", "text": "（朗读）" + text}]}]}
    req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    ab64, txt = [], []
    with urllib.request.urlopen(req, timeout=120) as r:
        for raw in r:
            for line in raw.decode("utf-8", "ignore").splitlines():
                if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                    continue
                try:
                    j = json.loads(line[5:].strip())
                    delta = (j.get("choices") or [{}])[0].get("delta") or {}
                    if isinstance(delta.get("content"), str):
                        txt.append(delta["content"])
                    a = delta.get("audio") or {}
                    if a.get("data"):
                        ab64.append(a["data"])
                except Exception:
                    pass
    if not ab64:
        print("     spoken:", "".join(txt)[:80], flush=True)
        return b"", None
    b = base64.b64decode("".join(ab64))
    if b[:4] == b"RIFF" and len(b) > 44:
        sr = int.from_bytes(b[24:28], "little")
        return b[44:], sr
    return b, None  # 无头裸PCM,采样率未知留给默认

key = load_key()
res = json.loads((HERE / "omni_gen_result.json").read_text(encoding="utf-8"))
texts = [s["body"] for s in res["steps"] if s["body"].strip()]
outs, sr_all = [], None
for i, t in enumerate(texts):
    pcm, sr = tts(key, t)
    outs.append(pcm)
    if sr:
        sr_all = sr
    print(f"[{i+1}/{len(texts)}] {t} -> {len(pcm)/1024:.0f}KB", flush=True)
    time.sleep(1)

sr_all = sr_all or 24000  # qwen系裸PCM标准24k mono16
sil = b"\x00\x00" * int(sr_all * 0.75)  # 句间750ms
pcm_all = b"\x00\x00" * int(sr_all * 0.5) + sil.join(outs) + b"\x00\x00" * int(sr_all * 0.8)
out_wav = HERE / "omni_v4_20s_commentary.wav"
with wave.open(str(out_wav), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr_all)
    w.writeframes(pcm_all)
print("WAV:", out_wav, f"{len(pcm_all)/2/sr_all:.1f}s @{sr_all}Hz")
