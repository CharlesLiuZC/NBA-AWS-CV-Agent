# -*- coding: utf-8 -*-
"""本地调用 omni LoRA(v4_anneal) 生成 ~20s 火箭vs独行侠解说 · 2026-10-11

事实底座(O/F层): data/nba_official digest game_20261009_china.json key_plays
  Q1 10:07 范弗利特 25英尺后撤步三分(申京助攻) 0-3
  Q1  9:39 范弗利特 24英尺跑投(申京助攻)      0-6
  Q1  9:18 范弗利特 32英尺超远追身三分         0-9
  Q1  8:35 阿门 1英尺暴扣(申京助攻)           3-11
instruction 格式: 与 tools/mm/build_v3_train.py 产物逐字同构
运行: Python312全路径 · CPU bf16 · 全量Omni加载后抽取thinker挂adapter
"""
import gc, json, os, sys, time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

BASE = r"D:/models/Qwen2.5-Omni-7B"
ADAPTER = r"D:/Desktop/NBA AWS/_annot/runs/omni_lora_v4_final"
OUT = Path(r"D:/Desktop/NBA AWS/conversations/conv-20261011-2215-暂时收尾")

import torch
torch.set_num_threads(14)
from transformers import AutoTokenizer, Qwen2_5OmniForConditionalGeneration
from peft import PeftModel

t0 = time.time()
print(f"[1] 加载全量 Omni (CPU bf16) …", flush=True)
tok = AutoTokenizer.from_pretrained(BASE)
full = Qwen2_5OmniForConditionalGeneration.from_pretrained(
    BASE, torch_dtype=torch.bfloat16, low_cpu_mem_usage=True)
print(f"    全量加载完成 {time.time()-t0:.0f}s, 抽取 thinker …", flush=True)
thinker = full.thinker
full.thinker = None
del full
gc.collect()
print(f"    thinker 独立 {sum(p.numel() for p in thinker.parameters())/1e9:.2f}B 参数", flush=True)

print("[2] 挂载 v4 LoRA adapter …", flush=True)
model = PeftModel.from_pretrained(thinker, ADAPTER)
model.eval()
n_lora = sum(1 for name, _ in model.named_modules() if "lora_A" in name)
print(f"    LoRA 模块对: {n_lora} (r=16, q/k/v/o_proj)", flush=True)

# ---- 开局攻击波时间线(真实 key_plays) ----
STEPS = [
    ("09:50", "(开场)", "half-court/范弗利特弧顶持球观察/前场"),
    ("09:41", None,     "half-court/范弗利特后撤步三分命中/前场"),
    ("09:20", None,     "half-court/范弗利特超远三分出手/前场"),
    ("09:18", None,     "half-court/范弗利特32英尺三分命中/前场"),
    ("08:50", None,     "transition/火箭快攻推进/转换"),
    ("08:36", None,     "half-court/阿门空切接申京助攻/篮下"),
    ("08:35", None,     "half-court/阿门双手暴扣命中/篮下"),
    ("08:20", None,     "bench/火箭替补席起立庆祝/场边"),
]

def gen_one(prev, clock, scene):
    instr = (f"比赛解说任务。比赛时间 {clock}，前文:({prev})。画面:{scene}. "
             f"按副语言条件 [emotion=neutral] 生成下一句中文篮球解说(输出以条件标签开头):")
    msgs = [{"role": "user", "content": instr}]
    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt")
    with torch.no_grad():
        out = model.generate(
            ids, max_new_tokens=32, do_sample=True, temperature=0.7,
            top_p=0.8, repetition_penalty=1.05,
            pad_token_id=tok.pad_token_id or tok.eos_token_id)
    text = tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip()
    return instr, text

print("[3] 链式生成 8 句(~20s 解说) …", flush=True)
records, sents = [], []
for clock, _prev, scene in STEPS:
    prev = "；".join(sents[-2:]) if sents else "开场"
    t1 = time.time()
    instr, raw = gen_one(prev, clock, scene)
    body = raw.replace("[emotion=neutral]", "").strip()
    sents.append(body)
    records.append({"clock": clock, "scene": scene, "instruction": instr,
                    "raw": raw, "body": body, "sec": round(time.time()-t1, 1)})
    print(f"    [{clock}] {body}  ({records[-1]['sec']}s)", flush=True)

full_text = "，".join(sents)
dur_est = len(full_text.replace("，", "")) / 3.2  # 训练语料均值 ~3.2字/秒
result = {"model": "Qwen2.5-Omni-7B thinker + omni_lora_v4_final(本地)",
          "adapter_lora_modules": n_lora,
          "facts_source": "digest/game_20261009_china.json key_plays(Q1 10:07-8:35 开局攻击波)",
          "steps": records, "full_text": full_text,
          "char_count": len(full_text.replace("，", "")),
          "duration_est_sec": round(dur_est, 1),
          "elapsed_sec": round(time.time() - t0, 1)}
OUT.joinpath("omni_gen_result.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n==== 合成解说(约%ds) ====" % round(dur_est))
print(full_text)
print(f"\n产物: {OUT/'omni_gen_result.json'} | 总耗时 {time.time()-t0:.0f}s")
