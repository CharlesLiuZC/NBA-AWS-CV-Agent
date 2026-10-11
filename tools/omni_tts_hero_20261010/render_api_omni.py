# -*- coding: utf-8 -*-
"""Qwen-Omni 情感化解说 TTS — DashScope 公共端点 qwen3-omni-flash 流式音频输出。

背景: AWS 账号 20:53 被主办方边界锁死 + 4090(24485) SSH 下线, 本脚本走项目已配发的
百炼通道(AGENTS.md 裁定 TTS=qwen 家族)渲染同一份解说稿(与 SageMaker/4090 版逐字一致)。
关键经验: ①音频输出必须 stream=true ②音色要写进 system 提示(官方 voices 句式)
③verbatim 纪律靠显式任务句+temperature 0.3 ④audio.data 为 base64 wav 增量块。
用法: python render_api_omni.py [voice]   # 默认 Ethan; 可选 Chelsie 做女声 A/B
"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "api_samples"
VOICE = sys.argv[1] if len(sys.argv) > 1 else "Ethan"
MODEL = "qwen3-omni-flash"
BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def load_key():
    for line in (HERE.parent.parent / "tools" / "bailian_env.local").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("BAILIAN_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("BAILIAN_API_KEY not found")


def render_segment(key, seg, voice):
    sys_prompt = (
        "You are Qwen, a virtual human developed by the Qwen Team, Alibaba Group. "
        f"Please respond using one of the following voices: {voice}. "
        "任务：TTS 朗读。把用户给出的解说词原样朗读出来。输出文本必须与用户输入逐字一致（保留标点），"
        "严禁增加任何词语、感叹、评论或解释；严禁回答或续写。"
        f"本句风格：{seg.get('style', '自然解说语气')}。")
    body = {
        "model": MODEL, "modalities": ["text", "audio"], "stream": True,
        "temperature": 0.3, "top_p": 0.6,
        "audio": {"voice": voice, "format": "wav"},
        "messages": [
            {"role": "system", "content": [{"type": "text", "text": sys_prompt}]},
            {"role": "user", "content": [{"type": "text", "text": "（朗读）" + seg["text"]}]},
        ],
    }
    req = urllib.request.Request(
        BASE + "/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    ab64, txt = [], []
    with urllib.request.urlopen(req, timeout=120) as r:
        for raw in r:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            p = line[5:].strip()
            if p == "[DONE]":
                break
            try:
                d = json.loads(p)
            except Exception:
                continue
            delta = (d.get("choices") or [{}])[0].get("delta") or {}
            if delta.get("content"):
                txt.append(delta["content"])
            a = delta.get("audio") or {}
            if a.get("data"):
                ab64.append(a["data"])
    return "".join(txt), base64.b64decode("".join(ab64)) if ab64 else b""


def main():
    script = json.loads((HERE / "entry" / "script.json").read_text(encoding="utf-8"))
    key = load_key()
    vdir = OUT / VOICE
    vdir.mkdir(parents=True, exist_ok=True)
    report = {"schema": "omni_api_tts/v1", "model": MODEL, "voice": VOICE, "segments": []}
    for seg in script["segments"]:
        t0 = time.time()
        spoken, wav = render_segment(key, seg, VOICE)
        p = vdir / f"{seg['id']}.wav"
        p.write_bytes(wav)
        entry = {"id": seg["id"], "want": seg["text"], "spoken": spoken,
                 "verbatim": spoken.strip().strip("。！？，") == seg["text"].strip().strip("。！？，"),
                 "bytes": len(wav), "slot": round(seg["end"] - seg["start"], 2),
                 "latency_s": round(time.time() - t0, 1)}
        report["segments"].append(entry)
        print(json.dumps(entry, ensure_ascii=False), flush=True)
    (vdir / "render_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    n_ok = sum(1 for r in report["segments"] if r["verbatim"] and r["bytes"] > 1000)
    print(f"DONE {n_ok}/{len(report['segments'])} verbatim+audio")


if __name__ == "__main__":
    main()
