# -*- coding: utf-8 -*-
"""omni watcher: 等4分片下载完→组装thinker专用仓(硬链)→跑v4 LoRA生成→落旗标
状态文件(本目录): omni_progress.txt / DONE.flag / FAIL.flag
"""
import json, os, shutil, subprocess, sys, time, traceback

PY = r"C:/Users/Charles/AppData/Local/Programs/Python/Python312/python.exe"
SRC = r"D:/models/Qwen2.5-Omni-7B"
MINI = r"D:/models/omni7b-thinker-local"
HERE = os.path.dirname(os.path.abspath(__file__))
SHARDS = [f"model-0000{i}-of-00005.safetensors" for i in (1, 2, 3, 4)]

def log(msg):
    with open(os.path.join(HERE, "omni_progress.txt"), "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")

log("watcher 启动")
# 1) 等待分片齐(最长3小时)
deadline = time.time() + 3 * 3600
while time.time() < deadline:
    done = [s for s in SHARDS if os.path.exists(os.path.join(SRC, s))]
    if len(done) == 4:
        log("4分片齐")
        break
    try:
        tot = sum(os.path.getsize(os.path.join(SRC, s + ".incomplete"))
                  for s in SHARDS if os.path.exists(os.path.join(SRC, s + ".incomplete")))
        log(f"已有整片{len(done)}/4, 在途{tot//2**20}MB")
    except Exception:
        pass
    time.sleep(60)
else:
    log("超时3h未齐,放弃")
    open(os.path.join(HERE, "FAIL.flag"), "w").write("download_timeout")
    sys.exit(1)

# 2) 组装 thinker 专用仓
try:
    os.makedirs(MINI, exist_ok=True)
    for s in SHARDS:
        dst = os.path.join(MINI, s)
        if not os.path.exists(dst):
            os.link(os.path.join(SRC, s), dst)  # 同卷硬链,零拷贝
    idx = json.load(open(os.path.join(SRC, "model.safetensors.index.json"), encoding="utf-8"))
    tk_map = {k: v for k, v in idx["weight_map"].items() if k.startswith("thinker.")}
    json.dump({"metadata": {"total_size": idx["metadata"]["total_size"]},
               "weight_map": tk_map},
              open(os.path.join(MINI, "model.safetensors.index.json"), "w"))
    sys.path.insert(0, "")
    os.environ["HF_HUB_OFFLINE"] = "1"
    from transformers import Qwen2_5OmniConfig
    cfg = Qwen2_5OmniConfig.from_pretrained(SRC)
    cfg.thinker_config.save_pretrained(MINI)
    for f in ["tokenizer.json", "tokenizer_config.json", "vocab.json",
              "special_tokens_map.json", "added_tokens.json", "chat_template.json"]:
        p = os.path.join(SRC, f)
        if os.path.exists(p):
            shutil.copy(p, MINI)
    log(f"mini仓组装完成 thinker张量{len(tk_map)}")
except Exception:
    open(os.path.join(HERE, "FAIL.flag"), "w").write(traceback.format_exc())
    log("组装失败:\n" + traceback.format_exc())
    sys.exit(1)

# 3) 跑生成
r = subprocess.run([PY, os.path.join(HERE, "omni_gen_run.py")],
                   capture_output=True, text=True, timeout=3000, cwd=HERE,
                   encoding="utf-8", errors="replace")
open(os.path.join(HERE, "omni_run.log"), "w", encoding="utf-8").write(
    r.stdout + "\n====STDERR====\n" + r.stderr[-4000:])
log(f"gen退出码{r.returncode}")
if r.returncode == 0 and os.path.exists(os.path.join(HERE, "omni_gen_result.json")):
    open(os.path.join(HERE, "DONE.flag"), "w").write("ok")
else:
    open(os.path.join(HERE, "FAIL.flag"), "w").write(f"exit{r.returncode}")
log("watcher 结束")
