#!/bin/bash
# boot5 v2: 球检测(OSS取数版) — ball_yolo.zip←OSS → 解包 → yolo11n@960 60ep → val
set -u
T=/root/autodl-tmp
YO=$T/venv_yolo/bin/yolo
OP=$T/nba_dl/venv/bin/python
D=$T/ball_det
echo "=== BOOT5v2 START $(date +%T) ==="
mkdir -p $T/logs $D

echo "--- [1/5] OSS 拉取 ball_yolo.zip ---"
$OP - << 'PYEOF' > $T/logs/ball_dl.log 2>&1
import oss2
env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local',encoding='utf-8') if '=' in l and not l.startswith('#'))
b = oss2.Bucket(oss2.Auth(env['OSS_AK'].strip(), env['OSS_SK'].strip()), env['OSS_ENDPOINT'].strip(), env['OSS_BUCKET'].strip())
b.get_object_to_file('train_data/ball_yolo.zip', '/root/autodl-tmp/ball_det/ball_yolo.zip')
print('fetched', flush=True)
PYEOF
[ -f $D/ball_yolo.zip ] || { echo "BOOT5 FAILED: zip fetch failed"; tail -5 $T/logs/ball_dl.log; exit 1; }
echo "zip ok $(du -h $D/ball_yolo.zip | cut -f1)"

echo "--- [2/5] 解包(幂等) ---"
if [ ! -d $D/yolo/train/images ]; then
  /root/miniconda3/bin/python -c "import zipfile; zipfile.ZipFile('$D/ball_yolo.zip').extractall('$D/yolo')"
fi
echo "train imgs: $(ls $D/yolo/train/images 2>/dev/null | wc -l)"

echo "--- [3/5] 服务器端 data.yaml (单类 ball, 绝对路径防御) ---"
cat > $D/yolo/data.yaml << 'YEOF'
path: /root/autodl-tmp/ball_det/yolo
train: train/images
val: valid/images
names:
  0: ball
YEOF

echo "--- [4/5] yolo11n@960 60ep (球=小目标) ---"
$YO detect train model=yolo11n.pt data=$D/yolo/data.yaml \
  epochs=60 imgsz=960 batch=32 device=0 cos_lr=True patience=20 workers=8 \
  project=$T/runs name=ball_det_v1 exist_ok=True > $T/logs/ball_train.log 2>&1

echo "--- [5/5] val 验收 ---"
$YO val model=$T/runs/ball_det_v1/weights/best.pt data=$D/yolo/data.yaml \
  imgsz=960 > $T/logs/ball_val.log 2>&1
grep -E "^all|ball" $T/logs/ball_val.log | tail -5 | tee $T/logs/ball_accept.txt

if [ -f $T/runs/ball_det_v1/weights/best.pt ]; then
  echo "BOOT5 ALL-DONE $(date +%T)"
else
  echo "BOOT5 FAILED: best.pt missing $(date +%T)"
fi
