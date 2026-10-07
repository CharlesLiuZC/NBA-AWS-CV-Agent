#!/bin/bash
# Fast env setup via Aliyun pytorch mirror (script 01b).
set -x
P=/root/miniconda3/envs/basketjev/bin/pip
killpip() { pgrep -f "envs/basketjev/bin/pip" | xargs -r kill -9; }
killpip; sleep 1

cd /root/autodl-tmp
ALI=https://mirrors.aliyun.com/pytorch-wheels/cu121
MP=/root/miniconda3/bin/python
for W in "torch-2.5.1%2Bcu121-cp310-cp310-linux_x86_64.whl" \
         "torchvision-0.20.1%2Bcu121-cp310-cp310-linux_x86_64.whl"; do
  OUT=$($MP -c "print('$W'.replace('%2B','+'))")
  [ -s "$OUT" ] || wget -q "$ALI/$W" -O "$OUT"
done

$P install -q ./torch-2.5.1+cu121-cp310-cp310-linux_x86_64.whl
$P install -q ./torchvision-0.20.1+cu121-cp310-cp310-linux_x86_64.whl

TUNA=https://pypi.tuna.tsinghua.edu.cn/simple
$P install -q -i $TUNA \
  numpy==1.26.4 "pandas>=2.2,<2.3" "pyarrow>=17,<19" \
  "scipy>=1.13,<1.15" "scikit-learn>=1.5,<1.7" \
  pydantic PyYAML tqdm rich matplotlib tensorboard \
  einops safetensors py7zr pytest

echo "=== VERIFY ==="
/root/miniconda3/envs/basketjev/bin/python - <<'PY'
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
