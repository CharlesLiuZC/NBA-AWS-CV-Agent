#!/bin/bash
# LAYA basketball fine-tune (script 04, v2 Phase P4). Run AFTER day2 GPU queue.
set -x
LP=/root/miniconda3/envs/laya/bin/python
DATA=/root/autodl-tmp/datasets
REP=/root/autodl-tmp/reports
cd /root/basketjev_repo

# 1) export train/val jsonl (silver+weak, capped per game)
$LP -m basketjev.teachers.laya_export --subset train --out $DATA/laya_ft_train.jsonl
$LP -m basketjev.teachers.laya_export --subset val --out $DATA/laya_ft_val.jsonl

# 2) locate the cached checkpoint snapshot (layout laya.load reads)
SNAP=$(ls -d /root/.cache/huggingface/hub/models--convaiinnovations--laya/snapshots/*/ 2>/dev/null | head -1)
echo "SNAP=$SNAP"
ls "$SNAP" || { echo "NO_SNAPSHOT"; exit 1; }

# 3) fine-tune (1 epoch on the capped set is enough to measure the delta)
$LP - << PY
import laya, laya.train as T, json
cfg = T.TrainConfig(epochs=1, micro_batch=32, grad_accum=4, encoder_lr=2e-5,
                    head_lr=1e-4, calib_frac=0.1)
snap = "$SNAP"
summary = T.finetune(data="$DATA/laya_ft_train.jsonl", model_dir=snap,
                     output_dir="/root/autodl-tmp/laya-basketball-v1",
                     config=cfg, device="cuda")
print(json.dumps(summary, indent=1, default=str))
PY
echo LAYA_FT_DONE

# 4) benchmark the fine-tuned model on the SAME test protocol
$LP -m basketjev.teachers.laya_zero_shot --n 800 --subset test \
  --model-dir /root/autodl-tmp/laya-basketball-v1 \
  --out $REP/laya_basket_ft.json
echo LAYA_FT_BENCH_DONE
