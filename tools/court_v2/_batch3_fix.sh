#!/bin/bash
cd /root/autodl-tmp/nba/tools/court_v2
cat > /root/autodl-tmp/rf/referee/data.yaml <<'Y'
path: /root/autodl-tmp/rf/referee
train: train/images
val: valid/images
test: test/images
nc: 1
names: ['referee']
Y
REF_W=$(find runs -path '*REFEREE*best.pt' 2>/dev/null | head -1)
/root/miniconda3/bin/yolo detect train model=$REF_W data=/root/autodl-tmp/rf/referee/data.yaml \
  imgsz=1280 batch=32 workers=12 epochs=30 lr0=3e-4 lrf=0.01 cos_lr=True \
  mosaic=0.6 close_mosaic=5 patience=10 project=runs/court_v2 name=REFEREE2 exist_ok=True > /tmp/trainREF2.log 2>&1
echo K2FIX >> /tmp/b3.flag
CK_W=$(find runs -path '*COURTKEY*best.pt' 2>/dev/null | head -1)
/root/miniconda3/bin/yolo detect train model=$CK_W data=/root/autodl-tmp/courtkey.yaml \
  imgsz=1280 batch=32 workers=12 epochs=50 lr0=3e-4 lrf=0.005 cos_lr=True \
  mosaic=0.8 close_mosaic=10 patience=20 save_period=10 project=runs/court_v2 name=COURTKEY2 exist_ok=True > /tmp/trainCK2.log 2>&1
echo K3FIX >> /tmp/b3.flag
ST_W=$(find runs -path '*SHOTTYPE*best.pt' 2>/dev/null | head -1)
/root/miniconda3/bin/yolo classify train model=$ST_W data=/root/autodl-tmp/rf/shottype \
  imgsz=960 batch=48 workers=12 epochs=25 lr0=5e-4 cos_lr=True patience=8 \
  project=runs/court_v2 name=SHOTTYPE2 exist_ok=True > /tmp/trainST2.log 2>&1
echo K4FIX >> /tmp/b3.flag
