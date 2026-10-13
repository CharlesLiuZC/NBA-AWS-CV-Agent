#!/bin/bash
# 4090 P0 v4: tar|split 分卷直传(修 cd bug 版)
set -x
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/baidupcs
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1

$BPC mkdir /NBA-AWS-Archive/4090_24485_tars

tar -cf - -C /root/autodl-tmp match_videos_20261009 | split -b 3900M - $W/match_videos.tar.part-
tar -cf - -C /root/autodl-tmp houdal_20261009 | split -b 3900M - $W/houdal.tar.part-
ls -la $W/*.part-* > $W/split_manifest.txt

for f in $W/match_videos.tar.part-* $W/houdal.tar.part-*; do
  for try in 1 2 3; do
    $BPC upload "$f" /NBA-AWS-Archive/4090_24485_tars/ -proc y && break
    sleep 30
  done
  sleep 5
done
echo "P0V4_ALL_DONE" > $W/P0V4_DONE.flag
