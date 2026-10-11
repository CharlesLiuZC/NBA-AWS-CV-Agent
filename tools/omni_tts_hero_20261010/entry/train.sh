#!/bin/bash
# Qwen2.5-Omni-7B 中文解说情感化 TTS 批量渲染 — SageMaker 训练任务入口
# 通道: SM_CHANNEL_MODEL=基座(22.98GB) SM_CHANNEL_CODE=本目录(script.json/tts_render.py)
# 输出: /opt/ml/output/data/samples/*.wav + render_report.json (+ /opt/ml/model 冗余副本)
set -uo pipefail
export PYTHONUNBUFFERED=1
echo "[train.sh] start $(date -u +%FT%TZ) on $(hostname)"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
python - <<'PY'
import torch, transformers
print(f"[train.sh] torch={torch.__version__} cuda={torch.cuda.is_available()} transformers={transformers.__version__}")
PY

echo "[train.sh] installing transformers==4.52.4 (Qwen2.5-Omni support)"
pip install --no-cache-dir "transformers==4.52.4" 2>&1 | tail -2

FA_OK=0
for u in \
  "https://github.com/Dao-AILab/flash-attention/releases/download/v2.8.3/flash_attn-2.8.3+cu12torch2.6cxx11abiTRUE-cp312-cp312-linux_x86_64.whl" \
  "https://github.com/Dao-AILab/flash-attention/releases/download/v2.7.4.post1/flash_attn-2.7.4.post1+cu12torch2.6cxx11abiTRUE-cp312-cp312-linux_x86_64.whl" ; do
  echo "[train.sh] trying flash-attn wheel: $u"
  pip install --no-cache-dir "$u" > /tmp/fa_install.log 2>&1
  if python -c "import flash_attn" > /dev/null 2>&1; then
    echo "[train.sh] flash_attn installed from $u"; FA_OK=1; break
  else
    tail -3 /tmp/fa_install.log
  fi
done
[ "$FA_OK" = "1" ] || echo "[train.sh] WARN flash_attn unavailable -> tts_render.py will fall back to sdpa"

echo "[train.sh] launching tts_render.py"
python tts_render.py 2>&1 | tee /tmp/tts_render.log | tail -60
RC=${PIPESTATUS[0]}
echo "[train.sh] tts_render rc=$RC end $(date -u +%FT%TZ)"
exit $RC
