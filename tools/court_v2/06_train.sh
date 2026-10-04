#!/usr/bin/env bash
# 06 · T1 训练（A 公开预训练 → B 自有微调）。tmux 内跑；断点续跑：--resume。
# 用法: bash 06_train.sh A|B|ALL（默认 ALL）
set -euo pipefail
cd "$(dirname "$0")"

train () {
  local name=$1 data=$2 epochs=$3 lr=$4 weights=$5
  echo "== 训练 $name: data=$data epochs=$epochs lr=$lr from=$weights =="
  python -m ultralytics pose train \
    model="$weights" data="$data" \
    imgsz=1280 batch=32 workers=8 \
    epochs="$epochs" lr0="$lr" lrf=0.01 cos_lr=True \
    mosaic=0.8 close_mosaic=10 \
    fliplr=0.5 flipud=0.0 \
    hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 \
    degrees=3.0 translate=0.10 scale=0.5 shear=2.0 \
    copy_paste=0.1 erasing=0.2 \
    patience=30 save_period=5 val=True \
    project=runs/court_v2 name="$name" exist_ok=True
}

STAGE="${1:-ALL}"
if [[ "$STAGE" == "A" || "$STAGE" == "ALL" ]]; then
  train A data_A.yaml 4 1e-3 yolo11s-pose.pt
fi
if [[ "$STAGE" == "B" || "$STAGE" == "ALL" ]]; then
  FROM=runs/court_v2/A/weights/best.pt
  [[ -f "$FROM" ]] || { echo "缺 A 阶段权重 $FROM，先跑: bash 06_train.sh A"; exit 1; }
  train B data_B.yaml 18 1e-4 "$FROM"
  echo "== 完成。验收: python 07_eval_gold.py runs/court_v2/B/weights/best.pt =="
fi
