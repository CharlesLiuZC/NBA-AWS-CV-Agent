#!/bin/bash
cd /root/autodl-tmp/nba/tools/court_v2
/root/miniconda3/bin/yolo classify train model=yolo11n-cls.pt data=/root/autodl-tmp/shottype.yaml \
  imgsz=640 batch=64 workers=12 epochs=40 lr0=1e-3 cos_lr=True patience=10 \
  project=runs/court_v2 name=SHOTTYPE exist_ok=True > /tmp/trainST.log 2>&1
echo J1 >> /tmp/b2.flag
/root/miniconda3/bin/yolo detect train model=yolo11n.pt data=/root/autodl-tmp/referee.yaml \
  imgsz=960 batch=48 workers=12 epochs=60 lr0=1e-3 lrf=0.01 cos_lr=True mosaic=0.8 close_mosaic=10 \
  hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 degrees=5 translate=0.1 scale=0.4 \
  patience=20 save_period=10 project=runs/court_v2 name=REFEREE exist_ok=True > /tmp/trainREF.log 2>&1
echo J2 >> /tmp/b2.flag
cat > /root/autodl-tmp/nbaball.yaml <<'Y'
path: /root/autodl-tmp/rf/nbaball
train: train/images
val: valid/images
nc: 1
names: ['ball']
Y
/root/miniconda3/bin/yolo detect train model=runs/pose/runs/court_v2/BALL/weights/best.pt \
  data=/root/autodl-tmp/nbaball.yaml imgsz=1280 batch=32 workers=12 epochs=30 lr0=2e-4 lrf=0.01 \
  cos_lr=True mosaic=0.6 close_mosaic=5 patience=10 project=runs/court_v2 name=BALL2 exist_ok=True > /tmp/trainBALL2.log 2>&1
echo J3 >> /tmp/b2.flag
cat > /root/autodl-tmp/courtkey.yaml <<'Y'
path: /root/autodl-tmp/rf/courtkey
train: train/images
val: valid/images
nc: 9
names: ['block','center_circle','center_court','corner_three','court_corner','elbow','halfcourt_sideline','three_pointer_apex','top_of_key']
Y
/root/miniconda3/bin/yolo detect train model=yolo11s.pt data=/root/autodl-tmp/courtkey.yaml \
  imgsz=1280 batch=32 workers=12 epochs=80 lr0=1e-3 lrf=0.01 cos_lr=True mosaic=0.8 close_mosaic=10 \
  hsv_h=0.015 hsv_s=0.7 hsv_v=0.4 degrees=3 translate=0.1 scale=0.5 \
  patience=25 save_period=20 project=runs/court_v2 name=COURTKEY exist_ok=True > /tmp/trainCK.log 2>&1
echo J4 >> /tmp/b2.flag
