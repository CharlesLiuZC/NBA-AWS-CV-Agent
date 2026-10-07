#!/bin/bash
# Day-2b: fix the pass-target off-by-one in existing mmaps in place, then
# retrain shift300/500, re-eval everything target-related, retrain MLP,
# regenerate figures.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
PRE=$RUNS/basketjev-pretrain-20261008-014200/checkpoints/last.pt
cd /root/basketjev_repo

# 1) in-place fix: y_target stored slots-index (1..9) -> other-slot (0..8)
for MM in decision_v1/decision_mm_train decision_v1/decision_mm_val \
          decision_v1/decision_mm_test \
          decision_v1_shift300/decision_mm_train decision_v1_shift300/decision_mm_val \
          decision_v1_shift300/decision_mm_test \
          decision_v1_shift500/decision_mm_train decision_v1_shift500/decision_mm_val \
          decision_v1_shift500/decision_mm_test; do
  $PY - << PY
import numpy as np
p = "$DATA/$MM/y_target.npy"
yt = np.load(p, mmap_mode="r+")
fix = (yt >= 1) & (yt <= 9)
yt[fix] = yt[fix] - 1
yt.flush()
print(p, "fixed", int(fix.sum()))
PY
done

# 2) retrain shift300/500
run_ft() {
  NAME=$1; MMDIR=$2
  $PY -m basketjev.train.finetune \
    --mmap-dir $MMDIR/decision_mm_train --mmap-val-dir $MMDIR/decision_mm_val \
    --init $PRE --out $RUNS --repo /root/basketjev_repo \
    --steps 6000 --batch 512 --workers 12 > $REP/ft2_$NAME.log 2>&1
  RUNID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/ft2_$NAME.log | tail -1 | awk '{print $2}')
  CKPT=$RUNS/$RUNID/checkpoints/last.pt
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $MMDIR/decision_mm_test --split $MMDIR/split.json \
    --out $REP/eval_$NAME.json > $REP/eval2_$NAME.log 2>&1
  echo "$NAME -> $RUNID"
}
run_ft shift300 $DATA/decision_v1_shift300
run_ft shift500 $DATA/decision_v1_shift500

# 3) re-eval the MAIN checkpoint on fixed target labels (onset + transfers)
CKPT=$RUNS/basketjev-finetune-20261008-023828/checkpoints/last.pt
$PY -m basketjev.eval.evaluate --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test --split $DATA/decision_v1/split.json \
  --temperature 1.0836 --out $REP/eval_main_fixed.json > $REP/eval2_main.log 2>&1
for S in 300 500; do
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1_shift$S/decision_mm_test \
    --split $DATA/decision_v1_shift$S/split.json \
    --out $REP/eval_onset_model_on_shift$S.json > $REP/eval2_os$S.log 2>&1
done

# 4) MLP retrain (fixed lr/steps) + rule
$PY -m basketjev.baselines.classic \
  --train-mm $DATA/decision_v1/decision_mm_train \
  --test-mm $DATA/decision_v1/decision_mm_test \
  --split $DATA/decision_v1/split.json > $REP/baselines.log 2>&1

# 5) figures
$PY -m basketjev.eval.plots > $REP/plots3.log 2>&1 && echo PLOTS_OK
echo DAY2B_DONE
