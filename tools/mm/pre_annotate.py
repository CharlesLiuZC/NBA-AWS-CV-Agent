#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高质量预标注器:围绕赛题四环节(analyze/visualize/narrate)的文本侧重活,flash 免费档跑量+主力复核

三个子命令(共用 --model 默认 glm-4.6v-flash 免费;复杂任务 --reviewer glm-4.6v):
  fix-asr    ASR 文本修复: 繁→简 + 人名热词纠错 + 幻觉段标记(修 4665 段转写质量三坑)
  cross-check 一致性 L2 交叉审查: mm_pairs 的 text×scene 矛盾检测(替代启发式,赛题 narrate 数据保障)
  event-cand 事件候选预标注: 从画面标签序列推断事件段落(赛题 analyze 预标注,给 CV 管线缩小范围)

用法(AutoDL, ZHIPU_API_KEY 已在 bashrc):
  python pre_annotate.py fix-asr --asr datasets/pairs/cctv_dal_hou_asr.jsonl --out asr_fixed.jsonl
  python pre_annotate.py cross-check --pairs datasets/pairs/mm_pairs.jsonl --out xcheck.jsonl
  python pre_annotate.py event-cand --tags mm/tags.jsonl --out event_cand.jsonl
心跳: /root/autodl-tmp/logs/preannot_<sub>_status.json
"""
import argparse
import json
import os
import time
from pathlib import Path

API = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

ROSTER = "杰伦·格林 申京 杜兰特 贾巴里·史密斯 阿门·汤普森 范弗里特 谢泼德 欧文 安东尼·戴维斯 克莱·汤普森 莱夫利 东契奇 独行侠 火箭"

FIX_PROMPT = """你是 NBA 中文解说的转写修复器。修复这一条 ASR 转写(源为 CCTV5 转播,whisper 产出常为繁体且人名音译错误)。
上下文(前一段: {prev} / 后一段: {next})
原文: {text}
规则: ①繁体→简体 ②在球队名单中找最接近的人名/队名纠错("蘇老師"是嘉宾称谓保留;"克勒克森"若无对应球员则保留原文) ③不增删语义,只修字面 ④结合上下文,若该段是无意义幻觉(与前文重复的口头禅/无实义填充),输出 {{"junk": true}}
只输出 JSON: {{"text": "修复后", "junk": false, "fix_note": "≤15字说明改了什么"}}"""

XCHECK_PROMPT = """你是解说-画面一致性审查员(赛题要求:解说与画面准确同步)。
解说文字: {text}
画面标注: {scene}
判断: 解说内容与画面是否可能同源?(解说员看着这个画面说出这句话是否合理)
注意: 演播室环节解说可以泛谈;回放段解说可描述已发生动作。
只输出 JSON: {{"verdict": "consistent|weak|contradict", "reason": "≤20字"}}"""

EVENT_PROMPT = """你是比赛事件段检测器。以下是连续关键帧的画面标注(30s间隔,t为秒):
{seq}
推断其中的比赛事件段落(每段一个 JSON):
{{"t_start": 秒, "t_end": 秒, "event": "game_start|halftime|timeout|replay_package|studio_segment|game_action", "evidence": "≤20字"}}
只输出 JSON 数组。game_action 段会交给 CV 管线做精细事件检测(缩小 3-5 倍检测范围)。"""


ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"


def call(model, prompt, retries=3):
    """glm-5.3* 走 Coding Plan 的 Anthropic 兼容端点(套餐额度);其余走 v4 按量端点"""
    if model.startswith("glm-5.3"):
        return _call_anthropic(model, prompt, retries)
    import urllib.request
    body = json.dumps({"model": model, "thinking": {"type": "disabled"}, "temperature": 0.1,
                       "max_tokens": 1000, "messages": [{"role": "user", "content": prompt}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(API, data=body, headers={
                "Authorization": f"Bearer {os.environ['ZHIPU_API_KEY']}",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=90) as r:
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


def _call_anthropic(model, prompt, retries=3):
    """Coding Plan 套餐通道:Anthropic 协议,content 数组取 text 块(5.3 系必带 thinking 块)"""
    import urllib.request
    body = json.dumps({"model": model, "max_tokens": 16384,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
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


def beat(sub, stage, done=0, total=0):
    try:
        p = Path(f"/root/autodl-tmp/logs/preannot_{sub}_status.json")
        p.parent.mkdir(exist_ok=True)
        p.write_text(json.dumps({"track": f"preannot_{sub}", "ts": time.time(),
                                 "stage": stage, "done": done, "total": total}))
    except OSError:
        pass


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def cmd_fix_asr(a):
    from concurrent.futures import ThreadPoolExecutor
    rows = load_jsonl(a.asr)
    texts = [r["text"] for r in rows]

    def one(i):
        prev_t = texts[i - 1][:40] if i > 0 else "(无)"
        next_t = texts[i + 1][:40] if i + 1 < len(texts) else "(无)"
        return call(a.model, FIX_PROMPT.format(text=texts[i], prev=prev_t, next=next_t))

    results = [None] * len(rows)
    out = open(a.out, "w", encoding="utf-8")  # 增量落盘: 中断不丢已完成段
    fixed = junk = 0
    with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
        for i, res in zip(range(len(rows)), ex.map(one, range(len(rows)))):
            results[i] = res
            r = rows[i]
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
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if (i + 1) % 100 == 0:
                out.flush()
                print(f"[{i+1}/{len(rows)}] 修复{fixed} 废段{junk}", flush=True)
                beat("fix_asr", "running", i + 1, len(rows))
    out.close()
    beat("fix_asr", "done", len(rows), len(rows))
    print(f"完成: {len(rows)}段, 字面修复{fixed}, 幻觉废段{junk} → {a.out}")


def cmd_cross_check(a):
    rows = [r for r in load_jsonl(a.pairs) if r.get("scene")]
    out = open(a.out, "w", encoding="utf-8")
    stat = {"consistent": 0, "weak": 0, "contradict": 0}
    for i, r in enumerate(rows):
        res = call(a.model, XCHECK_PROMPT.format(text=r["text"], scene=json.dumps(r["scene"], ensure_ascii=False)))
        v = res.get("verdict", "?") if isinstance(res, dict) else "?"
        if v in stat:
            stat[v] += 1
        r["xcheck"] = {"verdict": v, "reason": res.get("reason", "") if isinstance(res, dict) else str(res)[:50]}
        out.write(json.dumps(r, ensure_ascii=False) + "\n")
        if (i + 1) % 200 == 0:
            beat("cross_check", "running", i + 1, len(rows))
        time.sleep(0.2)
    beat("cross_check", "done", len(rows), len(rows))
    print(f"一致 {stat['consistent']} / 弱 {stat['weak']} / 矛盾 {stat['contradict']} → {a.out}")


def cmd_event_cand(a):
    tags = [t for t in load_jsonl(a.tags) if "error" not in t.get("raw", {})]
    for k in range(0, len(tags), a.chunk):
        seq = "\n".join(f"t={t['t']} {t.get('shot_type')}/{t.get('action')}/exc={t.get('excitement')}"
                        for t in tags[k:k + a.chunk])
        res = call(a.model, EVENT_PROMPT.format(seq=seq))
        with open(a.out, "a", encoding="utf-8") as f:
            items = res if isinstance(res, list) else [res]
            for it in items:
                if isinstance(it, dict) and "error" not in it:
                    f.write(json.dumps(it, ensure_ascii=False) + "\n")
        beat("event_cand", "running", min(k + a.chunk, len(tags)), len(tags))
        time.sleep(0.3)
    beat("event_cand", "done", len(tags), len(tags))
    print(f"事件候选段落 → {a.out}(game_action 段交 CV 管线精检)")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    ap.add_argument("--model", default="glm-4.6v-flash")
    for name, fn in (("fix-asr", cmd_fix_asr), ("cross-check", cmd_cross_check), ("event-cand", cmd_event_cand)):
        sp = sub.add_parser(name)
        sp.add_argument("--model", default="glm-4.6v-flash")
        sp.set_defaults(fn=fn)
        if name == "fix-asr":
            sp.add_argument("--asr", required=True); sp.add_argument("--out", required=True)
            sp.add_argument("--concurrency", type=int, default=4)
        elif name == "cross-check":
            sp.add_argument("--pairs", required=True); sp.add_argument("--out", required=True)
        else:
            sp.add_argument("--tags", required=True); sp.add_argument("--out", required=True)
            sp.add_argument("--chunk", type=int, default=20)
    a = ap.parse_args()
    if not os.environ.get("ZHIPU_API_KEY"):
        raise SystemExit("缺 ZHIPU_API_KEY")
    a.fn(a)


if __name__ == "__main__":
    main()
