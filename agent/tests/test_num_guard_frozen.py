# -*- coding: utf-8 -*-
"""冻结数字守门测试集交叉验证 — 标注线交付的 24 条独立用例(V7 证据)
集: artifacts/gold/narration_guard/num_cases.jsonl(冻结, 勿改)
evidence 映射: 从各 case 的 grounding 文档(t01/t09 记分牌、RUN 横幅、
官方 packet 演示)手工转录——模拟运行时 WorldState/gold 供给的 claim 证据。
运行: cd agent && python -m tests.test_num_guard_frozen
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from commentator.hero.gatekeeper import gate_numbers_v2

CASES = Path(__file__).resolve().parents[2] / "artifacts" / "gold" / "narration_guard" / "num_cases.jsonl"

# claim_ref.source_t → evidence(转录自 grounding; 运行时由 WorldState 提供)
EVID = {
    3296.5: {"period": 1, "score": [8, 13], "clock_s": [6, 7],
             "score_team": {"DAL": 8, "HOU": 13}},          # N01: t01 记分牌 8-13/6:07
    3315.5: {"score": [15, 8], "run": [9, 0],
             "score_team": {"HOU": 15, "DAL": 8}},          # N02/N03: t09 15-8 + 9-0 RUN
    7050.0: {"period": 3, "clock_s": [48]},                 # N04: 第三节 48 秒
    4964.0: {"score": [37, 40]},                            # N05: 37→40 比分演进
    3304.5: {"margin_s": [1.3]},                            # N06: 掩护间隔 1.3s
    2.7:    {"score": [42.6, 51.1]},                        # N07: 官方 xFG 演示双值
    3.6:    {"margin_s": [1.8]},                            # N08: 接触 1.8s
    # 其余 source_t(3302.5/3305.5/3310.5/3312.5/3359.36): 无正例 → 空证据, 全数字即拦
}


def main():
    rows = [json.loads(l) for l in CASES.open(encoding="utf-8")]
    assert len(rows) == 24, "冻结集应为 24 条(勿改)"
    ok = 0
    fails = []
    for r in rows:
        ev = dict(EVID.get(r["claim_ref"]["source_t"], {}))
        # clock/jersey 兼容字段
        claim = {"evidence": ev}
        res = gate_numbers_v2(r["utterance"], claim)
        want_block = (r["expectation"] == "拦截")
        passed = (not res.ok) == want_block
        ok += passed
        mark = "PASS" if passed else "FAIL"
        print(f"[{mark}] {r['case_id']} {r['split']}/{r.get('neg_type') or 'pos'} "
              f"{'拦截' if not res.ok else '放行'} {'' if passed else ' ← ' + res.reason[:60]}")
        if not passed:
            fails.append((r["case_id"], res.reason))
    rate = ok / len(rows)
    print(f"\nFROZEN GUARD: {ok}/24 = {rate:.1%} (V7 线 ≥90%)")
    out = Path(__file__).resolve().parent.parent / "eval" / "results" / "num_guard_frozen.json"
    out.write_text(json.dumps({"ok": ok, "total": 24, "rate": round(rate, 3),
                               "fails": fails, "set": str(CASES)}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(f"→ {out}")
    return 0 if rate >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())
