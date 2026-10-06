#!/bin/bash
# guard5: 等 BOOT5 收官(ALL-DONE 或 FAILED 或 4h) → 有产物才备份 → 关机
set -u
T=/root/autodl-tmp
LOG=$T/logs/boot5.log; GL=$T/logs/autoshutdown5.log
echo "guard5 armed $(date +%T)" >> $GL
DEADLINE=$(( $(date +%s) + 14400 ))
while true; do
  grep -qE "BOOT5 (ALL-DONE|FAILED)" $LOG 2>/dev/null && { echo "chain ended $(date +%T)" >> $GL; break; }
  [ $(date +%s) -ge $DEADLINE ] && { echo "TIMEOUT $(date +%T)" >> $GL; break; }
  sleep 60
done
sleep 5
if [ -f $T/runs/ball_det_v1/weights/best.pt ]; then
  $T/nba_dl/venv/bin/python - << 'PYEOF' >> $GL 2>&1
import oss2
env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local',encoding='utf-8') if '=' in l and not l.startswith('#'))
b = oss2.Bucket(oss2.Auth(env['OSS_AK'].strip(), env['OSS_SK'].strip()), env['OSS_ENDPOINT'].strip(), env['OSS_BUCKET'].strip())
b.put_object_from_file('kb/train_backup/ball_det_v1/best.pt', '/root/autodl-tmp/runs/ball_det_v1/weights/best.pt')
b.put_object_from_file('kb/train_backup/ball_det_v1/val_log.txt', '/root/autodl-tmp/logs/ball_val.log')
print('backup ok', flush=True)
PYEOF
else
  echo "no best.pt, skip backup" >> $GL
fi
echo "shutdown in 30s $(date +%T)" >> $GL
sleep 30
/usr/bin/shutdown
