#!/bin/bash
# auto_night2 — H800 过夜批量链 (2026-10-09 00:4x 发车, 用户令"GPU/CPU 不闲置")
#   Stage A: LAYA device patch -> clean FT -> bench          (GPU ~1h)
#   Stage B: BasketJEV 显著性十⑥连 v2/v3B x seeds 43..50    (GPU ~4.8h)
#            -> SEED_VARIANCE.txt (mean±std + Welch t)
#   Stage C: shift 鲁棒: mmap shift300/500 -> v3B 热启动 FT on shift300
#            -> eval shift300+shift500 -> SHIFT_ROBUST.json (GPU ~30min)
#   并行CPU: JevOmni hf-mirror 权限试探(20min 上限)
#   尾部: SUMMARY_NIGHT2.json -> /usr/bin/shutdown; watchdog 10h 硬超时
# 纪律: 链头 disk gate / Gate 不达标降级不阻塞 / 产物存在才 OK / 报告落数据盘
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
LP=/root/miniconda3/envs/laya/bin/python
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

# ---- watchdog: 10h 硬超时, 杀掉也照样出报告关机 ----
( sleep 36000; echo TIMEOUT > $LOG/TIMEOUT_FLAG; \
  cp -f $STATUS $STATUS.timeout 2>/dev/null; /usr/bin/shutdown ) &
WD=$!
trap "kill $WD 2>/dev/null" EXIT

# ---- disk gate ----
FREE=$(df --output=avail -B1G /root/autodl-tmp | tail -1 | tr -d ' ')
[ "$FREE" -lt 40 ] && { status abort disk_gate_$FREE; echo DISK_GATE_FAIL; exit 1; }
echo NIGHT2_START $(date -Is) FREE=${FREE}G

# ---- 并行 CPU: JevOmni hf-mirror 权限试探 (不占 GPU, 20min 上限) ----
(
  timeout 1200 bash -c '
    export HF_ENDPOINT=https://hf-mirror.com
    RID=$(ls /root/autodl-tmp/basketjev/models/jevomni/.cache/huggingface 2>/dev/null | head -1)
    echo "JEVOMNI_TRY repo_hint=$RID"
    $LP - << "PYEOF"
import os, urllib.request
try:
    base = os.environ.get("HF_ENDPOINT", "https://hf-mirror.com")
    rid = None
    cache = "/root/autodl-tmp/basketjev/models/jevomni/.cache/huggingface"
    for root, dirs, files in os.walk(cache):
        for d in dirs:
            if d.startswith("models--"):
                rid = d.replace("models--", "").replace("--", "/")
                break
    if not rid:
        rid = "google/gemma-4-unified"  # fallback guess by config architectures
    url = f"{base}/{rid}/resolve/main/config.json"
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as r:
        print("JEVOMNI_HEAD", r.status)
except Exception as e:
    print("JEVOMNI_RESULT", type(e).__name__, str(e)[:300])
PYEOF
  ' > $LOG/jevomni_probe.log 2>&1
  echo JEVOMNI_PROBE_DONE
) &

# ================= Stage A: LAYA clean FT + bench =================
status A laya_patch
$LP /root/autodl-tmp/night2/laya_patch_device.py > $LOG/laya_patch.log 2>&1
if grep -q PATCHED $LOG/laya_patch.log || grep -q ALREADY_PATCHED $LOG/laya_patch.log; then
  status A laya_ft
  SNAP=$(ls -d /root/.cache/huggingface/hub/models--convaiinnovations--laya/snapshots/*/typed-decisions | head -1)
  $LP - << PY > $LOG/laya_ft.log 2>&1
import laya.train as T, json
cfg = T.TrainConfig(epochs=1, micro_batch=32, grad_accum=4, encoder_lr=2e-5, head_lr=1e-4, calib_frac=0.1)
s = T.finetune(data="$DATA/laya_ft_train_clean.jsonl", model_dir="$SNAP",
               output_dir="/root/autodl-tmp/laya-basketball-v1-clean", config=cfg, device="cuda")
print("FT_SUMMARY", json.dumps(s, default=str)[:400])
PY
  if [ -d /root/autodl-tmp/laya-basketball-v1-clean ]; then
    status A laya_bench
    $LP -m basketjev.teachers.laya_zero_shot --n 800 --subset test \
      --model-dir /root/autodl-tmp/laya-basketball-v1-clean \
      --out $REP/laya_basket_ft_clean.json > $LOG/laya_bench.log 2>&1 \
      && echo LAYA_BENCH_OK || echo LAYA_BENCH_FAIL
  else
    echo LAYA_FT_NO_MODEL_DIR
  fi
else
  echo LAYA_PATCH_ANCHOR_MISS_SKIP_STAGE_A
fi
echo STAGE_A_DONE

# ================= Stage B: 显著性 16 连 (v2/v3B x seed 43..50) =================
run_ft_eval() {  # name seed extra-args...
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

# ================= Stage C: shift 鲁棒增训 =================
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

# ================= 尾部: 汇总 + 关机 =================
status summary writing
$PY - << 'PYEOF' > $REP/SUMMARY_NIGHT2.json 2>&1
import json, glob, os
def g(p):
    try: return json.load(open(p))
    except Exception: return None
out = {"laya_ft_clean": g("/root/autodl-tmp/reports/laya_basket_ft_clean.json"),
       "seed_evals": sorted(glob.glob("/root/autodl-tmp/reports/evaln_v*_s*.json")),
       "shift300": g("/root/autodl-tmp/reports/evaln_shift300.json"),
       "shift500": g("/root/autodl-tmp/reports/evaln_shift500.json"),
       "night2_status": g("/root/autodl-tmp/logs/night2/night2_status.json")}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str)[:4000])
PYEOF
wait %1 2>/dev/null  # jevomni probe (timeout 自限)
cat $LOG/jevomni_probe.log
status done shutdown
echo NIGHT2_ALL_DONE $(date -Is)
/usr/bin/shutdown
