#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GLM 二次辅助识别: 对 candidates.jsonl 的低置信/漏检帧做球场48点+边界+COCO17骨骼识别。

- 模型默认 glm-5.3-flash(画面标注 A/B 结论若为 glm-5.3 更优,用 --model glm-5.3)
- 端点: Anthropic 兼容(见 AGENTS.md §四·五), key 只读环境变量 ZHIPU_API_KEY
- 坐标 0-1000 归一化;null 铁律(看不准输出 null,禁编造);邻帧先验注入
- 断点续跑(--resume 按 frame+type 跳过);心跳 --status
产出: rescue.jsonl 每行 {type, frame, model, latency, court?, persons?, error?}
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from court48 import court_legend                                   # noqa: E402

ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"

SYSTEM = """你是 NBA 转播画面关键点标注专家,任务:对 CV 检测器低置信/漏检的帧做二次辅助识别,产出给人工复核的预标注。
铁律:
①看不准就输出 null,严禁编造坐标或点;
②所有坐标用 0-1000 归一化(x 横向向右,y 纵向向下,保留一位小数);
③每个点必须给 conf(0-1)与证据短语 ev(≤12字,如"FT线角清晰可见");
④高速移动/拖影球员:结合"检测先验"谨慎估计,motion_blur=true 并给 motion_hint;
⑤输出只含一个 JSON 对象,不加任何解释。"""

COURT_TASK = f"""【球场关键点】已知语义点(idx|含义|世界坐标ft):
{court_legend()}
要求:只标画面中真实可见且能定位的点,遮挡/出画/看不准的 idx 不要输出;
另给 court_boundary=画面中可见球场边界多边形(≤12 顶点,归一化坐标)。
"""

PERSON_TASK = """【人员骨骼(COCO17)】对画面中每名球员输出:
bbox=[x1,y1,x2,y2](归一化), jersey=号码或 null, team=HOU/DAL/REF/unknown(按球衣颜色判断),
motion_blur=bool, motion_hint=≤12字, kpts={"部位名":[x,y,conf]}(能定位的部位才给键,看不准就省略该键)。
17 部位名: nose, left_eye, right_eye, left_ear, right_ear, left_shoulder, right_shoulder,
left_elbow, right_elbow, left_wrist, right_wrist, left_hip, right_hip, left_knee, right_knee, left_ankle, right_ankle。
"""

SCHEMA = ('输出 JSON: {"court_pts":[{"idx":29,"name":"FT线左端","x":123.4,"y":567.8,"conf":0.8,"ev":"..."}],'
          '"court_boundary":[[x,y],...],"persons":[{"bbox":[..],"jersey":null,"team":"unknown",'
          '"motion_blur":false,"motion_hint":"","kpts":{"left_shoulder":[x,y,conf],...}}]}')


def call(model, image_path, user_text, max_tokens=4096, retries=6):
    """三档变体: 默认 → 显式 thinking 预算 → 放大预算。
    5.3 系走 Anthropic 端点时思考会吃 max_tokens,复杂图任务常"只回思考块"——
    空文本/400-thinking 时升档重试,而不是当失败丢弃。"""
    b64 = base64.b64encode(Path(image_path).read_bytes()).decode()
    msg = [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64",
                                     "media_type": "image/jpeg", "data": b64}},
        {"type": "text", "text": user_text}]}]
    variants = [
        {"model": model, "max_tokens": max_tokens, "system": SYSTEM, "messages": msg},
        {"model": model, "max_tokens": 8192, "system": SYSTEM, "messages": msg,
         "thinking": {"type": "enabled", "budget_tokens": 2048}},
        {"model": model, "max_tokens": 16384, "system": SYSTEM, "messages": msg,
         "thinking": {"type": "enabled", "budget_tokens": 6144}},
    ]
    last_err = "unknown"
    for body in variants:
        for i in range(retries):
            try:
                req = urllib.request.Request(
                    ANTHROPIC_API, data=json.dumps(body).encode(), headers={
                        "x-api-key": os.environ["ZHIPU_API_KEY"],
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=240) as r:
                    blocks = json.loads(r.read()).get("content", [])
                txt = next((b.get("text", "") for b in blocks
                            if b.get("type") == "text"), "").strip()
                if txt:
                    return txt.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                last_err = "empty_text(思考耗尽token,升档)"
                break                                    # 换下一档变体
            except urllib.error.HTTPError as e:
                detail = b""
                try:
                    detail = e.read()[:400]
                except Exception:
                    pass
                if e.code == 400 and b"thinking" in detail:
                    last_err = "400_thinking"
                    break                                # 换档
                if e.code in (429, 529) and i < retries - 1:
                    time.sleep(20 * (i + 1))
                    continue
                last_err = f"HTTP{e.code}:{detail.decode('utf-8', 'ignore')[:80]}"
                if e.code in (429, 529):
                    continue
                break                                    # 其它错换档
            except Exception as e:
                last_err = f"ERR:{str(e)[:100]}"
                if i == retries - 1:
                    break
                time.sleep(5 * (i + 1))
    return f"__ERR__{last_err}"


def parse_json(txt):
    if not txt or txt.startswith("__"):
        return {"error": (txt or "empty")[:150]}
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        a, b = txt.find("{"), txt.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(txt[a:b + 1])
            except json.JSONDecodeError:
                pass
        return {"error": "unparseable", "raw": txt[:200]}


def build_task(cand, with_cross):
    parts = []
    if cand["type"] == "court" or with_cross:
        parts.append(COURT_TASK)
        if cand.get("prior", {}).get("low_pts"):
            parts.append("检测器低置信预测(供参考,勿照抄): "
                         + json.dumps(cand["prior"]["low_pts"], ensure_ascii=False))
    if cand["type"] == "skeleton" or with_cross:
        parts.append(PERSON_TASK)
        pr = cand.get("prior", {})
        if pr.get("persons"):
            parts.append("本帧/邻帧检测先验(可能有错,仅供参考,高速移动者优先结合它): "
                         + json.dumps(pr["persons"], ensure_ascii=False))
    parts.append(SCHEMA)
    return "\n\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cands", default="cvat_rescue/candidates.jsonl")
    ap.add_argument("--model", default="glm-5.3-flash")
    ap.add_argument("--out", default="cvat_rescue/rescue.jsonl")
    ap.add_argument("--status", default="cvat_rescue/status.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--with-cross", action="store_true",
                    help="court 候选也标人员 / skeleton 候选也标球场")
    ap.add_argument("--resume", action="store_true", default=True)
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        raise SystemExit("缺 ZHIPU_API_KEY(环境注入,严禁硬编码)")

    cands = [json.loads(l) for l in open(a.cands, encoding="utf-8") if l.strip()]
    if a.limit:
        # 每类都取一些,冒烟友好
        courts = [c for c in cands if c["type"] == "court"][: max(1, a.limit // 2)]
        skels = [c for c in cands if c["type"] == "skeleton"][: max(1, a.limit - len(courts))]
        cands = courts + skels

    done = set()
    if a.resume and Path(a.out).exists():
        for line in Path(a.out).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                done.add((r["type"], r["frame"]))
            except (json.JSONDecodeError, KeyError):
                pass

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    out = open(a.out, "a", encoding="utf-8")
    n = 0
    for cand in cands:
        if (cand["type"], cand["frame"]) in done:
            continue
        fp = Path(cand["frame_root"]) / cand["frame"]
        if not fp.exists():
            out.write(json.dumps({"type": cand["type"], "frame": cand["frame"],
                                  "error": f"frame missing: {fp}"}, ensure_ascii=False) + "\n")
            continue
        t0 = time.time()
        rec = parse_json(call(a.model, fp, build_task(cand, a.with_cross)))
        rec.update({"type": cand["type"], "frame": cand["frame"], "model": a.model,
                    "latency": round(time.time() - t0, 1), "reasons": cand.get("reasons", [])})
        out.write(json.dumps(rec, ensure_ascii=False) + "\n")
        out.flush()
        n += 1
        Path(a.status).write_text(json.dumps(
            {"track": "cvat_rescue", "model": a.model, "ts": time.time(),
             "done": n, "total": len(cands)}, ensure_ascii=False), encoding="utf-8")
        ok = "error" not in rec
        print(f"[{n}/{len(cands)}] {cand['frame']}({cand['type']}) "
              f"{rec['latency']}s {'OK' if ok else rec['error']}", flush=True)
    Path(a.status).write_text(json.dumps(
        {"track": "cvat_rescue", "model": a.model, "ts": time.time(),
         "stage": "done", "done": n, "total": len(cands)}, ensure_ascii=False),
        encoding="utf-8")
    print(f"完成 → {a.out}")


if __name__ == "__main__":
    main()
