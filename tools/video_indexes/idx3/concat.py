# -*- coding: utf-8 -*-
"""按序号拼接所有 TS 分段 -> 单个 full.ts（纯二进制拼接，无转码）"""
import os
D = os.path.dirname(os.path.abspath(__file__))
SEG = os.path.join(D, "segments")
OUT = os.path.join(D, "full.ts")
N = 522
with open(OUT, "wb") as fo:
    total = 0
    for i in range(N):
        p = os.path.join(SEG, f"{i:04d}.ts")
        if not os.path.exists(p):
            raise SystemExit(f"缺少分段: {p}")
        with open(p, "rb") as fi:
            while True:
                b = fi.read(1024 * 1024)
                if not b:
                    break
                fo.write(b)
                total += len(b)
    print(f"拼接完成: {OUT}")
    print(f"总字节: {total}  ({total/1024/1024:.1f} MB)")
