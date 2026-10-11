#!/bin/sh
# DLC shell 入口: 绕开 toolkit script-mode 的 cwd/路径魔法, 一切用绝对路径。
set -x
cd /opt/ml/code 2>/dev/null || cd /opt/ml/input/data/code
pwd
ls -la
mkdir -p /opt/ml/output/data
python3 eval_sm.py > /opt/ml/output/data/eval_sm.log 2>&1
rc=$?
echo "eval_sm exit=$rc"
cat /opt/ml/output/data/eval_sm.log
exit $rc
