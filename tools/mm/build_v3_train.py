# -*- coding: utf-8 -*-
"""mm_pairs_v53 → v3 训练对(Omni 格式)

输入: cloud_pairs/mm_pairs_v53.jsonl (chain_local_rest.sh 阶段3产物:
      text × para 副语言 × 5.3 干净画面标签 × cv 事件, consistency 分级)
输出: v3_train.jsonl / v3_val.jsonl (95/5, 按时间块切防泄漏)
      每行: {instruction, output, frame, audio_t0, audio_t1, meta}
      - instruction: 比赛语境+画面标签+[emotion][rate][pause] 条件(与 v1/v2 模板同构)
      - output: 条件标签+解说词
      - frame/audio_*: 多模态训练 collator 的挂点(文本训练可忽略)
用法: python build_v3_train.py [--pairs cloud_pairs/mm_pairs_v53.jsonl]
"""
import argparse
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def cond_tags(r: dict) -> str:
    emo = (r.get("tone") or r.get("emotion") or "neutral").replace("tone=", "")
    rate = r.get("rate_bin") or r.get("rate") or ""
    pause = r.get("pause_bin") or ""
    parts = [f"[emotion={emo}]"]
    if rate:
        parts.append(f"[rate={rate}]")
    if pause:
        parts.append(f"[pause={pause}]")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", default=str(HERE / "cloud_pairs" / "mm_pairs_v53.jsonl"))
    ap.add_argument("--out-train", default=str(HERE / "cloud_pairs" / "v3_train.jsonl"))
    ap.add_argument("--out-val", default=str(HERE / "cloud_pairs" / "v3_val.jsonl"))
    ap.add_argument("--consistency", default="high,mid", help="采纳的一致性档(逗号分隔)")
    ap.add_argument("--val-frac", type=float, default=0.05)
    args = ap.parse_args()

    keep = set(args.consistency.split(","))
    rows = []
    dropped = {"consistency": 0, "junk": 0}
    for line in open(args.pairs, encoding="utf-8"):
        r = json.loads(line)
        if r.get("consistency") not in keep:
            dropped["consistency"] += 1
            continue
        if r.get("junk") or r.get("is_junk"):
            dropped["junk"] += 1
            continue
        rows.append(r)

    # 时间块切分: 按 10 分钟块分桶再抽样, 同块不跨 train/val(防上下文泄漏)
    rows.sort(key=lambda r: r.get("t_start", r.get("start", 0)))
    blocks = {}
    for r in rows:
        b = int(r.get("t_start", r.get("start", 0)) // 600)
        blocks.setdefault(b, []).append(r)
    random.seed(42)
    val_blocks = set(random.sample(list(blocks), max(1, int(len(blocks) * args.val_frac))))
    train, val = [], []
    for b, items in blocks.items():
        (val if b in val_blocks else train).extend(items)

    def convert(r):
        t0 = r.get("t_start", r.get("start", 0))
        mm, ss = int(t0 // 60), int(t0 % 60)
        prev = (r.get("prev_text") or r.get("context") or "(开场)")[-30:]
        scene = ""
        if r.get("scene"):
            s = r["scene"]
            scene = f"画面:{s.get('shot_type','?')}/{s.get('action','?')}/{s.get('court_zone','?')}. "
        cond = cond_tags(r)
        inst = (f"比赛解说任务。比赛时间 {mm:02d}:{ss:02d}，前文:{prev}。{scene}"
                f"按副语言条件 {cond} 生成下一句中文篮球解说(输出以条件标签开头):")
        return {"instruction": inst, "output": f"{cond} {r.get('text','')}",
                "frame": r.get("frame"), "audio_t0": r.get("t_start"), "audio_t1": r.get("t_end"),
                "meta": {"consistency": r.get("consistency"), "src": "mm_pairs_v53"}}

    with open(args.out_train, "w", encoding="utf-8") as f:
        for r in train:
            f.write(json.dumps(convert(r), ensure_ascii=False) + "\n")
    with open(args.out_val, "w", encoding="utf-8") as f:
        for r in val:
            f.write(json.dumps(convert(r), ensure_ascii=False) + "\n")
    print(f"v3 对: train={len(train)} val={len(val)} "
          f"(丢弃: 一致性{dropped['consistency']} 废段{dropped['junk']})")


if __name__ == "__main__":
    main()
