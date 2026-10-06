#!/bin/bash
set -u
T=/root/autodl-tmp
LOG=$T/logs/boot4.log; GL=$T/logs/autoshutdown4.log
echo "guard4 armed $(date +%T)" >> $GL
DEADLINE=$(( $(date +%s) + 14400 ))
while true; do
  grep -q "BOOT4 ALL-DONE" $LOG 2>/dev/null && { echo "done $(date +%T)" >> $GL; break; }
  [ $(date +%s) -ge $DEADLINE ] && { echo "TIMEOUT $(date +%T)" >> $GL; break; }
  sleep 60
done
sleep 5
$T/nba_dl/venv/bin/python - << 'PYEOF' >> $GL 2>&1
import oss2, os
env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local',encoding='utf-8') if '=' in l and not l.startswith('#'))
b = oss2.Bucket(oss2.Auth(env['OSS_AK'].strip(), env['OSS_SK'].strip()), env['OSS_ENDPOINT'].strip(), env['OSS_BUCKET'].strip())
src = '/root/autodl-tmp/runs/omni_lora_v5/final'
n = 0
for root, _, files in os.walk(src):
    for f in files:
        p = os.path.join(root, f)
        b.put_object_from_file(f'kb/train_backup/v5/{os.path.relpath(p, src)}', p)
        n += 1
print(f'backup {n} files', flush=True)
PYEOF
echo "backup done $(date +%T), shutdown in 30s" >> $GL
sleep 30
/usr/bin/shutdown
