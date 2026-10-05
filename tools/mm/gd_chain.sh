#!/bin/bash
# 交锋场次线接力链: 等下载→逐场抽帧(35s)→等 sample 线 DONE→逐场标注→ALL_DONE
set -u
V=$HOME/nba-annot/gameday/videos
G=$HOME/nba-annot/gameday
LOG=$G/chain.log
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*" >> "$LOG"; }

VIDEOS="houdal_20260104_cctv_full_1080p.mp4 houdal_yt_qX5xc2oc7Fs.mp4 houdal_yt_hLOR44j2-Po.mp4 houdal_yt_zzBe3XfzUNI.mp4 houdal_yt_ZCHHFjj_WXQ.mp4"

# 1) 等下载完成
while ! grep -q DONE_ALL "$G/download.log" 2>/dev/null; do sleep 60; done
log "下载完成，开始抽帧"

# 2) 逐场抽帧: fps=1/35 → 重命名帧号=秒数((n-1)*35+1)
for f in $VIDEOS; do
  tag=$(echo "$f" | sed 's/^houdal_//; s/_full_1080p//; s/\.mp4$//')
  out="$G/$tag/frames"
  [ -f "$G/$tag/FRAMES_READY" ] && continue
  mkdir -p "$out" "$G/$tag/tmp"
  log "抽帧 $tag ..."
  ffmpeg -y -loglevel error -i "$V/$f" -an -vf fps=1/35 -q:v 2 "$G/$tag/tmp/f_%06d.jpg" 2>> "$G/ffmpeg_err.log"
  for p in "$G/$tag/tmp"/f_*.jpg; do
    [ -e "$p" ] || continue
    b=$(basename "$p" .jpg); n=${b#f_}; n=$((10#$n))
    sec=$(( (n-1)*35+1 ))
    mv "$p" "$out/frame_$(printf '%06d' "$sec").jpg"
  done
  cnt=$(ls "$out" | wc -l)
  if [ "$cnt" -gt 20 ]; then
    touch "$G/$tag/FRAMES_READY"; log "$tag 抽帧完成 $cnt 帧"
  else
    log "$tag 抽帧异常仅 $cnt 帧，不置 READY（保留现场待查）"
  fi
done
log "全部抽帧结束"

# 3) 等 sample 线完成(避免 API 并发叠加)
while [ ! -f "$HOME/nba-annot/sample_run/DONE" ]; do sleep 120; done
log "sample 线已完成，开始交锋线逐场标注"

# 4) 逐场标注(CCTV 场带已知日期赛果, 其余用通用背景)
python3 $HOME/nba-annot/framefeat_run.py --frames "$G/20260104_cctv/frames" --work "$G/20260104_cctv/run" \
  --game-desc "2026-01-04 火箭 vs 独行侠 常规赛交锋（CCTV 中文转播全场，赛果独行侠 110-104 火箭）" >> "$G/annotate.log" 2>&1
for tag in yt_qX5xc2oc7Fs yt_hLOR44j2-Po yt_zzBe3XfzUNI yt_ZCHHFjj_WXQ; do
  python3 $HOME/nba-annot/framefeat_run.py --frames "$G/$tag/frames" --work "$G/$tag/run" >> "$G/annotate.log" 2>&1
done
log "交锋线全部完成"
echo DONE > "$G/ALL_DONE"
