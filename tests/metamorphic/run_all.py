#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""六类撤回案例清单/状态一览(A-4 验收入口)。
用法: D:/anaconda3/python.exe tests/metamorphic/run_all.py --list
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES  # noqa: E402


def main():
    print(f"{'id':34} {'status':10} depends")
    print("-" * 72)
    for c in sorted(CASES, key=lambda x: x["priority"]):
        print(f"{c['id']:34} {c['status']:10} {','.join(c['depends'])}")
    n = sum(1 for c in CASES if c["status"] == "NOT_RUN")
    print("-" * 72)
    print(f"total=6 NOT_RUN={n} (T3/T4/T7 Owner 落地后逐案启用; 本清单非 Gate 结果)")


if __name__ == "__main__":
    sys.exit(main())
