#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""边界行为判定器:连续帧序列 → 行为A→B 转变边界标注(战术视频黄金案例的精髓)

输入:同目录连续帧(align_tactics --fps 高密度抽出,或 ffmpeg fps=60 产物 f*.jpg 按时间序)
输出:boundaries.jsonl 每行:
  {"t_boundary": 秒, "from": 行为A, "to": 行为B, "cue": 边界视觉证据,
   "confidence": 0-1, "tactics_context": 相关战术元素}
心跳 /root/autodl-tmp/logs/mm_boundary_status.json

用法(AutoDL):
  python boundary_detect.py --frames-dir dense_frames/BV1abqtBoEtR --stride 6 --out boundaries.jsonl
  # stride=6: 每6帧取一窗(60fps 时即 0.1s 粒度滑窗,窗口=前后各3帧)

设计要点(用户需求原话: "当从行为A到行为B时产生了哪些边界,从而导致判定"):
- 每窗送 tagger(flash,免费)打行为标签 → 相邻窗标签变化即候选边界
- 候选边界再用 reviewer(主力)复核证据(什么视觉线索导致转变)——两级判定省成本
- 行为本体表可配(--schema),默认篮球战术教学视频的行为集
"""
import argparse
import base64
import glob
import json
import os
import re
import time
from pathlib import Path

API = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

DEFAULT_SCHEMA = ["讲解/出镜", "战术板绘制中", "比赛录像回放", "高亮单一跑位演示",
                  "多人落位示意", "箭头标注强调", "数据/表格展示", "转场/片头片尾"]

TAG_PROMPT = """你是篮球战术教学视频的连续画面分析器。给出连续 {n} 帧(时间间隔 {dt:.2f}s),
判定该窗口整体处于哪种行为状态,并指出窗口内是否发生了行为转变。
行为本体(只能从中选,或 unknown): {schema}
只输出 JSON: {{"state": "...", "changed": true/false, "to": "...", "cue": "触发判定的视觉证据,≤20字"}}"""

REVIEW_PROMPT = """你是边界判定复核专家。窗口1判定为"{a}",紧邻窗口2判定为"{b}",疑似行为边界。
证据线索: {cue}。复核:这是一个真实的行为边界吗?
只输出 JSON: {{"is_boundary": true/false, "confidence": 0.0-1.0, "tactics_context": "相关战术元素或none", "reason": "≤30字"}}"""


def call(model, prompt, images, retries=3):
    if model.startswith("glm-5.3"):
        return _call_anthropic(model, prompt, images, retries)
    import urllib.request
    content = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," +
               base64.b64encode(open(p, "rb").read()).decode()}} for p in images]
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": model, "thinking": {"type": "disabled"}, "temperature": 0.1,
                       "max_tokens": 400, "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API, data=body, headers={
                "Authorization": f"Bearer {os.environ['ZHIPU_API_KEY']}",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                txt = (json.loads(r.read())["choices"][0]["message"].get("content") or "").strip()
            return json.loads(txt.removeprefix("```json").removesuffix("```").strip())
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < retries - 1:
                time.sleep(15 * (i + 1)); continue
            return {"error": f"HTTP{e.code}"}
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:120]}
            time.sleep(3)


ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"


def _call_anthropic(model, prompt, images, retries=4):
    """Coding Plan 套餐通道:Anthropic 协议,多图+text 块,答案取 text 块"""
    import urllib.request
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                "data": base64.b64encode(open(p, "rb").read()).decode()}} for p in (images or []) if p]
    content.append({"type": "text", "text": prompt})
    body = json.dumps({"model": model, "max_tokens": 4096,
                       "messages": [{"role": "user", "content": content}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(ANTHROPIC_API, data=body, headers={
                "x-api-key": os.environ["ZHIPU_API_KEY"],
                "anthropic-version": "2023-06-01", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                blocks = json.loads(r.read()).get("content", [])
            txt = next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
            txt = txt.removeprefix("```json").removesuffix("```").strip()
            return json.loads(txt) if txt else {"error": "empty_text_block"}
        except urllib.error.HTTPError as e:
            if e.code in (429, 529) and i < retries - 1:
                time.sleep(15 * (i + 1)); continue
            return {"error": f"HTTP{e.code}"}
        except Exception as e:
            if i == retries - 1:
                return {"error": str(e)[:120]}
            time.sleep(3)


def frame_t(p):
    m = re.search(r"(\d+(?:\.\d+)?)s", Path(p).stem)
    return float(m.group(1)) if m else -1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames-dir", required=True)
    ap.add_argument("--stride", type=int, default=6)
    ap.add_argument("--fps", type=float, default=30.0, help="帧目录的实际抽帧帧率")
    ap.add_argument("--out", default="boundaries.jsonl")
    ap.add_argument("--tagger", default="glm-5.3-flash")
    ap.add_argument("--reviewer", default="glm-5.3")
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        raise SystemExit("缺 ZHIPU_API_KEY")

    fs = sorted(glob.glob(os.path.join(a.frames_dir, "*.jpg")), key=frame_t)
    fs = [f for f in fs if frame_t(f) >= 0]
    dt, half = 1.0 / a.fps, 3
    windows, i = [], 0
    while i + a.stride <= len(fs):
        w = fs[i:i + a.stride]
        windows.append((frame_t(w[0]), w)); i += a.stride
    print(f"{len(fs)}帧 → {len(windows)}窗(stride={a.stride}, 窗口≈{a.stride/a.fps:.2f}s)")

    status = Path("/root/autodl-tmp/logs/mm_boundary_status.json")
    states = []
    for k, (t0, w) in enumerate(windows):
        r = call(a.tagger, TAG_PROMPT.format(n=len(w), dt=dt, schema="/".join(DEFAULT_SCHEMA)), w)
        states.append({"t": t0, "r": r})
        try:
            status.parent.mkdir(exist_ok=True)
            status.write_text(json.dumps({"track": "mm_boundary", "ts": time.time(),
                                          "stage": "tagging", "done": k + 1, "total": len(windows)}))
        except OSError:
            pass
        time.sleep(0.3)

    outs = []
    for j in range(1, len(states)):
        p, c = states[j - 1]["r"], states[j]["r"]
        if "error" in p or "error" in c or not c.get("changed"):
            continue
        rv = call(a.reviewer, REVIEW_PROMPT.format(a=p.get("state"), b=c.get("to"),
                                                   cue=c.get("cue", "")), windows[j][1][:3])
        if rv.get("is_boundary"):
            outs.append({"t_boundary": states[j]["t"], "from": p.get("state"), "to": c.get("to"),
                         "cue": c.get("cue"), "confidence": rv.get("confidence"),
                         "tactics_context": rv.get("tactics_context"), "reason": rv.get("reason")})
    with open(a.out, "w", encoding="utf-8") as f:
        for o in outs:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    try:
        status.write_text(json.dumps({"track": "mm_boundary", "ts": time.time(), "stage": "done",
                                      "boundaries": len(outs)}))
    except OSError:
        pass
    print(f"行为边界 {len(outs)} 条 → {a.out}")


if __name__ == "__main__":
    main()
