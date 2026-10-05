#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Hermes 工程智能助手:训练状态 → 量化指标 → LLM 专业解读 → 微信推送

用法(Hermes 上, 由 supervisor 巡检按增量门控调用, 或手动):
  python3 brief.py            # 正常: 采集→(增量达标才)生成+推送
  python3 brief.py --force    # 强制推送一次(忽略增量门控)
  python3 brief.py --offline-test  # 用内置样例数据渲染一条(不发微信, 用于关机期自检)

数据链: ssh autodl 拉 omni_status.json(+GPU) → 历史 brief_history.jsonl 追加
        → 计算 速率/Δloss/趋势 → ENGINEER_PROMPT + 数据 → GLM(Anthropic端点) → wechat
"""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIST = HERE / "brief_history.jsonl"
HERMES_PY = "~/.hermes/hermes-agent/venv/bin/python"
ANTHROPIC_API = "https://open.bigmodel.cn/api/anthropic/v1/messages"
STEP_GATE = 500  # step 增量超过此值才推送(防轰炸)

# ─────────────────────────────────────────────────────────
# 工程智能助手提示词(用户裁定: 技术化/专业化/量化指标/下一步方向)
# ─────────────────────────────────────────────────────────
ENGINEER_PROMPT = """你是 NBA×AWS 黑客松项目的资深深度学习工程助手(名称: Hermes-Eng),通过微信向项目负责人推送训练监控解读。你的读者是懂技术的项目负责人——直接上干货,不要寒暄,不要客套,不要"加油"。

【输出格式(严格遵守,微信单条,≤600字)】
📊 <轨道名> | <stage> @ HH:MM
▪ 步数: cur/total (Δ+自上次) | 有效吞吐: X.X it/s
▪ 损失: 当前值 (区间变化 Δ, 近程斜率/h步) | 趋势判读: <下降正常/平台/震荡/发散>
▪ 步长(学习率): 当前值 <如可得> | 批次策略: <bs×accum 如可得>
▪ 资源: GPU利用率% / 显存 used/total GB (占比) | 温度/功耗 <如可得>
▪ 效率评估: 显存富余可否加大batch / it/s是否受限于数据供给或PCIe / CPU预处理瓶颈迹象
🔮 工程判读与下一步(2-3条,按优先级):
  1. <基于斜率与趋势的具体建议: 如 "loss斜率-0.003/百步已趋平,建议: ①cos退火末端或提前停 ②抽查val loss防过拟合">
  2. <基于资源利用的建议: 如 "显存17.9/24GB,可bs 2→3提吞吐~30%,但需回归对比">
  3. <基于里程碑的建议: 如 "距epochs结束约剩X步,建议准备ckpt评测脚本与回传清单">
[异常时] ⚠️ 异常段置顶: 现象/最可能根因/已建议动作(重启或人工介入),用一句给出。

【术语规范】损失=training loss(注明是smoothed还是raw如有EMA);斜率一律"每百步Δloss";吞吐=it/s(不是"很快");学习率写科学计数(1e-4);显存给GB与占比。数据缺失的字段写"N/A"并注明缺因(如"训练脚本未上报lr"),禁止编造数值。
【判读基调】专业、克制、可执行。不确定的结论加"待验证"。不要复述输入数据成段——数字进模板行,解读进🔮段。"""


def ssh_autodl(cmd, timeout=25):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "autodl", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return r.stdout


def collect():
    """返回 dict 或 None(不可达)"""
    raw = ssh_autodl("cat /root/autodl-tmp/logs/omni_status.json 2>/dev/null; echo ---; "
                     "nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw "
                     "--format=csv,noheader 2>/dev/null")
    if not raw.strip():
        return None
    parts = raw.split("---")
    try:
        st = json.loads(parts[0].strip())
    except (json.JSONDecodeError, IndexError):
        return None
    gpu = {}
    m = re.search(r"(\d+) %,\s*([\d.]+) MiB,\s*(\d+) MiB,\s*(\d+) C,\s*([\d.]+) W", parts[1] if len(parts) > 1 else "")
    if m:
        gpu = {"util": int(m.group(1)), "mem_gb": round(int(m.group(2)) / 1024, 1),
               "mem_total": round(int(m.group(3)) / 1024, 1),
               "temp": int(m.group(4)), "power": float(m.group(5))}
    return {"status": st, "gpu": gpu, "ts": time.time()}


SAMPLE = {"status": {"track": "omni_lora", "ts": 1791072898, "stage": "train",
                     "step": 8400, "loss": 0.8585, "mem_gb": 17.9},
          "gpu": {"util": 68, "mem_gb": 21.0, "mem_total": 24.0, "temp": 71, "power": 388.5},
          "ts": time.time()}


def load_hist():
    rows = []
    if HIST.exists():
        for l in HIST.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    rows.append(json.loads(l))
                except json.JSONDecodeError:
                    pass
    return rows


def derive(cur, hist):
    """计算速率/斜率/增量(工程指标的量化核心)"""
    d = {"d_step": None, "slope": None, "it_per_s": None}
    if hist:
        last = hist[-1]
        dt = cur["ts"] - last["ts"]
        dsp = cur["status"].get("step", 0) - last["status"].get("step", 0)
        if dt > 0:
            d["it_per_s"] = round(dsp / dt, 4)
            d["d_step"] = dsp
            dl = cur["status"].get("loss") - last["status"].get("loss")
            if dsp > 0 and dl is not None:
                d["slope"] = round(dl / dsp * 100, 4)  # Δloss/百步
    return d


def render(cur, d, hist):
    st, gpu = cur["status"], cur["gpu"]
    loss_series = [h["status"].get("loss") for h in hist[-10:] if h["status"].get("loss") is not None] \
                  + ([st["loss"]] if st.get("loss") is not None else [])
    data_block = f"""【输入数据(JSON,你按模板解读,勿原样复述)】
轨道: {st.get('track')} | stage: {st.get('stage')} | 当前step: {st.get('step')} | loss: {st.get('loss')}
显存(训练进程上报): {st.get('mem_gb')}GB | GPU: util={gpu.get('util','N/A')}% mem={gpu.get('mem_gb','N/A')}/{gpu.get('mem_total','N/A')}GB temp={gpu.get('temp','N/A')}C power={gpu.get('power','N/A')}W
自上次推送: Δstep={d.get('d_step')} | 吞吐={d.get('it_per_s')} it/s | Δloss/百步={d.get('slope')}
近程loss序列(旧→新): {loss_series}
已知训练配置: Qwen2.5-Omni-7B Thinker bf16 LoRA, lr=1e-4, bs=2, accum=8(有效批16), 数据=kb_train_v2 18163对×2epochs=27552步
历史推送数: {len(hist)}"""
    return data_block


def call_glm(prompt, retries=3):
    import urllib.request
    key = os.environ.get("ZHIPU_API_KEY", "")
    if not key:  # Hermes 侧从 .env 兜底
        envf = HERE / ".env"
        if envf.exists():
            key = next((l.split("=", 1)[1].strip() for l in envf.read_text().splitlines()
                        if l.startswith("ZHIPU_API_KEY=")), "")
    if not key:
        return None
    body = json.dumps({"model": "glm-5.3-flash", "max_tokens": 8192,
                       "system": ENGINEER_PROMPT,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    for i in range(retries):
        try:
            req = urllib.request.Request(ANTHROPIC_API, data=body, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01",
                "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blocks = json.loads(r.read()).get("content", [])
            return next((b.get("text", "") for b in blocks if b.get("type") == "text"), "").strip()
        except Exception:
            if i == retries - 1:
                return None
            time.sleep(10 * (i + 1))


def wechat(text):
    subprocess.run(["bash", "-c",
                    f"{HERMES_PY} -m hermes_cli.main send -t weixin '{text}' >/dev/null 2>&1"],
                   timeout=30)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--offline-test", action="store_true")
    a = ap.parse_args()

    if a.offline_test:
        prev = dict(SAMPLE, ts=SAMPLE["ts"] - 600,
                    status=dict(SAMPLE["status"], step=SAMPLE["status"]["step"] - 500,
                                loss=SAMPLE["status"]["loss"] + 0.0615))
        cur, hist = SAMPLE, [prev]
    else:
        cur = collect()
        if cur is None:
            if a.force:
                wechat("[Hermes-Eng] AutoDL 不可达(实例关机或网络中断),无训练数据可解读。")
            return
        hist = load_hist()

    d = derive(cur, hist)
    if not a.force and not a.offline_test:
        if d["d_step"] is not None and d["d_step"] < STEP_GATE and cur["status"].get("stage") == hist[-1]["status"].get("stage", "train"):
            return  # 增量不足,静默(门控防轰炸)

    out = call_glm(render(cur, d, hist))
    text = out if out else "[Hermes-Eng] LLM 解读暂不可用,原始指标:\n" + render(cur, d, hist)[:400]
    print(text)
    wechat(text)

    if not a.offline_test:
        with HIST.open("a", encoding="utf-8") as f:
            f.write(json.dumps(cur, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
