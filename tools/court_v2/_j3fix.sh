#!/bin/bash
while ! grep -q J4 /tmp/b2.flag 2>/dev/null; do sleep 60; done
BALL_W=$(find /root/autodl-tmp/nba/tools/court_v2/runs -path '*BALL*best.pt' | head -1)
cd /root/autodl-tmp/nba/tools/court_v2
/root/miniconda3/bin/yolo detect train model=$BALL_W \
  data=/root/autodl-tmp/nbaball.yaml imgsz=1280 batch=32 workers=12 epochs=30 lr0=2e-4 lrf=0.01 \
  cos_lr=True mosaic=0.6 close_mosaic=5 patience=10 project=runs/court_v2 name=BALL2 exist_ok=True > /tmp/trainBALL2.log 2>&1
echo J3FIX >> /tmp/b2.flag
