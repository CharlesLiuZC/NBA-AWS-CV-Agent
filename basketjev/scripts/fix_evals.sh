#!/bin/bash
# Post-chain eval fixer: the day2 chain's run-dir lookup raced with the
# next FT start; re-run each eval with the run id parsed from its own log.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
cd /root/basketjev_repo

eval_one() {  # name, mmap_dir, split_json
  NAME=$1; MMDIR=$2; SPLIT=$3
  RUNID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/ft_$NAME.log | tail -1 | awk '{print $2}')
  [ -z "$RUNID" ] && { echo "no RUN_DONE in ft_$NAME.log"; return; }
  CKPT=$RUNS/$RUNID/checkpoints/last.pt
  [ -f "$CKPT" ] || { echo "missing $CKPT"; return; }
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $MMDIR --split $SPLIT \
    --out $REP/eval_$NAME.json > $REP/eval_$NAME.log 2>&1
  echo "$NAME -> $RUNID"
}

eval_one shift300 $DATA/decision_v1_shift300/decision_mm_test $DATA/decision_v1_shift300/split.json
eval_one shift500 $DATA/decision_v1_shift500/decision_mm_test $DATA/decision_v1_shift500/split.json
eval_one nopretrain $DATA/decision_v1/decision_mm_test $DATA/decision_v1/split.json
eval_one novis $DATA/decision_v1/decision_mm_test $DATA/decision_v1/split.json
eval_one nograph $DATA/decision_v1/decision_mm_test $DATA/decision_v1/split.json

# onset-model transfer evals (fixed ckpt, no race)
CKPT=$RUNS/basketjev-finetune-20261008-023828/checkpoints/last.pt
for S in 300 500; do
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1_shift$S/decision_mm_test \
    --split $DATA/decision_v1_shift$S/split.json \
    --out $REP/eval_onset_model_on_shift$S.json > $REP/eval_os_$S.log 2>&1
done

# regenerate figures with everything in place
$PY -m basketjev.eval.plots > $REP/plots.log 2>&1 && echo PLOTS_OK
echo FIX_EVALS_DONE
