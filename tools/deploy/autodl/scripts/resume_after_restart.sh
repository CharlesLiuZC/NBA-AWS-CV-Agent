#!/bin/bash
# AutoDL 关机恢复一键发车(主Agent 用) — 用法: bash resume_after_restart.sh
# 前置: 用户已在 AutoDL 控制台开机(实例密码/端口不变)
set -e
cd "$(dirname "$0")/../../.."   # 回仓库根
ADL="ssh -p 33115 -o BatchMode=yes -o ConnectTimeout=15 root@connect.westc.seetacloud.com"
HER="ssh -i /d/密匙/Hermes.pem -o BatchMode=yes ubuntu@203.195.197.190"
PY=/root/miniconda3/bin/python

echo "[1/5] 等待实例 SSH 就绪..."
for i in $(seq 1 12); do $ADL 'echo ok' >/dev/null 2>&1 && break; sleep 10; done
$ADL 'echo ok' >/dev/null

echo "[2/5] 上传修复版 pre_annotate(max_tokens 16384)..."
scp -P 33115 -o BatchMode=yes skills/pre-annotate/pre_annotate.py root@connect.westc.seetacloud.com:/root/autodl-tmp/mm/

echo "[3/5] 恢复 Hermes autodl-supervisor 巡检..."
$HER '~/.hermes/hermes-agent/venv/bin/hermes cron resume autodl-supervisor' || true

echo "[4/5] 重发 chain2(event-cand→fix-asr→mm_pairs重建→xcheck)..."
$ADL 'setsid nohup bash /root/autodl-tmp/mm/chain2_run.sh > /dev/null 2>&1 < /dev/null & echo LAUNCHED'

echo "[5/5] 60s 后状态快照..."
sleep 60
$ADL 'tail -3 /root/autodl-tmp/mm/preannot.log; cat /root/autodl-tmp/logs/preannot_event_cand_status.json 2>/dev/null; echo; wc -l /root/autodl-tmp/datasets/pairs/event_cand.jsonl 2>/dev/null'
echo "DONE — 后续每30min主Agent轮自动验收"
