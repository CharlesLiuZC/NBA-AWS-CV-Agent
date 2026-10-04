#!/bin/bash
# 本地 V3 数据链(主Agent 第18轮) — event-cand→fix-asr断点续跑→mm_pairs重建→xcheck
# 任一时刻单 GLM 消费者; 全部产出落 tools/mm/cloud_pairs/
cd "$(dirname "$0")"
PY="/c/Users/Charles/AppData/Local/Programs/Python/Python312/python.exe"
export PYTHONIOENCODING=utf-8
if [ -z "$ZHIPU_API_KEY" ]; then
  export ZHIPU_API_KEY=$(powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('ZHIPU_API_KEY','User')" | tr -d '\r')
fi
echo "=== LOCAL CHAIN START $(date) KEY=${ZHIPU_API_KEY:0:8}... ==="

echo "--- [1/4] event-cand (tags_53_local, ~5min) ---"
[ -f cloud_pairs/event_cand.jsonl ] && mv cloud_pairs/event_cand.jsonl cloud_pairs/event_cand_v46.bak.jsonl
"$PY" pre_annotate.py event-cand --tags tags_53_local.jsonl --out cloud_pairs/event_cand.jsonl --model glm-5.3-flash

echo "--- [2/4] fix-asr 断点续跑 (436→4665, ~60min) ---"
"$PY" fix_asr_resume.py --orig cloud_pairs/cctv_dal_hou_asr.jsonl --partial cloud_pairs/asr_fixed.jsonl --out cloud_pairs/asr_fixed.jsonl --model glm-5.3-flash --concurrency 7

echo "--- [3/4] mm_pairs 重建 (纯本地) ---"
"$PY" mm_align.py --asr cloud_pairs/asr_fixed.jsonl --para cloud_pairs/cctv_dal_hou_para.jsonl \
  --tags tags_53_local.jsonl --events ../../artifacts/runs/20261002-164143-0362da728ad6/events.json \
  --out cloud_pairs/mm_pairs_v53.jsonl

echo "--- [4/4] xcheck 一致性审查 (~30min) ---"
"$PY" pre_annotate.py cross-check --pairs cloud_pairs/mm_pairs_v53.jsonl --out cloud_pairs/xcheck_v53.jsonl --model glm-5.3-flash

echo "=== LOCAL CHAIN ALL-DONE $(date) ==="
