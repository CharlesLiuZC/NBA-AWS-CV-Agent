#!/bin/bash
# auto_night3 — H800 过夜链修订版 (2026-10-09 01:1x, night2 Stage A 已删:
#   LAYA clean FT 已由姊妹会话完成 calib_frac=0 方案, 产物 laya-basketball-v1-clean 在盘, 勿覆盖)
#   Stage B: BasketJEV 显著性 16 连 v2/v3B x seeds 43..50 -> SEED_VARIANCE.txt (GPU ~4.8h)
#   Stage C: shift 鲁棒 mmap+热启动增训+双eval -> SHIFT_ROBUST (GPU ~0.5h)
#   尾部: SUMMARY_NIGHT3.json -> /usr/bin/shutdown; watchdog 10h
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
PRE=$RUNS/basketjev-pretrain-20261008-014200/checkpoints/last.pt
LOG=/root/autodl-tmp/logs/night2
STATUS=$LOG/night2_status.json
mkdir -p $LOG
cd /root/basketjev_repo
export PYTHONPATH=/root/basketjev_repo
status(){ printf '{"stage":"%s","line":"%s","ts":"%s"}\n' "$1" "$2" "$(date -Is)" > $STATUS; }

( sleep 36000; echo TIMEOUT > $LOG/TIMEOUT_FLAG; cp -f $STATUS $STATUS.timeout 2>/dev/null; /usr/bin/shutdown ) &
WD=$!
trap "kill $WD 2>/dev/null" EXIT

FREE=$(df --output=avail -B1G /root/autodl-tmp | tail -1 | tr -d ' ')
[ "$FREE" -lt 40 ] && { status abort disk_gate_$FREE; echo DISK_GATE_FAIL; exit 1; }

# LAYA 保护声明(不重跑不覆盖, 姊妹会话产物 00:38 在案)
[ -d /root/autodl-tmp/laya-basketball-v1-clean ] && echo LAYA_SKIP_ALREADY_DONE_BY_SIBLING_0038

# ================= Stage B: 显著性 16 连 =================
run_ft_eval() {
  NAME=$1; SEED=$2; shift 2
  $PY -m basketjev.train.finetune \
    --mmap-dir $DATA/decision_v1/decision_mm_train \
    --mmap-val-dir $DATA/decision_v1/decision_mm_val \
    --init $PRE --out $RUNS --repo /root/basketjev_repo \
    --steps 6000 --batch 512 --workers 12 --seed $SEED "$@" > $REP/ftn_$NAME.log 2>&1
  RID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/ftn_$NAME.log | tail -1 | awk '{print $2}')
  CKPT=$RUNS/$RID/checkpoints/last.pt
  if [ -z "$RID" ] || [ ! -f "$CKPT" ]; then echo "FT_FAIL $NAME"; return 1; fi
  $PY -m basketjev.train.calibrate --ckpt $CKPT \
    --mmap-val-dir $DATA/decision_v1/decision_mm_val > $REP/calibn_$NAME.log 2>&1
  T=$(grep -o '"temperature": [0-9.]*' $RUNS/$RID/checkpoints/calibration.json 2>/dev/null | awk '{print $2}')
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1/decision_mm_test --split $DATA/decision_v1/split.json \
    --temperature ${T:-1.0} --out $REP/evaln_$NAME.json > $REP/evaln_$NAME.log 2>&1
  echo "FT_OK $NAME $RID"
}

status B seeds_loop
BFAIL=0
for SEED in 43 44 45 46 47 48 49 50; do
  run_ft_eval v2_s$SEED $SEED        || BFAIL=$((BFAIL+1))
  status B v2_s${SEED}_done
  run_ft_eval v3b_s$SEED $SEED --court-edges || BFAIL=$((BFAIL+1))
  status B v3b_s${SEED}_done
done
echo "SEEDS_DONE BFAIL=$BFAIL"

status B variance
$PY /root/autodl-tmp/night2/seed_variance.py > $REP/SEED_VARIANCE.txt 2>&1
cat $REP/SEED_VARIANCE.txt
echo STAGE_B_DONE

# ================= Stage C: shift 鲁棒 =================
status C shift_mmap
for D in shift300 shift500; do
  SRC=$DATA/decision_v1_$D/decision
  SPLIT=$DATA/decision_v1_$D/split.json
  if [ -d "$SRC" ] && [ -f "$SPLIT" ]; then
    for SUB in train test; do
      [ -d $DATA/decision_v1_$D/mm_$SUB ] || $PY -m basketjev.data.mmap_convert \
        --shard-dir $SRC --out $DATA/decision_v1_$D/mm_$SUB \
        --split-json $SPLIT --subset $SUB > $LOG/mmap_$D_$SUB.log 2>&1
    done
  else
    echo "SHIFT_SKIP $D (no decision dir/split)"; ls $DATA/decision_v1_$D/ > $LOG/ls_$D.log 2>&1
  fi
done
BEST_V3B=$(grep -h RUN_DONE $REP/ftn_v3b_s43.log | tail -1 | awk '{print $2}')
if [ -n "$BEST_V3B" ] && [ -f "$RUNS/$BEST_V3B/checkpoints/last.pt" ] && [ -d $DATA/decision_v1_shift300/mm_train ]; then
  status C shift_ft
  $PY -m basketjev.train.finetune \
    --mmap-dir $DATA/decision_v1_shift300/mm_train \
    --mmap-val-dir $DATA/decision_v1/decision_mm_val \
    --init $RUNS/$BEST_V3B/checkpoints/last.pt --out $RUNS --repo /root/basketjev_repo \
    --steps 3000 --batch 512 --workers 12 --seed 43 --court-edges > $REP/ftn_shift300.log 2>&1
  RID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/ftn_shift300.log | tail -1 | awk '{print $2}')
  CKPT=$RUNS/$RID/checkpoints/last.pt
  $PY -m basketjev.train.calibrate --ckpt $CKPT \
    --mmap-val-dir $DATA/decision_v1/decision_mm_val > $REP/calibn_shift300.log 2>&1
  T=$(grep -o '"temperature": [0-9.]*' $RUNS/$RID/checkpoints/calibration.json 2>/dev/null | awk '{print $2}')
  status C shift_eval
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1_shift300/mm_test --split $DATA/decision_v1_shift300/split.json \
    --temperature ${T:-1.0} --out $REP/evaln_shift300.json > $REP/evaln_shift300.log 2>&1
  $PY -m basketjev.eval.evaluate --ckpt $CKPT \
    --mmap-dir $DATA/decision_v1_shift500/mm_test --split $DATA/decision_v1_shift500/split.json \
    --temperature ${T:-1.0} --out $REP/evaln_shift500.json > $REP/evaln_shift500.log 2>&1
  echo SHIFT_FT_OK
else
  echo SHIFT_FT_SKIP prereq
fi
echo STAGE_C_DONE

status summary writing
$PY - << 'PYEOF' > $REP/SUMMARY_NIGHT3.json 2>&1
import json, glob
def g(p):
    try: return json.load(open(p))
    except Exception: return None
out = {"laya_ft_clean": g("/root/autodl-tmp/reports/laya_basket_ft_clean.json"),
       "seed_evals": sorted(glob.glob("/root/autodl-tmp/reports/evaln_v*_s*.json")),
       "shift300": g("/root/autodl-tmp/reports/evaln_shift300.json"),
       "shift500": g("/root/autodl-tmp/reports/evaln_shift500.json"),
       "night_status": g("/root/autodl-tmp/logs/night2/night2_status.json")}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:4000])
PYEOF
cat $LOG/jevomni_probe.log 2>/dev/null | tail -3
status done shutdown
echo NIGHT3_ALL_DONE $(date -Is)
/usr/bin/shutdown
