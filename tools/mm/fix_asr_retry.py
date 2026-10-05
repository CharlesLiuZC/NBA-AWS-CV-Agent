# -*- coding: utf-8 -*-
"""fix-asr 错误重试 pass: 对 fix_error 段重跑 5.3-flash, 原位更新(失败的保留错误标记但计数)"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pre_annotate import FIX_PROMPT, call

PAIRS = Path("cloud_pairs")
rows = [json.loads(l) for l in open(PAIRS / "asr_fixed.jsonl", encoding="utf-8-sig") if l.strip()]
orig = [json.loads(l) for l in open(PAIRS / "cctv_dal_hou_asr.jsonl", encoding="utf-8") if l.strip()]
err_idx = [i for i, r in enumerate(rows) if r.get("fix_error")]
print(f"待重试 {len(err_idx)} 段", flush=True)


def one(i):
    prev_t = rows[i - 1].get("text", "")[:40] if i > 0 else "(无)"
    next_t = rows[i + 1].get("text", "")[:40] if i + 1 < len(rows) else "(无)"
    return call("glm-5.3-flash", FIX_PROMPT.format(text=orig[i]["text"], prev=prev_t, next=next_t))


fixed = still = 0
t0 = time.time()
with ThreadPoolExecutor(max_workers=3) as ex:
    for k, res in zip(err_idx, ex.map(one, err_idx)):
        if isinstance(res, dict) and "error" not in res and res.get("text"):
            if res.get("junk"):
                rows[k]["junk"] = True
                rows[k].pop("fix_error", None)
                junk = True
            else:
                rows[k]["text"] = res["text"]
                rows[k]["fix_note"] = res.get("fix_note", "")
                rows[k].pop("fix_error", None)
            fixed += 1
        else:
            still += 1
        if (fixed + still) % 50 == 0:
            print(f"[{fixed+still}/{len(err_idx)}] 成功{fixed} 仍败{still} {time.time()-t0:.0f}s", flush=True)
with open(PAIRS / "asr_fixed.jsonl", "w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"重试完成: 成功{fixed} 仍败{still} → 全量 {len(rows)} 段落盘", flush=True)
