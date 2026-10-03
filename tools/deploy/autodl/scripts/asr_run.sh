#!/usr/bin/env bash
# T-A: 中文解说 ASR (tmux 会话 asr 内跑)
# 输入: $BASE/data/cctv_dal_hou.mp4  输出: $BASE/logs/asr_status.json + 转写 jsonl/md
set -euo pipefail
BASE=${BASE:-/root/autodl-tmp}
mkdir -p $BASE/logs

$BASE/venv_asr/bin/python - << 'EOF'
import json, time, os
from pathlib import Path
BASE = Path(os.environ.get("BASE", "/root/autodl-tmp"))
video = BASE / "data" / "cctv_dal_hou.mp4"
out = BASE / "datasets" / "pairs" / "cctv_dal_hou_asr.jsonl"
status = BASE / "logs" / "asr_status.json"

def beat(**kw):
    status.write_text(json.dumps({"track": "asr", "ts": time.time(), **kw}, ensure_ascii=False))

from faster_whisper import WhisperModel
model = WhisperModel("medium", device="cuda", compute_type="float16")
segments, info = model.transcribe(str(video), language="zh", vad_filter=True, beam_size=5)
beat(stage="transcribing", dur=round(info.duration, 1))
n = 0
with out.open("w", encoding="utf-8") as w:
    for seg in segments:
        w.write(json.dumps({"start": round(seg.start, 2), "end": round(seg.end, 2),
                            "text": seg.text.strip()}, ensure_ascii=False) + "\n")
        n += 1
        if n % 50 == 0:
            beat(stage="transcribing", done=n, t=round(seg.end, 1))
beat(stage="done", segments=n, out=str(out))
print("ASR DONE:", out, n, "segments")
EOF
