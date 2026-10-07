#!/bin/bash
# Overnight chain: wait for download -> build_all full -> full pretrain.
set -x
PY=/root/miniconda3/envs/basketjev/bin/python
DATA=/root/autodl-tmp/datasets

# 1. wait for the 636-game download to finish
while pgrep -f "download_sportvu" > /dev/null; do sleep 60; done
echo "DOWNLOAD_FINISHED $(ls $DATA/raw/*.7z | wc -l) files"

# 2. build remaining games (idempotent)
cd /root/basketjev_repo
$PY -m basketjev.data.build_all --raw $DATA/raw --out $DATA --workers 32
echo "BUILD_FINISHED"

# 3. refresh val links (new games may enter val split)
$PY - << 'PYEOF'
import json, os
split = json.load(open("/root/autodl-tmp/datasets/decision_v1/split.json"))
os.makedirs("/root/autodl-tmp/datasets/decision_v1/pretrain_val", exist_ok=True)
n = 0
for gid in split["val"][:6]:
    src = f"/root/autodl-tmp/datasets/decision_v1/pretrain/game_{gid}.npz"
    dst = f"/root/autodl-tmp/datasets/decision_v1/pretrain_val/game_{gid}.npz"
    if os.path.exists(src) and not os.path.exists(dst):
        os.symlink(src, dst); n += 1
print("val links added:", n)
PYEOF

# 4. full self-supervised pretraining
$PY -m basketjev.train.pretrain \
  --data-root $DATA/decision_v1/pretrain \
  --val-root $DATA/decision_v1/pretrain_val \
  --out /root/autodl-tmp/runs --repo /root/basketjev_repo \
  --steps 20000 --batch 512 --workers 16
echo "ORCHESTRATE_DONE"
