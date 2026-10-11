# -*- coding: utf-8 -*-
""" thinker专用仓 + v4 LoRA → 20s 火箭vs独行侠解说 (被watcher调用) """
import gc, json, os, time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

MINI = r"D:/models/omni7b-thinker-local"
ADAPTER = r"D:/Desktop/NBA AWS/_annot/runs/omni_lora_v4_final"
OUT = Path(r"D:/Desktop/NBA AWS/conversations/conv-20261011-2215-暂时收尾")

import torch
torch.set_num_threads(8)
from transformers import AutoTokenizer, Qwen2_5OmniThinkerForConditionalGeneration, BitsAndBytesConfig
from peft import PeftModel

t0 = time.time()
print("[1] 加载 thinker (GPU 4bit nf4, 与v4 QLoRA训练量化对齐) …", flush=True)
tok = AutoTokenizer.from_pretrained(MINI)
qcfg = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                          bnb_4bit_use_double_quant=True,
                          bnb_4bit_compute_dtype=torch.bfloat16)
model = Qwen2_5OmniThinkerForConditionalGeneration.from_pretrained(
    MINI, quantization_config=qcfg, device_map={"": 0})
print(f"    完成 {time.time()-t0:.0f}s, 显存 {torch.cuda.memory_allocated()/2**30:.1f}G", flush=True)

print("[2] 挂载 v4 LoRA …", flush=True)
model = PeftModel.from_pretrained(model, ADAPTER)
model.eval()
n_lora = sum(1 for name, _ in model.named_modules() if "lora_A" in name)
print(f"    LoRA模块对: {n_lora}", flush=True)

STEPS = [
    ("09:50", "half-court/范弗利特弧顶持球观察/前场"),
    ("09:41", "half-court/范弗利特后撤步三分命中/前场"),
    ("09:20", "half-court/范弗利特超远三分出手/前场"),
    ("09:18", "half-court/范弗利特32英尺三分命中/前场"),
    ("08:50", "transition/火箭快攻推进/转换"),
    ("08:36", "half-court/阿门空切接申京助攻/篮下"),
    ("08:35", "half-court/阿门双手暴扣命中/篮下"),
    ("08:20", "bench/火箭替补席起立庆祝/场边"),
]

def gen_one(prev, clock, scene):
    instr = (f"比赛解说任务。比赛时间 {clock}，前文:({prev})。画面:{scene}. "
             f"按副语言条件 [emotion=neutral] 生成下一句中文篮球解说(输出以条件标签开头):")
    enc = tok.apply_chat_template([{"role": "user", "content": instr}],
                                  add_generation_prompt=True, return_tensors="pt",
                                  return_dict=True)
    ids = enc["input_ids"].cuda()
    mask = enc.get("attention_mask")
    mask = mask.cuda() if mask is not None else None
    with torch.no_grad():
        out = model.generate(
            ids, attention_mask=mask, max_new_tokens=32, do_sample=True,
            temperature=0.7, top_p=0.8, repetition_penalty=1.05,
            pad_token_id=tok.pad_token_id or tok.eos_token_id)
    return instr, tok.decode(out[0][ids.shape[1]:], skip_special_tokens=True).strip()

print("[3] 链式生成 8 句 …", flush=True)
records, sents = [], []
for clock, scene in STEPS:
    prev = "；".join(sents[-2:]) if sents else "开场"
    t1 = time.time()
    instr, raw = gen_one(prev, clock, scene)
    body = raw.replace("[emotion=neutral]", "").strip()
    sents.append(body)
    records.append({"clock": clock, "scene": scene, "instruction": instr,
                    "raw": raw, "body": body, "sec": round(time.time() - t1, 1)})
    print(f"    [{clock}] {body} ({records[-1]['sec']}s)", flush=True)

full_text = "，".join(sents)
dur = len(full_text.replace("，", "")) / 3.2
result = {"model": "Qwen2.5-Omni-7B-Thinker + omni_lora_v4_final(本地CPU bf16)",
          "adapter_lora_modules": n_lora,
          "facts_source": "digest/game_20261009_china.json key_plays Q1 10:07-8:35 开局攻击波",
          "steps": records, "full_text": full_text,
          "char_count": len(full_text.replace("，", "")),
          "duration_est_sec": round(dur, 1), "elapsed_sec": round(time.time() - t0, 1)}
OUT.joinpath("omni_gen_result.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n==== 合成解说(约%ds) ====" % round(dur))
print(full_text)
