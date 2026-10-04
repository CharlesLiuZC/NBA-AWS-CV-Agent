#!/bin/bash
# 一键批次流水线: 抽帧 → pose → scp 图片到服务器 → OSS 上传 → 清理 → 同步 manifest/pose
# 用法: bash run_batch.sh <batch_id> <t0> <t1>   例: bash run_batch.sh b2 0 300
set -e
B=$1; T0=$2; T1=$3
PY312="/c/Users/Charles/AppData/Local/Programs/Python/Python312/python.exe"
ANAC=/d/anaconda3/python.exe
KEY="/d/下载/yuexiu.pem"
SSH="ssh -i $KEY -o IdentitiesOnly=yes ubuntu@1.14.209.83"
cd "/d/Desktop/NBA AWS/tools"

echo "[$(date +%T)] 1/6 抽帧 $B ($T0-$T1)s"
"$PY312" fastprep_extract.py "$B" "$T0" "$T1"

echo "[$(date +%T)] 2/6 pose 管线"
"$ANAC" fastprep_pose.py "$B"

echo "[$(date +%T)] 3/6 scp 图片+manifest+pose 到服务器"
scp -i "$KEY" -o IdentitiesOnly=yes -q -r "fast_data/$B/img" "ubuntu@1.14.209.83:/tmp/nba_${B}_img"
scp -i "$KEY" -o IdentitiesOnly=yes -q "fast_data/$B/manifest.json" "ubuntu@1.14.209.83:/tmp/nba_${B}_manifest.json"
ssh -i "$KEY" -o IdentitiesOnly=yes ubuntu@1.14.209.83 "mkdir -p /tmp/nba_${B}_pose"
scp -i "$KEY" -o IdentitiesOnly=yes -q fast_data/$B/pose/chunk_*.json "ubuntu@1.14.209.83:/tmp/nba_${B}_pose/"

echo "[$(date +%T)] 4/6 服务器落盘 + OSS 上传"
$SSH "set -e
sudo mkdir -p /opt/nba/fast_data/$B/pose
sudo rm -rf /opt/nba/fast_data/$B/img && sudo mv /tmp/nba_${B}_img /opt/nba/fast_data/$B/img
sudo mv /tmp/nba_${B}_manifest.json /opt/nba/fast_data/$B/manifest.json
sudo cp -n /tmp/nba_${B}_pose/*.json /opt/nba/fast_data/$B/pose/ 2>/dev/null || true
rm -rf /tmp/nba_${B}_img /tmp/nba_${B}_pose
cd ~/nba-deploy && nohup ./ossutil cp -rf --update --jobs=16 /opt/nba/fast_data/$B/img/ oss://nba-aws/$B/img/ -c .ossutilcfg > upload_$B.log 2>&1
tail -1 upload_$B.log
sudo rm -rf /opt/nba/fast_data/$B/img"

echo "[$(date +%T)] 5/6 验证"
$SSH "./nba-deploy/ossutil ls oss://nba-aws/$B/img/ -c ~/nba-deploy/.ossutilcfg | tail -2"

echo "[$(date +%T)] 6/6 完成: $B 上线, 标注器 ?batch=$B 可用"
