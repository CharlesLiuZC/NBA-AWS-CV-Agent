#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双实例工程智能探测器 v2(用户令 2026-10-05):每10min 采集双实例训练进度+效果→GLM 按 ENGINEER_PROMPT 风格解读→微信
升级:训练效果量化(results.csv/日志 loss)+历史对比(Δstep/Δloss)+LLM 工程判读"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIST = HERE / "probe_hist.jsonl"
HERMES_PY = "~/.hermes/hermes-agent/venv/bin/python"
ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
INSTANCES = [("4090", "autodl"), ("H800", "autodlh800")]

ENGINEER_PROMPT = """你是 NBA×AWS 黑客松项目的资深深度学习工程助手(Hermes-Eng),每10分钟通过微信向负责人推送双实例训练解读。读者是懂技术的负责人——直接干货,无寒暄。

【输出格式(≤450字,微信单条,严格)】
🖥 <实例名> | <训练名/阶段>
▪ 进度: step/epoch(Δ自上轮) | GPU util% | 显存 used/total(占比)
▪ 效果: 当前loss(曲线趋势:近N点Δ/斜率) | 已知验收线对照(如"GOLD p50≤30px")
▪ 判读: <健康/预警/异常 一句>
🔮 <1-2条可执行建议: lr/显存/吞吐/下一步>
---
(两实例各一段,--- 分隔;不可达实例一行:🔌 不可达)
【纪律】数据缺失写 N/A 勿编造;趋势基于输入的历史序列;建议克制可执行;不要复述原始数据成段。"""


def ssh(alias, cmd, timeout=20):
    try:
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", alias, cmd],
                           capture_output=True, text=True, timeout=timeout)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None


def probe(alias):
    return ssh(alias, (
        "echo ===GPU===; nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total "
        "--format=csv,noheader 2>/dev/null || echo NOGPU; "
        "echo ===STATUS===; for f in /root/autodl-tmp/logs/*_status.json; do "
        "echo \"$(basename $f .json)|$(head -c 200 $f 2>/dev/null)\"; done 2>/dev/null; "
        "echo ===CSV===; find /root/autodl-tmp -name results.csv -mmin -90 2>/dev/null | head -1 | "
        "xargs -r tail -4; "
        "echo ===LOG===; ls -t /root/autodl-tmp/nba/tools/court_v2/*.log /root/autodl-tmp/logs/*train*.log 2>/dev/null | head -1 | xargs -r tail -3; "
        "echo ===TMUX===; tmux ls 2>/dev/null | head -2 || echo none"))


def parse(raw):
    if raw is None:
        return {"reachable": False}
    d = {"reachable": True}
    m = re.search(r"===GPU===\n(.+)", raw)
    d["gpu"] = m.group(1).strip().splitlines()[0] if m else "?"
    d["status"] = {}
    for k, v in re.findall(r"^([\w]+)\|(.+)$", raw, re.M):
        try:
            d["status"][k] = json.loads(v)
        except Exception:
            d["status"][k] = v[:80]
    cm = re.search(r"===CSV===\n(.+?)(?:\n===LOG===|$)", raw, re.S)
    d["csv"] = cm.group(1).strip()[:400] if cm else ""
    lm = re.search(r"===LOG===\n(.+?)(?:\n===TMUX===|$)", raw, re.S)
    d["log"] = lm.group(1).strip()[:300] if lm else ""
    tm = re.search(r"===TMUX===\n(.+)", raw)
    d["tmux"] = tm.group(1).strip()[:60] if tm else "?"
    return d


def load_hist():
    rows = []
    if HIST.exists():
        for l in HIST.read_text(encoding="utf-8").splitlines()[-12:]:
            try:
                rows.append(json.loads(l))
            except Exception:
                pass
    return rows


def call_glm(data_block):
    key = os.environ.get("ZHIPU_API_KEY", "")
    if not key:
        envf = HERE / ".env"
        if envf.exists():
            key = next((l.split("=", 1)[1].strip() for l in envf.read_text().splitlines()
                        if l.startswith("ZHIPU_API_KEY=")), "")
    if not key:
        return None
    import urllib.request
    body = json.dumps({"model": "glm-5.3-flash", "max_tokens": 8192, "system": ENGINEER_PROMPT,
                       "messages": [{"role": "user", "content": data_block}]}).encode()
    for i in range(3):
        try:
            req = urllib.request.Request(ANTHROPIC_API, data=body, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blocks = json.loads(r.read()).get("content", [])
            return next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
        except Exception:
            if i == 2:
                return None
            time.sleep(10)


def wechat(text):
    subprocess.run(["bash", "-c",
                    f"{HERMES_PY} -m hermes_cli.main send -t weixin '{text}' >/dev/null 2>&1"],
                   timeout=30)


def main():
    now = time.time()
    snap = {"ts": now, "inst": {}}
    parts = []
    for name, alias in INSTANCES:
        d = parse(probe(alias))
        snap["inst"][name] = {"gpu": d.get("gpu"), "status": d.get("status", {})}
        if not d.get("reachable"):
            parts.append(f"[{name}] 🔌 不可达(关机/无卡)")
            continue
        parts.append(f"[{name}] GPU {d['gpu']} | tmux {d['tmux']}\nSTATUS: {json.dumps(d['status'], ensure_ascii=False)[:200]}\nCSV尾: {d['csv'][:200]}\nLOG尾: {d['log'][:200]}")
    hist = load_hist()
    prev = hist[-1]["inst"] if hist else {}
    data_block = (f"时间: {time.strftime('%H:%M')}\n\n" + "\n\n".join(parts) +
                  f"\n\n上轮快照(10min前): {json.dumps(prev, ensure_ascii=False)[:400]}\n"
                  "已知背景: H800=court_v2 球场边界 YOLO11s-pose 训练(A公开预训练4ep→B自有微调18ep),验收线 GOLD-200 p50≤30px/p90≤80px(此前 B60 小数据版 p50=103.9 未达标);4090=关机态(Omni v3 已验收完毕)")
    out = call_glm(data_block)
    text = out if out else "📡 " + "\n".join(parts)[:600]
    print(text)
    wechat(text)
    with HIST.open("a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
