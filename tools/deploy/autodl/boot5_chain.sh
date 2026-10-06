#!/bin/bash
# boot5: 球检测 yolo11n(Roboflow opencv_abu v33 下载→50ep 训练→val→ALL-DONE)
# v4 教训: ALL-DONE 仅在 best.pt 存在时发出; 失败显式 FAILED(仍关机但不冒充成功)
set -u
T=/root/autodl-tmp
YO=$T/venv_yolo/bin/yolo
PY=$T/venv_yolo/bin/python
echo "=== BOOT5 START $(date +%T) ==="

echo "--- [1/4] Roboflow 下载 opencv_abu v33 ---"
RFKEY=$(cat $T/.rf_key 2>/dev/null)
if [ -z "$RFKEY" ]; then echo "BOOT5 FAILED: no rf_key"; exit 1; fi
$PY - << 'PYEOF' > $T/logs/ball_dl.log 2>&1
from roboflow import Roboflow
rf = Roboflow(api_key=open('/root/autodl-tmp/.rf_key').read().strip())
try:
    proj = rf.workspace().project('opencv_abu')
except Exception as e:
    print('workspace auto fail, try direct:', e)
    proj = rf.project('opencv_abu')
ds = proj.version(33).download('yolov11', location='/root/autodl-tmp/ball')
print('downloaded to', ds.location)
PYEOF
[ -f $T/ball/data.yaml ] || { echo "BOOT5 FAILED: data.yaml missing"; tail -5 $T/logs/ball_dl.log; exit 1; }
echo "download ok"

echo "--- [2/4] 球检测训练 yolo11n 50ep@640 ---"
$YO detect train model=yolo11n.pt data=$T/ball/data.yaml \
  epochs=50 imgsz=640 batch=64 device=0 patience=10 workers=8 \
  project=$T/runs name=ball_v1 exist_ok=True > $T/logs/ball_train.log 2>&1

echo "--- [3/4] val 验收 (看 basketball 类 mAP50) ---"
$YO val model=$T/runs/ball_v1/weights/best.pt data=$T/ball/data.yaml \
  imgsz=640 > $T/logs/ball_val.log 2>&1
grep -E "all|basketball" $T/logs/ball_val.log | tail -6 | tee $T/logs/ball_accept.txt

echo "--- [4/4] 收官判定 ---"
if [ -f $T/runs/ball_v1/weights/best.pt ]; then
  echo "BOOT5 ALL-DONE $(date +%T)"
else
  echo "BOOT5 FAILED: best.pt missing (train crashed), $(date +%T)"
fi
