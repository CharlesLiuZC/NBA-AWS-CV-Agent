#!/bin/bash
# Day-2 experiment chain (user order 2026-10-08 morning):
#   1) build T0-shift datasets (-0.3s / -0.5s)   2) mmaps
#   3) GPU queue: FT shift300 / shift500 / no-pretrain / no-visibility /
#      no-graph  + eval each   4) zero-shot eval of main ckpt on shifted data
#   5) Rule/MLP baselines   6) runtime latency   7) plots
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
CKPT=$RUNS/basketjev-finetune-20261008-023828/checkpoints/last.pt
PRE=$RUNS/basketjev-pretrain-20261008-014200/checkpoints/last.pt
cd /root/basketjev_repo
mkdir -p $REP

# ---------- 1) shifted datasets ----------
for S in 0.3 0.5; do
  SUF=shift$($PY -c "print(int($S*1000))")
  $PY -m basketjev.data.build_all --raw $DATA/raw --out $DATA --workers 24 \
      --shift-s $S > $REP/build_$SUF.log 2>&1
  for SUB in train val test; do
    $PY -m basketjev.data.mmap_convert \
      --shard-dir $DATA/decision_v1_$SUF/decision \
      --out $DATA/decision_v1_$SUF/decision_mm_$SUB \
      --split-json $DATA/decision_v1_$SUF/split.json --subset $SUB
  done
done
echo SHIFT_DATA_DONE

# ---------- 2) GPU finetune queue ----------
run_ft() {
  NAME=$1; MMDIR=$2; shift 2
  $PY -m basketjev.train.finetune \
    --mmap-dir $MMDIR/decision_mm_train \
    --mmap-val-dir $MMDIR/decision_mm_val \
    ${PREINIT} --out $RUNS --repo /root/basketjev_repo \
    --steps 6000 --batch 512 --workers 12 "$@" > $REP/ft_$NAME.log 2>&1
  RUN=$(ls -dt $RUNS/basketjev-finetune-* | head -1)
  $PY -m basketjev.eval.evaluate --ckpt $RUN/checkpoints/last.pt \
    --mmap-dir $MMDIR/decision_mm_test --split $MMDIR/split.json \
    --out $REP/eval_$NAME.json > $REP/eval_$NAME.log 2>&1
  echo "$NAME done: $(tail -3 $REP/eval_$NAME.log | head -1)"
}

PREINIT="--init $PRE"
run_ft shift300 $DATA/decision_v1_shift300
run_ft shift500 $DATA/decision_v1_shift500
run_ft nopretrain $DATA/decision_v1 --no-pretrain
run_ft novis $DATA/decision_v1 --no-visibility
run_ft nograph $DATA/decision_v1 --no-graph
echo FT_QUEUE_DONE

# ---------- 3) zero-shot transfer of the main (onset) model ----------
for S in 300 500; do
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1_shift$S/decision_mm_test \
    --split $DATA/decision_v1_shift$S/split.json \
    --out $REP/eval_onset_model_on_shift$S.json > $REP/eval_os_$S.log 2>&1
done

# ---------- 4) Rule/MLP baselines ----------
$PY -m basketjev.baselines.classic \
  --train-mm $DATA/decision_v1/decision_mm_train \
  --test-mm $DATA/decision_v1/decision_mm_test \
  --split $DATA/decision_v1/split.json > $REP/baselines.log 2>&1
echo BASELINES_DONE

# ---------- 5) runtime latency ----------
$PY -m basketjev.eval.runtime_latency --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test > $REP/latency.log 2>&1
echo LATENCY_DONE

# ---------- 6) plots ----------
$PY -m basketjev.eval.plots > $REP/plots.log 2>&1
echo PLOTS_DONE
echo DAY2_CHAIN_DONE
