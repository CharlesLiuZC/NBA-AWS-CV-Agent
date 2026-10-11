#!/bin/bash
# H800(westb:42877) 数据资产全量归档上 AWS S3 —— 幂等可重启 v2:
# 每 phase 尝试前重读凭证(守护30分钟刷新env文件), 失败自动重试一次。
source /root/.aws_bj_env
AWS=/root/miniconda3/bin/aws
DST=s3://nba-hackathon-489230204058-team41/h800-westb-42877
LOG=/root/autodl-tmp/logs/aws_archive_upload.log
MARK=/root/autodl-tmp/logs/archive_markers
mkdir -p "$MARK"
exec >> "$LOG" 2>&1
set -x
date; echo "=== archive upload v2 (re)start pid=$$ ==="

phase() {
  local name="$1" src="$2" dst="$3"; shift 3
  if [ -f "$MARK/$name.done" ]; then echo "SKIP $name (done)"; return 0; fi
  date; echo "PHASE START $name: $src"
  source /root/.aws_bj_env
  if $AWS s3 sync "$src" "$DST/$dst" --region us-east-1 --no-progress "$@"; then
    date; echo "PHASE DONE $name"; touch "$MARK/$name.done"; return 0
  fi
  date; echo "PHASE RETRY $name after 30s (fresh credentials)"
  sleep 30; source /root/.aws_bj_env
  if $AWS s3 sync "$src" "$DST/$dst" --region us-east-1 --no-progress "$@"; then
    date; echo "PHASE DONE(retry) $name"; touch "$MARK/$name.done"; return 0
  fi
  date; echo "PHASE FAIL $name (guardian will restart)"
  return 1
}

phase datasets      /root/autodl-tmp/datasets               datasets
phase basketjev_mdl /root/autodl-tmp/basketjev              basketjev
phase v9            /root/autodl-tmp/v9                     v9 --exclude '.quarantine/*'
phase runs          /root/autodl-tmp/runs                   runs
phase runs_7m       /root/autodl-tmp/runs_7m                runs_7m
phase laya          /root/autodl-tmp/laya-basketball-v1-clean laya-basketball-v1-clean
phase mig4090       /root/autodl-tmp/mig4090                mig4090
phase ab_trackers   /root/autodl-tmp/ab/trackers            ab_trackers
phase repo          /root/basketjev_repo                    basketjev_repo
mkdir -p /tmp/root_scripts && cp /root/*.sh /root/*.py /tmp/root_scripts/ 2>/dev/null
phase root_scripts  /tmp/root_scripts                       root_scripts

if ls "$MARK"/datasets.done "$MARK"/basketjev_mdl.done "$MARK"/v9.done "$MARK"/runs.done \
     "$MARK"/runs_7m.done "$MARK"/laya.done "$MARK"/mig4090.done "$MARK"/ab_trackers.done \
     "$MARK"/repo.done "$MARK"/root_scripts.done > /dev/null 2>&1; then
  date; echo "ALL_DONE"
  date > /root/autodl-tmp/logs/ARCHIVE_DONE.flag
  source /root/.aws_bj_env
  $AWS s3 cp /root/autodl-tmp/logs/aws_archive_upload.log "$DST/_upload_log.txt" --region us-east-1 || true
else
  date; echo "INCOMPLETE — guardian will restart"
fi
