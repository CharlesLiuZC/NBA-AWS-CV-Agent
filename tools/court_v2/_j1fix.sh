#!/bin/bash
while ! grep -q J4 /tmp/b2.flag 2>/dev/null; do sleep 60; done
cd /root/autodl-tmp/nba/tools/court_v2
/root/miniconda3/bin/yolo classify train model=yolo11n-cls.pt data=/root/autodl-tmp/rf/shottype \
  imgsz=640 batch=64 workers=12 epochs=40 lr0=1e-3 cos_lr=True patience=10 \
  project=runs/court_v2 name=SHOTTYPE exist_ok=True > /tmp/trainST.log 2>&1
echo J1FIX >> /tmp/b2.flag
