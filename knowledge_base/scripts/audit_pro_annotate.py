# -*- coding: utf-8 -*-
"""pro_annotate 产物审计: 每个 __<job>.json 必须含该 job 的顶层期望槽位键。
坏产物移入 _quarantine/(移动不删除, 符合删除禁令); FAIL 留痕 .raw.txt 单独统计。
用法: python audit_pro_annotate.py [目录名]  (缺省审计全部子目录)
"""
import sys, json, pathlib

KB = pathlib.Path(r"D:\Desktop\NBA AWS\knowledge_base\processed\pro_annotate")
EXPECTED = {
    "identify": "players", "space_gravity": "space_field", "gaze_biomech": "gaze_biomech",
    "win_impact": "win_context", "counterfactual_pro": "counterfactual_pro",
    "commentary_pro": "commentary_pro",
}
QUAR = KB / "_quarantine"
QUAR.mkdir(exist_ok=True)

def audit_dir(outd):
    moved = ok = raw = 0
    for f in sorted(outd.glob("*.json")):
        if "__" not in f.name:
            continue
        job = f.name.split("__", 1)[1].replace(".json", "")
        exp = EXPECTED.get(job)
        if not exp:
            continue
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            j = None
        if isinstance(j, dict) and exp in j:
            ok += 1
        else:
            f.rename(QUAR / f.name)
            moved += 1
    raw = len(list(outd.glob("*.raw.txt")))
    return ok, moved, raw

if __name__ == "__main__":
    targets = [KB / sys.argv[1]] if len(sys.argv) > 1 else \
        [d for d in KB.iterdir() if d.is_dir() and d.name != "_quarantine"]
    total_ok = total_bad = total_raw = 0
    for d in targets:
        ok, moved, raw = audit_dir(d)
        total_ok += ok; total_bad += moved; total_raw += raw
        if ok or moved or raw:
            print(f"{d.name}: ok={ok} quarantined={moved} raw_failures={raw}")
    print(f"TOTAL: ok={total_ok} quarantined={total_bad} raw_failures={total_raw}")
