#!/bin/bash
# Roboflow 导出轮询+下载（服务器端跑）
KEY=kCLFFWuHzDjOaGxI5imo
EP="https://api.roboflow.com/yolotest-lafak/opencv_abu/33/yolov11?api_key=$KEY"
for i in $(seq 1 30); do
  r=$(curl -s "$EP")
  link=$(echo "$r" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("link") or "")' 2>/dev/null)
  prog=$(echo "$r" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("progress","?"))' 2>/dev/null)
  echo "[$i] progress=$prog link=${link:0:40}"
  if [ -n "$link" ]; then
    curl -sL "$link" -o /root/autodl-tmp/ball_dataset.zip
    ls -lh /root/autodl-tmp/ball_dataset.zip
    echo EXPORT-DONE; exit 0
  fi
  sleep 30
done
echo EXPORT-TIMEOUT
