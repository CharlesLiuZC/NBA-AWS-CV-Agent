#!/bin/bash
# 管线收官守卫: 等 LR 扫描+英文ASR 链完成(或 4h 超时) → 产物备 OSS → 自动关机
set -u
T=/root/autodl-tmp
LOG=$T/logs/sweep_main.log
GUARD_LOG=$T/logs/autoshutdown.log
echo "guard armed $(date +%T)" >> $GUARD_LOG

DEADLINE=$(( $(date +%s) + 14400 ))   # 4h 上限
while true; do
  if grep -q "ALL GPU PIPELINE DONE" $LOG 2>/dev/null; then
    echo "pipeline done $(date +%T)" >> $GUARD_LOG; break
  fi
  if [ $(date +%s) -ge $DEADLINE ]; then
    echo "TIMEOUT 4h, force finish $(date +%T)" >> $GUARD_LOG; break
  fi
  sleep 60
done
sleep 10

# 产物备 OSS(小件, 几分钟): 扫描结果+各档适配器+英文转写
/root/autodl-tmp/nba_dl/venv/bin/python - << 'PYEOF' >> $GUARD_LOG 2>&1
import oss2, os, glob
env = dict(l.split('=',1) for l in open('/root/autodl-tmp/nba_dl/oss_env.local',encoding='utf-8')
           if '=' in l and not l.startswith('#'))
auth = oss2.Auth(env.get('OSS_ACCESS_KEY_ID', env.get('OSS_AK','')),
                 env.get('OSS_ACCESS_KEY_SECRET', env.get('OSS_SK','')))
bucket = oss2.Bucket(auth, 'https://oss-cn-beijing.aliyuncs.com', 'nba-aws')
files = (['/root/autodl-tmp/logs/sweep_eval_result.json', '/root/autodl-tmp/logs/best_lr.txt']
         + glob.glob('/root/autodl-tmp/runs/sweep_*/final/adapter_model.safetensors')
         + glob.glob('/root/autodl-tmp/runs/sweep_*/final/adapter_config.json')
         + glob.glob('/root/autodl-tmp/mm/en_md/*.md')
         + glob.glob('/root/autodl-tmp/datasets/pairs/en_asr/*.jsonl'))
n = 0
for f in files:
    if os.path.exists(f):
        key = 'kb/train_backup/' + f.replace('/root/autodl-tmp/', '')
        bucket.put_object_from_file(key, f); n += 1
print(f'[oss] backed {n}/{len(files)} files')
PYEOF

echo "shutting down $(date +%T)" >> $GUARD_LOG
sync
shutdown now
