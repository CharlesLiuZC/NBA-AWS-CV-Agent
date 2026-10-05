# -*- coding: utf-8 -*-
"""[AutoDL] 拉取 OSS nba-frames/2026-02-01_独行侠vs火箭/ (CV标注帧资产) 到本地
结构保留: full/ sample/ annotated/(jpg+json); 断点=已存在同体积跳过; 并发16线程。
用法: /root/autodl-tmp/nba_dl/venv_ytasr/bin/python pull_nba_frames.py [--workers 16]
落盘: /root/autodl-tmp/nba_frames/2026-02-01_独行侠vs火箭/
"""
import os, sys, pathlib, argparse, time, datetime
BASE = pathlib.Path("/root/autodl-tmp/nba_dl")
sys.path.insert(0, str(BASE))
import oss2
from concurrent.futures import ThreadPoolExecutor, as_completed

PRE = "nba-frames/"
DEST = pathlib.Path("/root/autodl-tmp/nba_frames")

env = dict(l.split("=", 1) for l in (BASE / "oss_env.local").read_text().splitlines() if "=" in l)
bucket = oss2.Bucket(oss2.Auth(env["OSS_AK"].strip(), env["OSS_SK"].strip()),
                     env["OSS_ENDPOINT"].strip(), env["OSS_BUCKET"].strip())

def log(*a):
    print(*a, flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()
    objs = [(o.key, o.size) for o in oss2.ObjectIterator(bucket, prefix=PRE) if o.size > 0]
    total_gb = sum(s for _, s in objs) / 1e9
    log(f"[list] {len(objs)} objects, {total_gb:.2f} GB")
    stat = {"ok": 0, "skip": 0, "fail": 0}
    t0 = time.time()
    def pull(item):
        key, size = item
        rel = key[len(PRE):]
        dest = DEST / rel
        if dest.exists() and dest.stat().st_size == size:
            return "skip"
        dest.parent.mkdir(parents=True, exist_ok=True)
        for att in range(3):
            try:
                bucket.get_object_to_file(key, str(dest))
                return "ok"
            except Exception as e:
                if att == 2:
                    log(f"  [fail] {rel}: {repr(e)[:70]}")
                    return "fail"
                time.sleep(2 * (att + 1))
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = [ex.submit(pull, it) for it in objs]
        for i, fu in enumerate(as_completed(futs), 1):
            stat[fu.result()] += 1
            if i % 2000 == 0:
                dt = time.time() - t0
                log(f"  {i}/{len(objs)} ok={stat['ok']} skip={stat['skip']} fail={stat['fail']} "
                    f"{i/dt:.0f} obj/s")
    log(f"[DONE] ok={stat['ok']} skip={stat['skip']} fail={stat['fail']} "
        f"elapsed={(time.time()-t0)/60:.1f}min")
    (DEST / "_pull_done.json").write_text(datetime.datetime.now().isoformat(), encoding="utf-8")

if __name__ == "__main__":
    main()
