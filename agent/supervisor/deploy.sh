#!/usr/bin/env bash
# 部署督导 Agent 到 Hermes（本地仓库为源头）
# 用法: bash deploy.sh   (在 agent/supervisor/ 下执行)
set -e
HERMES="ssh -i /d/密匙/Hermes.pem -o BatchMode=yes ubuntu@203.195.197.190"

tar --exclude='__pycache__' --exclude='state.json' --exclude='pending' --exclude='supervisor.log' -cf - . \
  | $HERMES "mkdir -p ~/nba-agent/supervisor && tar -xf - -C ~/nba-agent/supervisor"

echo "--- 远端自测 ---"
$HERMES "cd ~/nba-agent/supervisor && python3 supervisor.py selftest"
echo "--- 部署完成, cron 注册命令见 README.md ---"
