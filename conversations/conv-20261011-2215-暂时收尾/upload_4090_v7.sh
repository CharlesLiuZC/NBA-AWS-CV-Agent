#!/bin/bash
# 4090 v7: 无 -proc 参数, 直传现成分卷
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1
for f in /root/autodl-tmp/bpc_parts/*.part-*; do
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/4090_24485_tars/ && break
    sleep 30
  done
  sleep 5
done
echo ALL_DONE > /root/autodl-tmp/bpc_parts/P0V7_DONE.flag
