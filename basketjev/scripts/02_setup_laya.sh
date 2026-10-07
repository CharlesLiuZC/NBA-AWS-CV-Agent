#!/bin/bash
# LAYA env setup (script 02, v2 Phase P3 prep) — GPU-free for now.
set -x
source /root/miniconda3/etc/profile.d/conda.sh
conda env list | grep -q "^laya " || conda create -n laya python=3.10 -y
P=/root/miniconda3/envs/laya/bin/pip
TUNA=https://pypi.tuna.tsinghua.edu.cn/simple

# matching GPU torch first (reuse local wheels), then laya itself
$P install -q /root/autodl-tmp/torch-2.5.1+cu121-cp310-cp310-linux_x86_64.whl -i $TUNA
$P install -q -i $TUNA laya==0.4.0

/root/miniconda3/envs/laya/bin/python -I -c "import laya; print('laya', laya.__version__)"
$P freeze > /root/autodl-tmp/laya-requirements.lock.txt
echo LAYA_ENV_DONE
