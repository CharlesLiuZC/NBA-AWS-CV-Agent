#!/bin/bash
# P0-C② referee 冲门槛一键链(下次 4090 开机执行)
# 前置: 本地 referee_boost/ 已存在(219帧伪标签); 4090 盘上 pose_v4/ 与 ftv3_best.pt 在
# 用法(本地 Git Bash):
#   scp -P 33115 tools/golden_data/referee_boost.tar.gz root@connect.westc.seetacloud.com:/root/autodl-tmp/
#   scp -P 33115 tools/deploy/autodl/boot5_referee.sh root@connect.westc.seetacloud.com:/root/autodl-tmp/
#   ssh -p 33115 root@... 'bash /root/autodl-tmp/boot5_referee.sh'
# 打包(本地): cd tools/golden_data && tar czf referee_boost.tar.gz referee_boost/
set -u
T=/root/autodl-tmp
echo "=== BOOT5 REFEREE START $(date +%T) ==="
# 1. 解包合并(pseudo 全进 train; val 保持纯净人工集——验收才可信)
cd $T && tar xzf referee_boost.tar.gz
mkdir -p pose_v4/images/train pose_v4/labels/train
cp referee_boost/images/*.jpg pose_v4/images/train/ 2>/dev/null
cp referee_boost/labels/*.txt pose_v4/labels/train/ 2>/dev/null
N_ADD=$(ls referee_boost/images/*.jpg 2>/dev/null | wc -l)
echo "merged +$N_ADD pseudo frames into train"
# 2. 20ep 续训(ftv4-50ep 热启动, 低 LR 余弦)
$T/venv_yolo/bin/yolo pose train model=$T/runs/ftv4_cls_v0/weights/best.pt \
  data=$T/pose_v4/data.yaml epochs=70 imgsz=640 batch=32 device=0 cos_lr=True \
  patience=15 project=$T/runs name=ftv4_refboost exist_ok=True > $T/logs/ftv4_refboost.log 2>&1
# 3. 验收(player 不得回退>2pt, referee 目标 ≥0.70)
$T/venv_yolo/bin/yolo pose val model=$T/runs/ftv4_refboost/weights/best.pt \
  data=$T/pose_v4/data.yaml imgsz=640 > $T/logs/ftv4_refboost_val.log 2>&1
grep -E "^ *all|player|referee" $T/logs/ftv4_refboost_val.log | tail -3 > $T/logs/ftv4_refboost_accept.txt
cat $T/logs/ftv4_refboost_accept.txt
echo "=== BOOT5 DONE $(date +%T) — 回传: scp -P 33115 root@...:$T/runs/ftv4_refboost/weights/best.pt _annot/runs/pose_ftv4_cls/best_refboost.pt ==="
