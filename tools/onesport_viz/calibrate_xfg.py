# -*- coding: utf-8 -*-
"""xFG 估算 vs 真实 NBA 联盟均值对照（校准检查）。"""
import sys, os
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xfg

REF = [
    ("篮下空位",   0.6, 3.0, 0.70, "0-3ft 无人防守"),
    ("篮下贴防",   0.6, 0.3, 0.50, "0-3ft very tight"),
    ("上篮有干扰", 1.5, 1.0, 0.55, "3-6ft tight"),
    ("中距离空位", 4.5, 3.0, 0.45, "10-16ft wide open"),
    ("中距离紧逼", 4.5, 0.9, 0.35, "10-16ft tight"),
    ("长两分空位", 6.5, 3.0, 0.40, "16-23ft wide open"),
    ("三分空位",   7.5, 3.0, 0.39, "3PT wide open"),
    ("三分紧逼",   7.5, 0.9, 0.28, "3PT tight"),
    ("超远空位",   9.0, 3.0, 0.33, "30ft+"),
]
print(f"{'情形':<12}{'估算':>8}{'真实参考':>10}{'偏差':>9}   说明")
print("-" * 62)
errs = []
for name, d, dd, ref, note in REF:
    est = xfg.estimate(d, dd)["xfg"]
    err = (est - ref) * 100
    errs.append(abs(err))
    flag = "✓" if abs(err) <= 8 else ("~" if abs(err) <= 15 else "!")
    print(f"{name:<12}{est*100:>7.1f}%{ref*100:>9.0f}%{err:>+8.1f}%  {flag} {note}")
print("-" * 62)
print(f"平均绝对偏差: {sum(errs)/len(errs):.1f} 个百分点")
print("（估算模型为公开口径近似，非 NBA 专有模型；偏差在 ±8pt 内视为可用）")
