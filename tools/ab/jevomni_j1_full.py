# -*- coding: utf-8 -*-
"""JevOmni J1 完整冒烟: 12B BF16 加载 + 首次生成测试。"""
import json, time, torch

t0 = time.time()
r = {"step": "J1_full", "start": time.strftime("%H:%M:%S")}
from transformers import AutoModelForImageTextToText, AutoProcessor
d = "/root/autodl-tmp/basketjev/models/jevomni"
try:
    proc = AutoProcessor.from_pretrained(d, trust_remote_code=True)
    r["processor_ok"] = True
except Exception as e:
    r["processor_ok"] = False
    r["processor_err"] = str(e)[:150]
    proc = None
try:
    model = AutoModelForImageTextToText.from_pretrained(
        d, torch_dtype=torch.bfloat16, device_map={"": 0}, trust_remote_code=True)
    r["load_ok"] = True
    r["load_s"] = round(time.time() - t0, 1)
    r["vram_gb"] = round(torch.cuda.memory_allocated() / 1e9, 1)
    msgs = [{"role": "user", "content": [{"type": "text", "text": "答一个词: 篮球场上每队几人?"}]}]
    if proc is not None:
        inputs = proc.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(model.device)
        t1 = time.time()
        g = model.generate(**inputs, max_new_tokens=32, do_sample=False)
        r["first_gen_s"] = round(time.time() - t1, 1)
        r["gen_text"] = proc.decode(g[0][inputs.shape[1]:], skip_special_tokens=True)[:120]
except Exception as e:
    r["load_ok"] = False
    r["err"] = str(e)[:300]
r["elapsed_s"] = round(time.time() - t0, 1)
json.dump(r, open("/root/autodl-tmp/reports/jevomni_j1_full.json", "w"), ensure_ascii=False, indent=1)
print("J1_FULL_DONE", json.dumps(r, ensure_ascii=False)[:300])
