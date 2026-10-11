#!/bin/bash
# 4090(westb:24485) 复活守望+自动发车渲染:SSH 通了就检查 FA2/启动 omni_tts_hero_4090.py
SSH="ssh -i $HOME/.ssh/id_h800_basketjev -p 24485 -o StrictHostKeyChecking=no -o ConnectTimeout=12 root@connect.westb.seetacloud.com"
for i in $(seq 1 60); do
  R=$(timeout 25 $SSH "echo ALIVE" 2>&1 | tail -1)
  if [ "$R" = "ALIVE" ]; then
    echo "[$(date +%H:%M:%S)] instance back, checking FA2 + launching render"
    timeout 60 $SSH 'ls /root/autodl-tmp/fa2target/flash_attn/__init__.py >/dev/null 2>&1 && echo FA2_READY || echo FA2_MISSING; ls /root/autodl-tmp/nba/omni_tts_hero_4090.py /root/autodl-tmp/nba/script.json >/dev/null 2>&1 && echo SCRIPTS_OK || echo SCRIPTS_MISSING; pgrep -af omni_tts_hero_4090 | grep -v grep || true'
    timeout 60 $SSH 'cd /root/autodl-tmp/nba && nohup bash -c "PYTHONPATH=/root/autodl-tmp/fa2target /root/miniconda3/envs/yolo/bin/python omni_tts_hero_4090.py script.json omni_tts_hero_out" > omni_tts_hero.log 2>&1 & echo LAUNCHED'
    exit 0
  fi
  echo "[$(date +%H:%M:%S)] still down (try $i)"
  sleep 120
done
echo "instance never came back in watch window"
exit 1
