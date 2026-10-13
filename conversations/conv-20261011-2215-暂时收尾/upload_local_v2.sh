#!/bin/bash
# 本地 P1 v2: 分卷+直传混合(绕4G单文件限; Qwen 5分片20.8G剔除=ModelScope可重下,磁盘预算不够split)
set -x
export MSYS_NO_PATHCONV=1
BPC="/d/tools/baidupcs/BaiduPCS-Go-v4.0.2-windows-x64/BaiduPCS-Go.exe"
W=/d/tools/baidupcs
RECO="D:/Desktop/NBA AWS/artifacts/aws_recovery_1007/awsbatch"
cd /d/tools/baidupcs || exit 1

# 1) frames 打包(10724 jpg 小文件海)
tar -cf $W/frames_bundle.tar -C "$RECO" frames

# 2) 分卷(>4G 的 tar 包)
cd $W
split -b 3900M -d datasets_bundle.tar datasets_bundle.tar.vol-
split -b 3900M -d annot_dataset_bundle.tar annot_dataset_bundle.tar.vol-
ls -la $W/*.vol-* > $W/split_manifest_local.txt

# 3) 逐卷+直传大件(串行+间隔)
UP() { for try in 1 2 3; do "$BPC" upload "$1" /NBA-AWS-Archive/local/ -proc y && return 0; sleep 30; done; return 1; }

for f in $W/datasets_bundle.tar.vol-* $W/annot_dataset_bundle.tar.vol-* $W/frames_bundle.tar; do
  UP "$f"; sleep 5
done

UP "$RECO/media"
UP "$RECO/g2-other"
UP "$RECO/repo_snapshot"
UP "$RECO/autodl_archive"
UP "$RECO/proof"
UP "D:/Desktop/NBA AWS/videos/bili_up_tmp"

# model 段剔除 Qwen 大分片后直传(小权重)
mkdir -p $W/model_small
find "$RECO/model" -type f -size -4G -exec cp --parents {} $W/model_small/ \; 2>/dev/null || find "$RECO/model" -type f -size -4G | while read -r f; do rel="${f#$RECO/}"; mkdir -p "$W/model_small/$(dirname "$rel")"; cp "$f" "$W/model_small/$rel"; done
UP "$W/model_small"

# 根级 manifest
UP "D:/Desktop/NBA AWS/artifacts/aws_recovery_1007/recovery_manifest.json"

echo "P1V2_ALL_DONE" > $W/P1V2_DONE.flag
