#!/bin/bash
# 35048 v10: 全盘 34G 流式打包直传(仅剔 torch wheel 745M 可重下)
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/autodl-tmp/bpc_parts
mkdir -p $W
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1

$BPC mkdir /NBA-AWS-Archive/h800_35048

tar -cf - -C /root/autodl-tmp \
  --exclude='torch-2.5.1+cu121-cp310-cp310-linux_x86_64.whl' \
  . | split -b 3900M - $W/h80035048_archive.tar.part-

ls -la $W/h80035048_archive.tar.part-* > $W/h800_split_manifest.txt

for f in $W/h80035048_archive.tar.part-*; do
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/h800_35048/ && break
    sleep 30
  done
  sleep 5
done
echo ALL_DONE > $W/V10_DONE.flag
