# -*- coding: utf-8 -*-
"""SageMaker Training Job 入口(防御版):自解压+全量日志回传+复跑 BasketJEV test 评测。
training channel = bj_aws_migrate.tgz(File 模式若未自动解压则现场解压)
code channel    = entry.tgz(eval_sm.py, split.json)
"""
import glob
import os
import sys
import tarfile
import traceback

TRAIN = "/opt/ml/input/data/training"
CODE = ("/opt/ml/code" if os.path.isfile("/opt/ml/code/split.json")
        else "/opt/ml/input/data/code")
OUTDIR = "/opt/ml/output/data"
os.makedirs(OUTDIR, exist_ok=True)
LOG = open(os.path.join(OUTDIR, "eval_sm.log"), "w", buffering=1)
sys.stdout = LOG
sys.stderr = LOG


def dump_dir(p, depth=2):
    for root, dirs, files in os.walk(p):
        lv = root[len(p):].count(os.sep)
        if lv > depth:
            dirs[:] = []
            continue
        print(f"[dir] {root} ({len(dirs)}d {len(files)}f) " +
              (" ".join(files[:8]) if lv == depth or len(dirs) == 0 else ""),
              flush=True)


print("=== bootstrap ===", flush=True)
print("cwd:", os.getcwd(), flush=True)
dump_dir("/opt/ml/input/data", depth=2)

# 若 tgz 未被 File 模式解压, 现场解压
tg = glob.glob(f"{TRAIN}/*.tgz") + glob.glob(f"{TRAIN}/*.tar.gz")
if tg and not os.path.isdir(f"{TRAIN}/basketjev"):
    print(f"extracting {tg[0]} ...", flush=True)
    with tarfile.open(tg[0]) as t:
        t.extractall(TRAIN)
    print("extract done", flush=True)
    dump_dir(TRAIN, depth=1)

assert os.path.isfile(f"{TRAIN}/basketjev/eval/evaluate.py"), "evaluate.py missing!"
assert os.path.isdir(f"{TRAIN}/decision_mm_test"), "decision_mm_test missing!"
assert os.path.isfile(f"{CODE}/split.json"), "split.json missing!"

CKPT = ("/opt/ml/input/data/ckpt/best.pt"
        if os.path.isfile("/opt/ml/input/data/ckpt/best.pt")
        else f"{TRAIN}/last.pt")
assert os.path.isfile(CKPT), f"no checkpoint at {CKPT}"

sys.path.insert(0, TRAIN)
sys.argv = [
    "evaluate.py",
    "--ckpt", CKPT,
    "--mmap-dir", f"{TRAIN}/decision_mm_test",
    "--split", f"{CODE}/split.json",
    "--temperature", "1.0836",
    "--out", f"{OUTDIR}/bj_test_report.json",
]

try:
    import runpy
    print("=== run evaluate.py ===", flush=True)
    runpy.run_path(f"{TRAIN}/basketjev/eval/evaluate.py", run_name="__main__")
    with open(f"{OUTDIR}/SUCCESS", "w") as f:
        f.write("basketjev-eval-on-aws-ok\n")
    print("EVAL_SM_DONE", flush=True)
except BaseException:
    traceback.print_exc(file=LOG)
    LOG.flush()
    raise
