# -*- coding: utf-8 -*-
"""
CCTV 央视网 HLS 取流下载器
目标: [NBA]常规赛2月1日：独行侠VS火箭  1080P (3000kbps)
源:   https://dh5wx.cntv.kfcbest.com/asp/h5e/hls/3000/.../3000.m3u8
"""
import os, sys, time, hashlib, json
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://dh5wx.cntv.kfcbest.com/asp/h5e/hls/3000/0303000a/3/default/397493549a664831a228658b6892f871"
SEG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "segments")
N_SEG = 522          # 0.ts .. 521.ts
CONC = 16            # 并发数
RETRY = 5

def fetch(i, ua):
    import urllib.request
    url = f"{BASE}/{i}.ts"
    out = os.path.join(SEG_DIR, f"{i:04d}.ts")
    for attempt in range(1, RETRY + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            if len(data) < 1000:
                raise RuntimeError(f"too small: {len(data)}")
            with open(out, "wb") as f:
                f.write(data)
            return i, len(data), None
        except Exception as e:
            if attempt == RETRY:
                return i, 0, str(e)
            time.sleep(1.5 * attempt)
    return i, 0, "unknown"

def main():
    os.makedirs(SEG_DIR, exist_ok=True)
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
    todo = [i for i in range(N_SEG) if not os.path.exists(os.path.join(SEG_DIR, f"{i:04d}.ts"))]
    print(f"共 {N_SEG} 段，待下载 {len(todo)} 段，并发 {CONC}")
    t0 = time.time()
    done = 0; total_bytes = 0; errors = []
    with ThreadPoolExecutor(max_workers=CONC) as ex:
        futs = {ex.submit(fetch, i, ua): i for i in todo}
        for fut in as_completed(futs):
            i, n, err = fut.result()
            done += 1
            if err:
                errors.append((i, err))
            else:
                total_bytes += n
            if done % 50 == 0 or done == len(todo):
                el = time.time() - t0
                print(f"  进度 {done}/{len(todo)}  已下载 {total_bytes/1024/1024:.1f} MB  "
                      f"用时 {el:.0f}s  速度 {total_bytes/el/1024/1024 if el else 0:.2f} MB/s", flush=True)
    print("完成。")
    if errors:
        print(f"失败 {len(errors)} 段: {errors[:20]}")
        sys.exit(1)
    # 校验：拼接后写 concat 清单
    print("校验段完整性...")
    sizes = []
    for i in range(N_SEG):
        p = os.path.join(SEG_DIR, f"{i:04d}.ts")
        sizes.append(os.path.getsize(p))
    print(f"总大小 {sum(sizes)/1024/1024:.1f} MB，最小段 {min(sizes)}B，最大段 {max(sizes)}B")

if __name__ == "__main__":
    main()
