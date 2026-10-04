# -*- coding: utf-8 -*-
"""fix-asr 断点续跑(本地): 跳过 partial 已完成的前 N 段, 5.3-flash ×并发 补齐至全量
用法: python fix_asr_resume.py --orig cloud_pairs/cctv_dal_hou_asr.jsonl \
        --partial cloud_pairs/asr_fixed.jsonl --out cloud_pairs/asr_fixed.jsonl --concurrency 7"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pre_annotate import FIX_PROMPT, call  # 复用提示词与双通道路由


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--partial", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="glm-5.3-flash")
    ap.add_argument("--concurrency", type=int, default=7)
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.orig, encoding="utf-8") if l.strip()]
    done_rows = [json.loads(l) for l in open(a.partial, encoding="utf-8-sig") if l.strip()]
    n_done = len(done_rows)
    todo = rows[n_done:]
    print(f"原始 {len(rows)} 段, 断点已完成 {n_done}, 待补 {len(todo)}", flush=True)
    if not todo:
        print("无待补段"); return
    texts = [r["text"] for r in rows]

    def one(j):
        i = n_done + j
        prev_t = texts[i - 1][:40] if i > 0 else "(无)"
        next_t = texts[i + 1][:40] if i + 1 < len(texts) else "(无)"
        return call(a.model, FIX_PROMPT.format(text=texts[i], prev=prev_t, next=next_t))

    out = open(a.out, "a", encoding="utf-8")
    fixed = junk = err = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
        for j, res in enumerate(ex.map(one, range(len(todo)))):
            r = todo[j]
            rec = dict(r)
            if isinstance(res, dict) and "error" not in res:
                if res.get("junk"):
                    junk += 1
                    rec["junk"] = True
                else:
                    rec["text"] = res.get("text", r["text"])
                    rec["fix_note"] = res.get("fix_note", "")
                    if rec["text"] != r["text"]:
                        fixed += 1
            else:
                err += 1
                rec["fix_error"] = str(res)[:80] if res else "empty"
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if (j + 1) % 100 == 0:
                out.flush()
                rate = (j + 1) / (time.time() - t0)
                print(f"[{j+1}/{len(todo)}] 修复{fixed} 废段{junk} 错{err} {rate:.1f}段/s", flush=True)
    out.flush(); out.close()
    print(f"补跑完成: 新增{len(todo)}(修复{fixed} 废段{junk} 错{err}) → 全量 {n_done + len(todo)} 段", flush=True)


if __name__ == "__main__":
    main()
