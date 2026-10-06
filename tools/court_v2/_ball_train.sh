#!/bin/bash
# 等 m 链完成 → 球检测 YOLO11n 微调（卡4 交付①，BallState 阶段2）
while [ ! -f /tmp/mab.flag ]; do sleep 60; done
cd /root/autodl-tmp/nba/tools/court_v2
/root/miniconda3/bin/yolo detect train model=yolo11n.pt data=/root/autodl-tmp/ball/data.yaml \
  imgsz=1280 batch=48 workers=12 epochs=50 lr0=1e-3 lrf=0.01 cos_lr=True \
  mosaic=0.8 close_mosaic=10 fliplr=0.5 hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 \
  degrees=5.0 translate=0.10 scale=0.4 shear=2.0 copy_paste=0.1 \
  patience=20 save_period=10 val=True project=runs/court_v2 name=BALL exist_ok=True \
  > /tmp/trainBALL.log 2>&1
echo DONE > /tmp/ball.flag
