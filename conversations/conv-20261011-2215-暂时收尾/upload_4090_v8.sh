#!/bin/bash
# 4090 v8: nba 91G 剔除可重下段后流式 tar|split 直传(~48G)
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/autodl-tmp/bpc_parts
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1

$BPC mkdir /NBA-AWS-Archive/4090_24485_nba

tar -cf - -C /root/autodl-tmp \
  --exclude='nba/soccernet_reid' \
  --exclude='nba/ext_repos' \
  nba | split -b 3900M - $W/nba_archive.tar.part-

ls -la $W/nba_archive.tar.part-* > $W/nba_split_manifest.txt

for f in $W/nba_archive.tar.part-*; do
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/4090_24485_nba/ && break
    sleep 30
  done
  sleep 5
done
echo ALL_DONE > $W/P0V8_DONE.flag
