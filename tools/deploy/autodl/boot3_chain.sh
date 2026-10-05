#!/bin/bash
# 总攻链 boot3: v4退火增强→双评估→FTv4正式→val验收→OC补转写→英文副语言→收尾标记
set -u
T=/root/autodl-tmp
PO=$T/venv_omni/bin/python
PY=$T/venv_asr/bin/python
YO=$T/venv_yolo/bin/yolo
echo "=== BOOT3 START $(date +%T) ==="

echo "--- [1/6] v4 退火增强 (v2热启动 x 5e-5 x cosine x 提纯集) ---"
$PO $T/train_omni_lora.py --no-quant --data $T/datasets/pairs/v4_anneal_train.jsonl \
  --epochs 1 --lr 5e-5 --cosine --init-adapter $T/runs/omni_lora_v2/final \
  --out $T/runs/omni_lora_v4 > $T/logs/v4_train.log 2>&1
V4=$T/runs/omni_lora_v4/final

echo "--- [2/6] v4 双评估 ---"
sed -e "s|ADP = '/root/autodl-tmp/runs/omni_lora_v3_anneal/final'|ADP = '$V4'|" \
    -e "s|VAL = '/root/autodl-tmp/datasets/pairs/v3_val.jsonl'|VAL = '$T/datasets/pairs/v4_anneal_val.jsonl'|" \
    -e "s|'track':'eval'|'track':'eval_v4'|" $T/eval_v3.py > $T/eval_v4.py
$PO $T/eval_v4.py 2>&1 | tail -1 | tee $T/logs/v4_eval_result.txt
sed -e "s|ADP = '/root/autodl-tmp/runs/omni_lora_v3_anneal/final'|ADP = '$V4'|" \
    -e "s|'track':'eval_v3onv1'|'track':'eval_v4onv1'|" $T/eval_v3onv1.py > $T/eval_v4onv1.py 2>/dev/null \
 || sed -e "s|ADP = '/root/autodl-tmp/runs/omni_lora_v2/final'|ADP = '$V4'|" $T/eval_v2onv1.py > $T/eval_v4onv1.py
$PO $T/eval_v4onv1.py 2>&1 | tail -1 | tee -a $T/logs/v4_eval_result.txt

echo "--- [3/6] FTv4 正式训练 (per RUNBOOK: ftv3热启动 50ep cos_lr) ---"
$YO pose train model=$T/ftv3_best.pt data=$T/pose_v4/data.yaml \
  epochs=50 imgsz=640 batch=32 device=0 cos_lr=True patience=12 \
  project=$T/runs name=ftv4_cls exist_ok=True > $T/logs/ftv4_train.log 2>&1

echo "--- [4/6] FTv4 验收 val ---"
$YO pose val model=$T/runs/ftv4_cls/weights/best.pt data=$T/pose_v4/data.yaml \
  imgsz=640 > $T/logs/ftv4_val.log 2>&1
grep -E "all|player|referee" $T/logs/ftv4_val.log | tail -5 >> $T/logs/ftv4_accept.txt

echo "--- [5/6] OC 补转写(如在场) ---"
[ -f $T/data/en_archive/OC_uQytg8fA.mp4 ] && $PY $T/asr_en_cloud.py OC_uQytg8fA >> $T/logs/enasr_run.log 2>&1 || echo "OC not present, skip"

echo "--- [6/6] 英文副语言批量 ---"
$PY $T/para_en_cloud.py > $T/logs/para_en_run.log 2>&1

echo "=== BOOT3 ALL-DONE $(date +%T) ==="
