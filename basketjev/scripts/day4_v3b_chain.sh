#!/bin/bash
# V3-B chain (user order 2026-10-08): smoke -> finetune with court edges ->
# calibrate -> eval -> compare vs v2 -> latency -> summary -> SHUTDOWN.
# System-disk discipline: no new conda envs; all artifacts on data disk.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REP=/root/autodl-tmp/reports
PRE=$RUNS/basketjev-pretrain-20261008-014200/checkpoints/last.pt
cd /root/basketjev_repo
mkdir -p $REP

# disk gates (system + data)
SYS_FREE=$(df --output=avail -B1G / | tail -1 | tr -d ' ')
DATA_FREE=$(df --output=avail -B1G /root/autodl-tmp | tail -1 | tr -d ' ')
echo "sys_free=${SYS_FREE}G data_free=${DATA_FREE}G"
[ "$DATA_FREE" -lt 50 ] && { echo "DATA_DISK_GATE_FAIL"; exit 1; }

# 1) smoke: forward/backward + tiny overfit with court edges
$PY -m basketjev.train.finetune \
  --mmap-dir $DATA/decision_v1/decision_mm_train --mmap-val-dir $DATA/decision_v1/decision_mm_val \
  --init $PRE --out $RUNS --repo /root/basketjev_repo \
  --steps 300 --batch 64 --workers 4 --court-edges --overfit \
  > $REP/v3b_smoke.log 2>&1
grep -q "RUN_DONE" $REP/v3b_smoke.log || { echo "V3B_SMOKE_FAIL"; shutdown_chain; exit 1; }
echo V3B_SMOKE_OK

# 2) full finetune (same budget/seed as v2 comparison run)
$PY -m basketjev.train.finetune \
  --mmap-dir $DATA/decision_v1/decision_mm_train --mmap-val-dir $DATA/decision_v1/decision_mm_val \
  --init $PRE --out $RUNS --repo /root/basketjev_repo \
  --steps 6000 --batch 512 --workers 12 --court-edges \
  > $REP/v3b_ft.log 2>&1
RID=$(grep -oE "RUN_DONE basketjev-finetune-[0-9]+-[0-9]+" $REP/v3b_ft.log | tail -1 | awk '{print $2}')
CKPT=$RUNS/$RID/checkpoints/last.pt
echo "V3B_RUN $RID"

# 3) calibrate + eval on the SAME test protocol
$PY -m basketjev.train.calibrate --ckpt $CKPT \
  --mmap-val-dir $DATA/decision_v1/decision_mm_val > $REP/v3b_calib.log 2>&1
T=$(grep -o '"temperature": [0-9.]*' $RUNS/$RID/checkpoints/calibration.json 2>/dev/null | awk '{print $2}')
$PY -m basketjev.eval.evaluate --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test --split $DATA/decision_v1/split.json \
  --temperature ${T:-1.0} --out $REP/eval_v3b.json > $REP/v3b_eval.log 2>&1
echo V3B_EVAL_DONE

# 4) latency
$PY -m basketjev.eval.runtime_latency --ckpt $CKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test > $REP/v3b_latency.log 2>&1

# 5) verdict vs v2 (eval_main_v3.json is the frozen v2 baseline)
$PY - << 'PYEOF' > $REP/V3B_VERDICT.txt 2>&1
import json
v2 = json.load(open("/root/autodl-tmp/reports/eval_main_v3.json"))
v3 = json.load(open("/root/autodl-tmp/reports/eval_v3b.json"))
print(f"v2  (GAT 7-dim edges):      acc={v2['acc']:.4f}  macro_f1={v2['macro_f1']:.4f}  "
      f"tgt_top1={v2.get('target_top1')}  ece={v2['calibration']['ece_top1']}")
print(f"v3B (court 13-dim edges):   acc={v3['acc']:.4f}  macro_f1={v3['macro_f1']:.4f}  "
      f"tgt_top1={v3.get('target_top1')}  ece={v3['calibration']['ece_top1']}")
d_f1 = v3['macro_f1'] - v2['macro_f1']
d_acc = v3['acc'] - v2['acc']
print(f"delta: acc {d_acc:+.4f}  macro_f1 {d_f1:+.4f}")
verdict = "ADOPT_V3B" if (v3['macro_f1'] > v2['macro_f1'] and v3['acc'] > v2['acc']) else "KEEP_V2"
print("VERDICT:", verdict)
try:
    lat = json.load(open("/root/autodl-tmp/reports/runtime_latency.json"))
    print(f"v3B latency: p50={lat.get('p50_ms')}ms p99={lat.get('p99_ms')}ms vram={lat.get('vram_gb')}GB")
except Exception:
    pass
PYEOF
cat $REP/V3B_VERDICT.txt

# 6) summary + shutdown
sync
sleep 5
echo "V3B_CHAIN_COMPLETE -> shutdown (user-ordered)"
/usr/bin/shutdown
