# -*- coding: utf-8 -*-
"""22 变体全量 TTS 真波形实测 → 时长表(V7 证据强化)
输出: agent/eval/results/hero_variant_durations.json
用法: cd agent && python -m tests.measure_variant_durations
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from commentator.hero.variants import VARIANTS
from commentator.hero.duration import measure_duration

OUT = Path(__file__).resolve().parent.parent / "eval" / "results" / "hero_variant_durations.json"


def main():
    table = {}
    for v, items in VARIANTS.items():
        table[v] = []
        for i, it in enumerate(items):
            # 填槽后实测(角色化槽位=最长情况, 具名更短, 保守估计)
            text = it["text"].format(target_slot="弱侧接应点", defender_slot="回位防守人")
            d = measure_duration(text, f"var_{v}_{i}")
            table[v].append({"idx": i, "tone": it["tone"], "rate": it["rate"],
                             "energy": it["energy"], "note": it["note"],
                             "dur_s": round(d, 2)})
            print(f"[{v}#{i}] {d:.2f}s {it['tone']}/{it['rate']} {it['note']}", flush=True)
    OUT.write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(x) for x in table.values())
    print(f"\nDURATION TABLE: {n} variants → {OUT}")


if __name__ == "__main__":
    main()
