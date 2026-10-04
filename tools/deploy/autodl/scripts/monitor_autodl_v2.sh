#!/usr/bin/env bash
# AutoDL 巡检 v2: done 告警去重 + 无卡模式容错(nvidia-smi 缺失不报错)
set -uo pipefail
OUT=~/nba-agent/autodl_status/latest.json
STATE=~/nba-agent/autodl_status/done_seen
HERMES=~/.hermes/hermes-agent/venv/bin/python
SNAP=$(ssh -o BatchMode=yes -o ConnectTimeout=15 autodl '
  for f in /root/autodl-tmp/logs/*_status.json; do cat "$f" 2>/dev/null; echo; done
  nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader 2>/dev/null || echo "gpu=none(nocard-mode)"' 2>/dev/null)
ts=$(date +%s)
if [ -z "$SNAP" ]; then
  echo "{\"ts\":$ts,\"state\":\"unreachable\"}" > $OUT
  $HERMES -m hermes_cli.main send -t weixin '[AutoDL] SSH 不可达, 检查实例状态' >/dev/null 2>&1
  exit 0
fi
printf '{"ts":%s,"state":"ok"}\n' "$ts" > $OUT
if echo "$SNAP" | grep -q '"stage": *"done"'; then
  sig=$(echo "$SNAP" | md5sum | cut -d' ' -f1)
  if [ ! -f "$STATE" ] || [ "$(cat "$STATE")" != "$sig" ]; then
    echo "$sig" > "$STATE"
    $HERMES -m hermes_cli.main send -t weixin '[AutoDL] 某轨道完成(去重后首报)' >/dev/null 2>&1
  fi
fi
