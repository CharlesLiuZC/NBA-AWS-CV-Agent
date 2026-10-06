#!/bin/bash
# v5 混合训练链: 数据组装(中文4089主导+英文副语言2000采样)→v4热启动退火→双评估→ALL-DONE
set -u
T=/root/autodl-tmp
PO=$T/venv_omni/bin/python
echo "=== BOOT4 START $(date +%T) ==="

echo "--- [1/3] v5 数据组装 (zh 4089 + en 2000 采样, seed42) ---"
$PO - << 'PYEOF' > $T/logs/v5_build.log 2>&1
import json, glob, random
random.seed(42)
zh = [json.loads(l) for l in open('/root/autodl-tmp/datasets/pairs/v4_anneal_train.jsonl', encoding='utf-8') if l.strip()]
segs = []
for f in glob.glob('/root/autodl-tmp/datasets/pairs/en_para/*.jsonl'):
    for l in open(f, encoding='utf-8'):
        if l.strip():
            try: segs.append(json.loads(l).get('text',''))
            except Exception: pass
sents = []
for s in segs:
    for sent in re.split(r'(?<=[.!?])\s+', s) if (re := __import__('re')) else []:
        sent = sent.strip()
        if len(sent) > 40: sents.append(sent)
random.shuffle(sents); sents = sents[:2000]
en = [{"instruction": "篮球解说任务。按副语言条件 [language=en][style=broadcast] 生成一句英文篮球解说(输出以条件标签开头):",
       "output": f"[language=en] {s}", "frame": None} for s in sents]
mix = zh + en; random.shuffle(mix)
with open('/root/autodl-tmp/datasets/pairs/v5_train.jsonl', 'w', encoding='utf-8') as f:
    for d in mix: f.write(json.dumps(d, ensure_ascii=False) + '\n')
print(f"v5_train: zh={len(zh)} en={len(en)} total={len(mix)}")
PYEOF
cat $T/logs/v5_build.log

echo "--- [2/3] v5 训练 (v4热启动 x 5e-5 x cosine x 1ep) ---"
$PO $T/train_omni_lora.py --no-quant --data $T/datasets/pairs/v5_train.jsonl \
  --epochs 1 --lr 5e-5 --cosine --init-adapter $T/runs/omni_lora_v4/final \
  --out $T/runs/omni_lora_v5 > $T/logs/v5_train.log 2>&1
V5=$T/runs/omni_lora_v5/final
ls $V5 || echo "WARN: v5 final 缺失"

echo "--- [3/3] v5 双评估 (锁定场 vs v4基线42.1 / 干净域 vs 43.6) ---"
[ -f $T/eval_v4.py ] && sed -e "s|runs/omni_lora_v4/final|runs/omni_lora_v5/final|" \
    -e "s|'track':'eval_v4'|'track':'eval_v5'|" $T/eval_v4.py > $T/eval_v5.py
$PO $T/eval_v5.py 2>&1 | tail -1 | tee $T/logs/v5_eval_result.txt
[ -f $T/eval_v4onv1.py ] && sed -e "s|runs/omni_lora_v4/final|runs/omni_lora_v5/final|" \
    -e "s|'track':'eval_v4onv1'|'track':'eval_v5onv1'|" $T/eval_v4onv1.py > $T/eval_v5onv1.py
$PO $T/eval_v5onv1.py 2>&1 | tail -1 | tee -a $T/logs/v5_eval_result.txt

echo "=== BOOT4 ALL-DONE $(date +%T) ==="
