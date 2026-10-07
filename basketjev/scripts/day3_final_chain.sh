#!/bin/bash
# Day-3 final chain: wait rebuild -> main-horizon retrain (clean actor
# semantics + fixed targets) -> calibrate -> eval -> MLP -> latency ->
# LAYA export+FT+benchmark -> figures.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
LP=/root/miniconda3/envs/laya/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
PRE=$RUNS/basketjev-pretrain-20261008-014200/checkpoints/last.pt
cd /root/basketjev_repo

while ! grep -q REBUILD_MAIN_DONE /root/autodl-tmp/logs/rebuild_main.log 2>/dev/null; do
  sleep 60
done
echo REBUILD_CONFIRMED

# 1) main-horizon finetune on clean data
$PY -m basketjev.train.finetune \
  --mmap-dir $DATA/decision_v1/decision_mm_train --mmap-val-dir $DATA/decision_v1/decision_mm_val \
  --init $PRE --out $RUNS --repo /root/basketjev_repo \
  --steps 6000 --batch 512 --workers 12 > $REP/ft3_main.log 2>&1
RID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/ft3_main.log | tail -1 | awk '{print $2}')
CKPT=$RUNS/$RID/checkpoints/last.pt
echo "MAIN_V3 $RID"
$PY -m basketjev.train.calibrate --ckpt $CKPT \
  --mmap-val-dir $DATA/decision_v1/decision_mm_val > $REP/calib3.log 2>&1
T=$(grep -o '"temperature": [0-9.]*' $RID/../$RID/checkpoints/../calibration.json 2>/dev/null | awk '{print $2}')
[ -z "$T" ] && T=$(grep -o '"temperature": [0-9.]*' $RUNS/$RID/checkpoints/calibration.json | awk '{print $2}')
$PY -m basketjev.eval.evaluate --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test --split $DATA/decision_v1/split.json \
  --temperature ${T:-1.0} --out $REP/eval_main_v3.json > $REP/eval3_main.log 2>&1
echo MAIN_V3_EVAL_DONE

# 2) MLP + rule on clean data
$PY -m basketjev.baselines.classic \
  --train-mm $DATA/decision_v1/decision_mm_train --test-mm $DATA/decision_v1/decision_mm_test \
  --split $DATA/decision_v1/split.json > $REP/baselines.log 2>&1

# 3) runtime latency on final ckpt
$PY -m basketjev.eval.runtime_latency --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test > $REP/latency.log 2>&1

# 4) LAYA export + finetune + benchmark (same clean split)
PYTHONPATH=/root/basketjev_repo $LP -m basketjev.teachers.laya_export \
  --subset train --cap 150 --out $DATA/laya_ft_train.jsonl > $REP/laya_export.log 2>&1
SNAP=$(ls -d /root/.cache/huggingface/hub/models--convaiinnovations--laya/snapshots/*/typed-decisions | head -1)
$LP - << PY
import laya.train as T, json
cfg = T.TrainConfig(epochs=1, micro_batch=32, grad_accum=4, encoder_lr=2e-5, head_lr=1e-4, calib_frac=0.1)
s = T.finetune(data="$DATA/laya_ft_train.jsonl", model_dir="$SNAP",
               output_dir="/root/autodl-tmp/laya-basketball-v1", config=cfg, device="cuda")
print("FT_SUMMARY", json.dumps(s, default=str))
PY
PYTHONPATH=/root/basketjev_repo $LP -m basketjev.teachers.laya_zero_shot --n 800 --subset test \
  --model-dir /root/autodl-tmp/laya-basketball-v1 \
  --out $REP/laya_basket_ft.json > $REP/laya_ft_bench.log 2>&1
echo LAYA_DONE

# 5) figures
$PY -m basketjev.eval.plots > $REP/plots5.log 2>&1 && echo PLOTS_OK
echo DAY3_DONE
