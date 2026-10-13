#!/bin/bash
# westc:33115 v9: 132G 精选清单流式打包直传(剔 venv×3/models/frames解压目录)
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/autodl-tmp/bpc_parts
mkdir -p $W
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1

$BPC mkdir /NBA-AWS-Archive/westc_33115

tar -cf - -C /root/autodl-tmp \
  nba_aws runs nba_frames.tar.gz data nba_dl en_archive.tar.gz rf \
  | split -b 3900M - $W/westc_archive.tar.part-

ls -la $W/westc_archive.tar.part-* > $W/westc_split_manifest.txt

for f in $W/westc_archive.tar.part-*; do
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/westc_33115/ && break
    sleep 30
  done
  sleep 5
done
echo ALL_DONE > $W/V9_DONE.flag
