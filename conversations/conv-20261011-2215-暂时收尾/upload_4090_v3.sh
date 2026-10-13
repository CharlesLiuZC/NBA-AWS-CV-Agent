#!/bin/bash
# 4090 P0 v3: tar|split 分卷直传(绕4G单文件限+绕目录递归频控)
set -x
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/baidupcs
mkdir -p /NBA-AWS-Archive-x 2>/dev/null
cd $BPC/.. || exit 1
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64

$BPC mkdir /NBA-AWS-Archive/4090_24485_tars

# 打包+分卷(流式,省临时盘)
tar -cf - -C /root/autodl-tmp match_videos_20261009 | split -b 3900M - $W/match_videos.tar.part-
tar -cf - -C /root/autodl-tmp houdal_20261009 | split -b 3900M - $W/houdal.tar.part-
ls -la $W/*.part-* >> $W/split_manifest.txt

# 逐卷上传(串行+间隔,防频控)
for f in $W/match_videos.tar.part-* $W/houdal.tar.part-*; do
  for try in 1 2 3; do
    $BPC upload "$f" /NBA-AWS-Archive/4090_24485_tars/ && break
    sleep 30
  done
  sleep 5
done
echo "P0V3_ALL_DONE" > $W/P0V3_DONE.flag
