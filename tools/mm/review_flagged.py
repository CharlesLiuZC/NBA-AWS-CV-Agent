#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""flagged 帧复核臂（质量四层门第②层执行者）
读 flagged 清单(每行一个 frame_NNNNNN.jpg)，带原标注重读 qwen3-vl-plus，
只修正 game/节次/比分/回放判定，输出 results_review.jsonl。
用法: python3 review_flagged.py --frames <dir> --flagged <list.txt> --prior <results.jsonl> --work <dir>
"""
import argparse
import base64
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

SYSTEM = "你是 NBA 画面标注质检复核员。只输出一个 JSON 对象，不要 markdown、不要解释。"

PROMPT = """复核这张比赛帧的标注。这是初标（可能把【回放横幅/全场比分/广告牌】误读为当前比分，或把回放时刻误判为当前节次）。
【比赛背景】{desc}
【初标 JSON】
{prior}

任务：①只重新判读 game.quarter / game.game_clock / game.score / game.note 与 material_type/possession 的明显错误；②记分牌不可见时 game 一律 unknown，不许沿用回放横幅数字；③其余字段（players/features/teacher/ball）原样保留；④confidence 若修正则调高。
输出完整 kb.framefeat.v1 JSON（含全部字段）。"""


def log(m):
    print(f"[{datetime.now().strftime('%m-%d %H:%M:%S')}] {m}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--flagged", required=True)
    ap.add_argument("--prior", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--desc", default="2026-02-01 火箭111-107独行侠（02/01 场）或交锋场，以画面为准")
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    env = {}
    for ln in open(os.path.expanduser("~/nba-annot/bailian_env.local"), encoding="utf-8"):
        if "=" in ln and not ln.startswith("#"):
            k, v = ln.split("=", 1)
            env[k.strip()] = v.strip()
    key, base = env["BAILIAN_API_KEY"], env["BAILIAN_OPENAI"].rstrip("/")
    prior = {}
    for ln in open(a.prior, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            try:
                d = json.loads(ln)
                prior[d.get("frame")] = d
            except Exception:
                pass
    flagged = [l.strip() for l in open(a.flagged, encoding="utf-8")
               if l.strip().endswith(".jpg")]
    out = os.path.join(a.work, "results_review.jsonl")
    done = set()
    if os.path.exists(out):
        for ln in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(ln)["frame"])
            except Exception:
                pass
    todo = [f for f in flagged if f not in done and os.path.exists(os.path.join(a.frames, f))]
    log(f"复核队列 {len(todo)}/{len(flagged)} (done={len(done)})")
    lock = threading.Lock()
    stat = {"ok": 0, "fail": 0}

    def one(fname):
        with open(os.path.join(a.frames, fname), "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        p = prior.get(fname, {})
        prompt = PROMPT.replace("{desc}", a.desc).replace(
            "{prior}", json.dumps(p, ensure_ascii=False)[:3000])
        body = json.dumps({"model": "qwen3-vl-plus", "max_tokens": 2500, "temperature": 0.1,
                           "messages": [{"role": "system", "content": SYSTEM},
                                        {"role": "user", "content": [
                                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                                            {"type": "text", "text": prompt}]}]}).encode()
        req = urllib.request.Request(base + "/chat/completions", data=body, headers={
            "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        obj = None
        for att in range(4):
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    txt = json.loads(r.read())["choices"][0]["message"].get("content", "") or ""
                m = re.search(r"\{.*\}", txt, re.S)
                if m:
                    obj = json.loads(m.group(0))
                    break
            except urllib.error.HTTPError as e:
                time.sleep(min(60, 8 * (2 ** att)))
            except Exception:
                time.sleep(15)
        with lock:
            if obj:
                obj["frame"] = fname
                obj["_review"] = True
                with open(out, "a", encoding="utf-8") as f:
                    f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                stat["ok"] += 1
            else:
                stat["fail"] += 1
                log(f"  {fname} 复核失败")
            if (stat["ok"] + stat["fail"]) % 25 == 0:
                log(f"  进度 {stat['ok']+stat['fail']}/{len(todo)}")

    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(one, todo))
    log(f"复核退出: ok={stat['ok']} fail={stat['fail']}")


if __name__ == "__main__":
    main()
