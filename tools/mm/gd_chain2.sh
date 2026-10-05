#!/bin/bash
# 交锋场次线接力链 v2(2026-10-05 23:0x 修正):
#   身份甄别后只标 3 场真交锋——11-04 全场 / 12-07 全场 / 42min 浓缩;
#   跳过 20260104_cctv(实为 02/01 重复)与 yt_qX5xc2oc7Fs(实为 HOUvs掘金,超范围)。
# 流程: 抽帧(幂等,FRAMES_READY 跳过) → 等 sample 线 DONE → 逐场标注 → ALL_DONE
set -u
V=$HOME/nba-annot/gameday/videos
G=$HOME/nba-annot/gameday
LOG=$G/chain2.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> "$LOG"; }

# 仅 3 场真交锋
declare -A FILES=( [20251104_full]="houdal_yt_zzBe3XfzUNI.mp4" [20251207_full]="houdal_yt_ZCHHFjj_WXQ.mp4" [0101_42min]="houdal_yt_hLOR44j2-Po.mp4" )
ORDER="20251104_full 0101_42min 20251207_full"

# 1) 等下载完成(冗余保险,当前已完成)
while ! grep -q DONE_ALL "$G/download.log" 2>/dev/null; do sleep 60; done

# 2) 抽帧(35s, 帧号=秒)
for tag in $ORDER; do
  f=${FILES[$tag]}
  out="$G/$tag/frames"
  [ -f "$G/$tag/FRAMES_READY" ] && continue
  mkdir -p "$out" "$G/$tag/tmp"
  log "抽帧 $tag ($f) ..."
  ffmpeg -y -loglevel error -i "$V/$f" -an -vf fps=1/35 -q:v 2 "$G/$tag/tmp/f_%06d.jpg" 2>> "$G/ffmpeg_err.log"
  for p in "$G/$tag/tmp"/f_*.jpg; do
    [ -e "$p" ] || continue
    b=$(basename "$p" .jpg); n=${b#f_}; n=$((10#$n))
    sec=$(( (n-1)*35+1 ))
    mv "$p" "$out/frame_$(printf '%06d' "$sec").jpg"
  done
  cnt=$(ls "$out" | wc -l)
  if [ "$cnt" -gt 15 ]; then
    touch "$G/$tag/FRAMES_READY"; log "$tag 抽帧完成 $cnt 帧"
  else
    log "$tag 抽帧异常仅 $cnt 帧，不置 READY"
  fi
done
log "抽帧全部结束"

# 3) 等 sample 线完成(避免 API 并发叠加)
while [ ! -f "$HOME/nba-annot/sample_run/DONE" ]; do sleep 120; done
log "sample 线已完成，开始交锋线逐场标注"

# 4) 逐场标注(带日期背景)
python3 $HOME/nba-annot/framefeat_run.py --frames "$G/20251104_full/frames" --work "$G/20251104_full/run" \
  --game-desc "2025-11-04 火箭 vs 独行侠 常规赛交锋（NBA Full Game 英文转播全场, 123 分钟）" >> "$G/annotate.log" 2>&1
log "20251104_full 标注退出"
python3 $HOME/nba-annot/framefeat_run.py --frames "$G/0101_42min/frames" --work "$G/0101_42min/run" \
  --game-desc "火箭 vs 独行侠 交锋 42 分钟浓缩集锦（标题 Jan 1, 2025, 疑为 01-04 场浓缩; material_type 如实标 highlights, 浓缩剪辑段在 note 注明）" >> "$G/annotate.log" 2>&1
log "0101_42min 标注退出"
python3 $HOME/nba-annot/framefeat_run.py --frames "$G/20251207_full/frames" --work "$G/20251207_full/run" \
  --game-desc "2025-12-07 火箭 vs 独行侠 常规赛交锋（NBA LIVE 英文转播全场, 144 分钟）" >> "$G/annotate.log" 2>&1
log "20251207_full 标注退出"
log "交锋线全部完成"
echo DONE > "$G/ALL_DONE"
