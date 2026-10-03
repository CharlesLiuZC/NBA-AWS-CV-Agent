#!/usr/bin/env bash
# T-C: Qwen2.5-Omni-7B 解说语音 QLoRA (tmux 会话 omni; A100-80G 或 2x4090)
# 前置: datasets/pairs/*.jsonl (事件-解说对) 构建完成 —— D1 数据构建决定 collator 细节
# 骨架版: 输入构造(text+视频关键帧+target 音频)与 collator 在 D1 数据就绪后补全
set -euo pipefail
BASE=${BASE:-/root/autodl-tmp}
STATUS=$BASE/logs/omni_status.json

( while true; do
    echo "{\"track\":\"omni\",\"ts\":$(date +%s),\"note\":\"see tmux omni + trainer_state\"}" > $STATUS
    sleep 60
  done ) & HEART=$!

$BASE/venv_omni/bin/python $BASE/train_omni_lora.py \
  --model $BASE/models/Qwen2.5-Omni-7B \
  --data $BASE/datasets/pairs/train.jsonl \
  --out $BASE/runs/omni_lora_v1 \
  --lora-r 16 --lora-alpha 32 --epochs 3 --bs 2 --accum 8 2>&1 | tee $BASE/logs/omni_train.log

kill $HEART
echo "{\"track\":\"omni\",\"ts\":$(date +%s),\"stage\":\"done\"}" > $STATUS
# train_omni_lora.py: transformers Qwen2_5OmniForConditionalGeneration + peft LoraConfig
#   target_modules: Talker/音频头线性层; bitsandbytes 4bit; 比赛日 merge 后 int4 导出
