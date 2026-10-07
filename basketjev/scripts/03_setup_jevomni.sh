#!/bin/bash
# Jev-Omni env + weights (script 03, v2 Phase P5 prep — background, heavy).
# Independent conda env per v2 §18: torch>=2.10 + transformers 5.17.
set -x
source /root/miniconda3/etc/profile.d/conda.sh
conda env list | grep -q "^jevomni " || conda create -n jevomni python=3.10 -y
P=/root/miniconda3/envs/jevomni/bin/pip
TUNA=https://pypi.tuna.tsinghua.edu.cn/simple

$P install -q -i $TUNA "torch>=2.10" --index-url https://download.pytorch.org/whl/cu126 || \
  $P install -q -i $TUNA "torch>=2.10"
$P install -q -i $TUNA "transformers==5.17.0" accelerate huggingface_hub safetensors \
  numpy Pillow opencv-python-headless soundfile librosa cffi
echo JEVOmni_ENV_DONE

mkdir -p /root/autodl-tmp/basketjev/models/jevomni
source /etc/network_turbo
/root/miniconda3/envs/jevomni/bin/huggingface-cli download akhilaaa3/Jev-Omni \
  --local-dir /root/autodl-tmp/basketjev/models/jevomni \
  --max-workers 8 && echo JEVOmni_WEIGHTS_DONE
df -h /root/autodl-tmp | tail -1
