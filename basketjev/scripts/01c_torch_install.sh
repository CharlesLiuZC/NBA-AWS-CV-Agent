#!/bin/bash
# torch install via local wheels + tuna index for deps (script 01c)
set -x
P=/root/miniconda3/envs/basketjev/bin/pip
TUNA=https://pypi.tuna.tsinghua.edu.cn/simple
$P install -i $TUNA /root/autodl-tmp/torch-2.5.1+cu121-cp310-cp310-linux_x86_64.whl
$P install -i $TUNA /root/autodl-tmp/torchvision-0.20.1+cu121-cp310-cp310-linux_x86_64.whl
$P install -q -i $TUNA einops safetensors matplotlib tensorboard
echo TORCH_INSTALL_OK
/root/miniconda3/envs/basketjev/bin/python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.is_bf16_supported())"
