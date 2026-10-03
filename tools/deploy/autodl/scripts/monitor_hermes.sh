#!/usr/bin/env bash
# AutoDL 训练监控 (跑在 Hermes, cron 每 30min)
# 前置: Hermes ~/.ssh/config 配置 Host autodl (HostName <region>.autodl.com Port <端口> User root)
# 产物: ~/nba-agent/autodl_status/latest.json; 异常/完成时 hermes send 微信推送
set -uo pipefail
OUT=~/nba-agent/autodl_status
mkdir -p $OUT
SNAP=$(ssh -o ConnectTimeout=15 -o StrictHostKeyChecking=accept-new autodl '
  for f in /root/autodl-tmp/logs/*_status.json; do cat $f 2>/dev/null; echo; done
  nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null
  uptime' 2>/dev/null) || SNAP=""

ts=$(date +%s)
if [ -z "$SNAP" ]; then
  echo "{\"ts\":$ts,\"state\":\"unreachable\"}" > $OUT/latest.json
  ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main send \
    --platform weixin "⚠️ AutoDL SSH 不可达(15s超时), 请检查实例是否被释放/关机" 2>/dev/null
  exit 0
fi
{ echo "{\"ts\":$ts,\"state\":\"ok\",\"snap\":$(python3 -c 'import json,sys;print(json.dumps(sys.stdin.read()))' <<< "$SNAP\")}"; } > $OUT/latest.json

# 完成检测: 任一 status 出现 "done"
if grep -q '"stage": *"done"\|"stage":"done"' <<< "$SNAP"; then
  ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main send \
    --platform weixin "✅ AutoDL 某轨道训练完成, 详见 $OUT/latest.json" 2>/dev/null
fi
