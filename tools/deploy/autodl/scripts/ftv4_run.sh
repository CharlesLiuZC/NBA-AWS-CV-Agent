#!/usr/bin/env bash
# T-B: FTv4 骨骼微调 (tmux 会话 ftv4 内跑)
# 前置: golden_b1 数据集 + ftv3_best.pt 已 scp 到位
set -euo pipefail
BASE=${BASE:-/root/autodl-tmp}
DS=$BASE/datasets/golden_b1
FTV3=$BASE/models/ftv3_best.pt
STATUS=$BASE/logs/ftv4_status.json

( while true; do
    n=$(ls $BASE/runs/pose_ftv4*/weights/*.pt 2>/dev/null | wc -l)
    echo "{\"track\":\"ftv4\",\"ts\":$(date +%s),\"ckpt_files\":$n}" > $STATUS
    sleep 60
  done ) & HEART=$!

$BASE/venv_yolo/bin/yolo pose train model=$FTV3 data=$DS/data.yaml \
  epochs=30 imgsz=960 batch=16 device=0 project=$BASE/runs name=pose_ftv4

kill $HEART
echo "{\"track\":\"ftv4\",\"ts\":$(date +%s),\"stage\":\"done\"}" > $STATUS
echo "FTv4 DONE -> $BASE/runs/pose_ftv4*/weights/best.pt"
