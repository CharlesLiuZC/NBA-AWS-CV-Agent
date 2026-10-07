#!/bin/bash
# BasketJEV H800 environment setup (script 01 of the training sequence).
# Python 3.10 + PyTorch 2.5.1 + CUDA 12.1 wheels per H800 训练规范.
set -x
source /root/miniconda3/etc/profile.d/conda.sh
conda env list | grep -q "^basketjev " || conda create -n basketjev python=3.10 -y
conda activate basketjev
python -m pip install -q --upgrade pip setuptools wheel

pip install -q torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cu121

TUNA=https://pypi.tuna.tsinghua.edu.cn/simple
pip install -q -i $TUNA \
  numpy==1.26.4 "pandas>=2.2,<2.3" "pyarrow>=17,<19" \
  "scipy>=1.13,<1.15" "scikit-learn>=1.5,<1.7" \
  pydantic PyYAML tqdm rich matplotlib tensorboard \
  einops safetensors py7zr

echo "=== VERIFY ==="
python - <<'PY'
import platform, torch
print("Python:", platform.python_version())
print("PyTorch:", torch.__version__)
print("Torch CUDA:", torch.version.cuda)
print("CUDA available:", torch.cuda.is_available())
print("GPU:", torch.cuda.get_device_name(0))
print("VRAM GB:", round(torch.cuda.get_device_properties(0).total_memory/1024**3,1))
print("BF16:", torch.cuda.is_bf16_supported())
x = torch.randn(4096, 4096, device="cuda", dtype=torch.bfloat16)
y = x @ x
torch.cuda.synchronize()
print("matmul ok:", tuple(y.shape))
PY
echo "ENV_SETUP_DONE"
