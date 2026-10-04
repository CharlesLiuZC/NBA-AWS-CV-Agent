#!/bin/bash
# retag53 总链接管发车(主Agent 第13轮) — 顺序执行,单 GLM 消费者
cd /root/autodl-tmp/mm

KEY=$(grep -oP "ZHIPU_API_KEY=\K\S+" ~/.bashrc)
PY=/root/miniconda3/bin/python
LOG=/root/autodl-tmp/mm/preannot.log
echo "=== CHAIN2 START $(date) ===" >> $LOG

# 0) omni2 状态快照(顺带)
cp /root/autodl-tmp/logs/omni_status.json /root/autodl-tmp/logs/omni2_snapshot_$(date +%H%M).json 2>/dev/null

# 1) event-cand: 新 tags_53_local, 旧产出备份后重建(flash 跑量,~4min)
mv /root/autodl-tmp/datasets/pairs/event_cand.jsonl /root/autodl-tmp/datasets/pairs/event_cand_v46.bak.jsonl 2>/dev/null
ZHIPU_API_KEY=$KEY PYTHONIOENCODING=utf-8 $PY pre_annotate.py event-cand \
  --tags tags_53_local.jsonl --out ../datasets/pairs/event_cand.jsonl \
  --model glm-5.3-flash >> $LOG 2>&1

# 2) fix-asr 全量: 5.3-flash ×7, 增量落盘(旧436段存档)
cp /root/autodl-tmp/datasets/pairs/asr_fixed.jsonl /root/autodl-tmp/datasets/pairs/asr_fixed_partial436.bak.jsonl 2>/dev/null
ZHIPU_API_KEY=$KEY PYTHONIOENCODING=utf-8 $PY pre_annotate.py fix-asr \
  --asr ../datasets/pairs/cctv_dal_hou_asr.jsonl --out ../datasets/pairs/asr_fixed.jsonl \
  --model glm-5.3-flash --concurrency 7 >> $LOG 2>&1

# 3) mm_pairs 重建: asr_fixed × para × tags_53_local × CV事件
ZHIPU_API_KEY=$KEY PYTHONIOENCODING=utf-8 $PY mm_align.py \
  --asr ../datasets/pairs/asr_fixed.jsonl --para ../datasets/pairs/cctv_dal_hou_para.jsonl \
  --tags tags_53_local.jsonl --events cv_events.json \
  --out ../datasets/pairs/mm_pairs.jsonl >> $LOG 2>&1

# 4) xcheck: 新 mm_pairs 一致性审查(flash 跑量)
mv /root/autodl-tmp/datasets/pairs/xcheck.jsonl /root/autodl-tmp/datasets/pairs/xcheck_v46.bak.jsonl 2>/dev/null
ZHIPU_API_KEY=$KEY PYTHONIOENCODING=utf-8 $PY pre_annotate.py cross-check \
  --pairs ../datasets/pairs/mm_pairs.jsonl --out ../datasets/pairs/xcheck.jsonl \
  --model glm-5.3-flash >> $LOG 2>&1

echo "=== CHAIN2 ALL-DONE $(date) ===" >> $LOG
