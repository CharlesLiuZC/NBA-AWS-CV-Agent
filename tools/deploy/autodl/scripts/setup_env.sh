#!/usr/bin/env bash
# AutoDL D0 初始化: 系统件 + 三 venv + 磁盘布局 (SSH 到手后第一件事)
# 用法: bash setup_env.sh  (在 /root/autodl-tmp 下执行或指定 BASE)
set -euo pipefail
BASE=${BASE:-/root/autodl-tmp}
mkdir -p $BASE/{data/en_archive,datasets/golden_b1,datasets/pairs,models/asr,runs,logs}

source /etc/network_turbo 2>/dev/null || echo "[warn] 学术加速不可用(可继续, HF 走镜像)"
export HF_ENDPOINT=${HF_ENDPOINT:-https://hf-mirror.com}
apt-get update -qq && apt-get install -y -qq ffmpeg tmux >/dev/null

for env in asr yolo omni; do
  python -m venv $BASE/venv_$env
  $BASE/venv_$env/bin/pip install -q --upgrade pip
  $BASE/venv_$env/bin/pip install -q -r $(dirname $0)/../requirements-$env.txt
  echo "[ok] venv_$env ready"
done

# Omni-7B 权重后台预下载 (D2 要用, 现在就拉)
nohup $BASE/venv_omni/bin/huggingface-cli download Qwen/Qwen2.5-Omni-7B \
  --local-dir $BASE/models/Qwen2.5-Omni-7B > $BASE/logs/hf_download.log 2>&1 &

echo "SETUP DONE. 磁盘布局就绪; Omni 权重后台下载中(hf_download.log)"
