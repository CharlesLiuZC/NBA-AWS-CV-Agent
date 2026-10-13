#!/bin/bash
# westc v9b 救援: 上传已有24卷(跳过可疑尾卷) -> 删卷腾空间 -> 剩余源二批打包上传
BPC=/root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64/BaiduPCS-Go
W=/root/autodl-tmp/bpc_parts
cd /root/baidupcs/BaiduPCS-Go-v4.0.2-linux-amd64 || exit 1

# part-ae 尾卷字节数不足 3900M = 打包中断的截断卷, 不传(源目录还在,二批重打)
SAFE=4089446400
for f in $W/westc_archive.tar.part-*; do
  sz=$(stat -c%s "$f")
  if [ "$sz" -ne "$SAFE" ] && [ "$f" != "$(ls $W/westc_archive.tar.part-* | tail -1)" ]; then
    echo "SKIP_ODD $f $sz"
    continue
  fi
  if [ "$sz" -lt "$SAFE" ]; then echo "SKIP_TRUNCATED $f $sz"; continue; fi
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/westc_33115/ && break
    sleep 30
  done
  rm -f "$f"
  sleep 5
done
df -h /root/autodl-tmp | tail -1

# 二批: 剩余源(nba_frames 解压目录 + data + nba_dl + en_archive + rf)
tar -cf - -C /root/autodl-tmp nba_frames data nba_dl en_archive.tar.gz rf \
  | split -b 3900M - $W/westc_batch2.tar.part-

for f in $W/westc_batch2.tar.part-*; do
  for try in 1 2 3; do
    "$BPC" upload "$f" /NBA-AWS-Archive/westc_33115/ && break
    sleep 30
  done
  rm -f "$f"
  sleep 5
done
echo ALL_DONE > $W/V9B_DONE.flag
