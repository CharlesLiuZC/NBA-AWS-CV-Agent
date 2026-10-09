# -*- coding: utf-8 -*-
"""v9/v9b/v5 三 adapter 训练一致解码样例生成（纯 prompt 拼接，无 chat template）。"""
import json
import torch
from transformers import AutoTokenizer, Qwen2_5OmniThinkerForConditionalGeneration
from peft import PeftModel

MODEL = "/root/autodl-tmp/v9/Qwen2.5-Omni-7B"
rows = [json.loads(l) for l in open("/root/autodl-tmp/v9/v4_anneal_val.jsonl", encoding="utf-8")][:3]
tok = AutoTokenizer.from_pretrained(MODEL)
model = Qwen2_5OmniThinkerForConditionalGeneration.from_pretrained(
    MODEL, device_map={"": 0}, torch_dtype=torch.bfloat16).eval()
out = []
for tag, adp in [("v5", "/root/autodl-tmp/mig4090/_mig/v5_final"),
                 ("v9b", "/root/autodl-tmp/runs/omni_lora_v9b/final"),
                 ("v9", "/root/autodl-tmp/runs/omni_lora_v9/final")]:
    pm = PeftModel.from_pretrained(model, adp).eval()
    for i, r in enumerate(rows):
        user_msg = r["instruction"]
        prompt = ("<|im_start|>system\n你是球场之声解说员。遵守纪律:只引用给定事件事实;条件标签决定韵律。<|im_end|>\n"
                  "<|im_start|>user\n" + user_msg + "<|im_end|>\n<|im_start|>assistant\n")
        ids = tok(prompt, return_tensors="pt").input_ids.to(model.device)
        g = pm.generate(input_ids=ids, max_new_tokens=80, do_sample=False)
        text = tok.decode(g[0][ids.shape[1]:], skip_special_tokens=True)
        out.append({"adapter": tag, "idx": i, "ref": r["output"][:90], "gen": text[:130]})
    del pm
    torch.cuda.empty_cache()
json.dump(out, open("/root/autodl-tmp/reports/v9_samples_v2.json", "w"), ensure_ascii=False, indent=1)
print("SAMPLES2_DONE", len(out))
