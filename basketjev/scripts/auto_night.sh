#!/bin/bash
# BasketJEV unattended night chain (user order 2026-10-08 ~02:00):
#   pretrain Gate -> download top-up -> rebuild split-isolated mmaps ->
#   decision finetune (Gate + one retry) -> calibration -> test evaluation
#   -> summary report -> AUTOMATIC SHUTDOWN.
#
# Cancel anytime before shutdown:  pkill -f auto_night
# Hard cap: 10h — kills stragglers, reports whatever exists, shuts down.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets
RUNS=/root/autodl-tmp/runs
REPORTS=/root/autodl-tmp/reports
SPLIT=$DATA/decision_v1/split.json
mkdir -p $REPORTS
DEADLINE=$(( $(date +%s) + 36000 ))
STATUS_JSON=$REPORTS/auto_night_status.json
GATES=$REPORTS/gates.json

log() { echo "[$(date +%H:%M:%S)] $*" >> $REPORTS/auto_night.log; }
bump() { echo "{\"stage\":\"$1\",\"status\":\"$2\",\"ts\":\"$(date -Is)\"}" > $STATUS_JSON; }
gate() { echo "\"$1\": \"$2\"," >> $GATES; }

deadline_hit() {
  log "DEADLINE reached — killing stragglers, proceeding to next stage"
  pkill -9 -f "basketjev.trai[n]" 2>/dev/null
  pkill -9 -f "basketjev.data.build_al[l]" 2>/dev/null
  pkill -9 -f "download_sportv[u]" 2>/dev/null
  sleep 5
}

# ---------------- Stage A: wait for full pretrain + Gate ----------------
bump pretrain_wait running
echo "{" > $GATES
log "waiting for pretrain to finish"
while pgrep -f "basketjev.trai[n].pretrain" > /dev/null; do
  sleep 120
  if [ $(date +%s) -gt $DEADLINE ]; then deadline_hit; break; fi
done
sleep 10
PRUN=$(ls -dt $RUNS/basketjev-pretrain-* 2>/dev/null | head -1)
ADE=$($PY -c "
import json
rows=[json.loads(l) for l in open('$PRUN/train_log.jsonl')]
v=[r.get('final_val_traj_ade') for r in rows if r.get('final_val_traj_ade')]
print(v[-1] if v else 999)")
TRIVIAL=$($PY -c "
import json
rows=[json.loads(l) for l in open('$PRUN/train_log.jsonl')]
v=[r.get('trivial_cv_ade') for r in rows if r.get('trivial_cv_ade')]
print(v[-1] if v else 3.128)")
GATE_A=$($PY -c "print('PASS' if float('$ADE') < float('$TRIVIAL') else 'FAIL')")
gate pretrain_ade "$GATE_A (valADE=$ADE vs trivial=$TRIVIAL)"
log "GATE_A pretrain: valADE=$ADE vs trivial=$TRIVIAL -> $GATE_A"
bump pretrain_gate $GATE_A
PCKPT=$PRUN/checkpoints/last.pt

# ---------------- Stage B: download top-up + rebuild ----------------
bump download_wait running
log "waiting for download"
while pgrep -f "download_sportv[u]" > /dev/null; do
  sleep 120
  if [ $(date +%s) -gt $DEADLINE ]; then deadline_hit; break; fi
done
log "download done: $(ls $DATA/raw/*.7z | wc -l) files"
bump build running
cd /root/basketjev_repo
$PY -m basketjev.data.build_all --raw $DATA/raw --out $DATA --workers 24 \
  > $REPORTS/build_all.log 2>&1
log "build_all done"

# split-isolated memmaps: pretraining also excludes test games
$PY -m basketjev.data.mmap_convert --shard-dir $DATA/decision_v1/pretrain \
  --out $DATA/decision_v1/pretrain_mm_train --split-json $SPLIT --subset train
$PY -m basketjev.data.mmap_convert --shard-dir $DATA/decision_v1/decision \
  --out $DATA/decision_v1/decision_mm_train --split-json $SPLIT --subset train
$PY -m basketjev.data.mmap_convert --shard-dir $DATA/decision_v1/decision \
  --out $DATA/decision_v1/decision_mm_val --split-json $SPLIT --subset val
$PY -m basketjev.data.mmap_convert --shard-dir $DATA/decision_v1/decision \
  --out $DATA/decision_v1/decision_mm_test --split-json $SPLIT --subset test
log "mmaps rebuilt (train/val/test isolated)"

# ---------------- Stage C: decision finetune + Gate (one retry) ----------
bump finetune running
run_finetune() {
  $PY -m basketjev.train.finetune \
    --mmap-dir $DATA/decision_v1/decision_mm_train \
    --mmap-val-dir $DATA/decision_v1/decision_mm_val \
    --init $PCKPT --out $RUNS --repo /root/basketjev_repo \
    --steps $1 --batch 512 --workers 12 --lr $2 \
    >> $REPORTS/finetune.log 2>&1
}
run_finetune 6000 1e-4
FRUN=$(ls -dt $RUNS/basketjev-finetune-* 2>/dev/null | head -1)
F1=$($PY -c "
import json
rows=[json.loads(l) for l in open('$FRUN/train_log.jsonl')]
v=[r for r in reversed(rows) if 'macro_f1' in r]
print(v[0]['macro_f1'] if v else 0)")
GATE_B=$($PY -c "print('PASS' if float('$F1') > 0.28 else 'FAIL')")
gate finetune_f1 "$GATE_B (val macro_f1=$F1)"
log "GATE_B finetune: macro_f1=$F1 -> $GATE_B"
if [ "$GATE_B" = "FAIL" ]; then
  log "retry finetune once with lr 5e-5"
  run_finetune 3000 5e-5
  FRUN=$(ls -dt $RUNS/basketjev-finetune-* 2>/dev/null | head -1)
  F1=$($PY -c "
import json
rows=[json.loads(l) for l in open('$FRUN/train_log.jsonl')]
v=[r for r in reversed(rows) if 'macro_f1' in r]
print(v[0]['macro_f1'] if v else 0)")
  gate finetune_f1_retry "macro_f1=$F1"
  log "retry result macro_f1=$F1"
fi
FCKPT=$FRUN/checkpoints/last.pt

# ---------------- Stage D: calibration on val ----------------
bump calibrate running
$PY -m basketjev.train.calibrate --ckpt $FCKPT \
  --mmap-val-dir $DATA/decision_v1/decision_mm_val \
  > $REPORTS/calibrate.log 2>&1
TEMPER=$($PY -c "
import json, glob
c = glob.glob('$FRUN/**/calibration.json', recursive=True)
print(json.load(open(c[0]))['temperature'] if c else '')" 2>/dev/null || echo "")
gate calibration "T=$TEMPER"
log "calibration done T=$TEMPER"

# ---------------- Stage E: test evaluation ----------------
bump evaluate running
$PY -m basketjev.eval.evaluate --ckpt $FCKPT \
  --mmap-dir $DATA/decision_v1/decision_mm_test --split $SPLIT \
  ${TEMPER:+--temperature $TEMPER} \
  > $REPORTS/evaluate.log 2>&1
log "evaluation done"

# ---------------- Stage F: summary report ----------------
bump summary running
$PY - << 'PYEOF'
import json, glob, os
from datetime import datetime
summary = {"generated_at": datetime.now().isoformat(timespec="seconds")}
prun = sorted(glob.glob("/root/autodl-tmp/runs/basketjev-pretrain-*"))[-1]
rows = [json.loads(l) for l in open(f"{prun}/train_log.jsonl")]
summary["pretrain"] = {
    "run": os.path.basename(prun),
    "trivial_cv_ade": next((r["trivial_cv_ade"] for r in rows if "trivial_cv_ade" in r), None),
    "final_val_traj_ade": next((r["final_val_traj_ade"] for r in reversed(rows) if "final_val_traj_ade" in r), None),
}
frun = sorted(glob.glob("/root/autodl-tmp/runs/basketjev-finetune-*"))[-1]
frows = [json.loads(l) for l in open(f"{frun}/train_log.jsonl")]
summary["finetune"] = {
    "run": os.path.basename(frun),
    "final_val": next((r for r in reversed(frows) if "macro_f1" in r), None),
}
for cand in glob.glob(f"{frun}/**/calibration.json", recursive=True):
    summary["calibration"] = json.load(open(cand)); break
for cand in glob.glob(f"{frun}/**/test_report.json", recursive=True):
    summary["test"] = json.load(open(cand)); break
split = json.load(open("/root/autodl-tmp/datasets/decision_v1/split.json"))
summary["dataset"] = {k: len(v) for k, v in split.items()}
summary["dataset"]["raw_files"] = len(glob.glob("/root/autodl-tmp/datasets/raw/*.7z"))
try:
    summary["gates"] = open("/root/autodl-tmp/reports/gates.json").read().rstrip().rstrip(",")
except Exception:
    pass
with open("/root/autodl-tmp/reports/SUMMARY.json", "w") as f:
    json.dump(summary, f, indent=1)
print(json.dumps(summary, indent=1))
PYEOF
echo '"final": "complete"}' >> $GATES
cp $STATUS_JSON $REPORTS/final_status.json 2>/dev/null
log "SUMMARY written to $REPORTS/SUMMARY.json"
bump done ok

# ---------------- Stage G: automatic shutdown ----------------
sync
sleep 10
log "AUTO_NIGHT_COMPLETE -> shutting down H800 (user-ordered)"
/usr/bin/shutdown
