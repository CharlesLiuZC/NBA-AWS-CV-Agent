#!/bin/bash
# Hermes ← AutoDL(无卡) 分块拉帧: 断点安全(存在即跳过), 完成后 touch FRAMES_READY
set -u
SRC_HOST="-p 33115 root@connect.westc.seetacloud.com"
SRC_DIR="/root/autodl-tmp/nba_frames/2026-02-01_独行侠vs火箭/sample"
DST="$HOME/nba-annot/sample_frames"
LIST="$HOME/nba-annot/sample_run/remote_list.txt"
CHUNK=400
mkdir -p "$DST" "$HOME/nba-annot/sample_run"
ssh $SRC_HOST "ls '$SRC_DIR'" | sort > "$LIST"
TOTAL=$(wc -l < "$LIST")
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
while true; do
  ls "$DST" 2>/dev/null | sort > /tmp/local_list.txt
  MISSING=$(comm -13 /tmp/local_list.txt "$LIST")
  N=$(echo -n "$MISSING" | grep -c . || true)
  [ "$N" -eq 0 ] && break
  log "缺 $N/$TOTAL 帧, 分块拉取 (chunk=$CHUNK)"
  echo -n "$MISSING" | head -n "$CHUNK" > /tmp/chunk.txt
  OK=0
  for att in 1 2 3; do
    ssh $SRC_HOST "cd '$SRC_DIR' && tar czf - -T /dev/stdin" < /tmp/chunk.txt | tar xzf - -C "$DST" 2>>"$HOME/nba-annot/sample_run/pull_err.log" && { OK=1; break; }
    log "chunk 失败 att$att, 15s 重试"; sleep 15
  done
  [ "$OK" -eq 0 ] && { log "chunk 三次失败, 退出(重跑本脚本可续)"; exit 1; }
done
COUNT=$(ls "$DST" | wc -l)
log "拉帧完成: $COUNT/$TOTAL"
[ "$COUNT" -eq "$TOTAL" ] && touch "$HOME/nba-annot/sample_run/FRAMES_READY" && log "FRAMES_READY 已置位" || log "数量不符, 不置 READY"
