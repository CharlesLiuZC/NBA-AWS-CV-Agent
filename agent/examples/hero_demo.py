# -*- coding: utf-8 -*-
"""hero 模块端到端集成样例 — 给 T5(VisualSpec)/T6(Narration) 接线方的可运行演示。

角色声明: 本 demo 的 claim 为 **demo_input**(模拟 T3 WindowRace 产出),
只演示接口契约与守门行为, 不构成任何 Gate 证据(方案 §13 demo/benchmark 分离)。
流程: demo claim → 预算选句 → 渲染 → 守门 v2 → TTS 时长 → 撤回重放(M3)
输出: eval/results/hero_demo_output.json (CommentaryPlan 雏形)
运行: cd agent && python -m examples.hero_demo
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from commentator.hero import render_hero_lines, apply_withdrawals, measure_and_fit
from commentator.hero.gatekeeper import gate_lines, gate_numbers_v2
from commentator.hero.duration import pick_by_budget
from commentator.hero.templates import VERDICTS

OUT = Path(__file__).resolve().parent.parent / "eval" / "results" / "hero_demo_output.json"

# demo claim: 形如 T3 WindowRaceEnvelope 的消费者视角摘要(字段=hero 模块契约)
DEMO_CLAIM = {
    "claim_id": "demo_wr_0001",
    "verdict": "robust_closed",
    "as_of": {"run_id": "demo", "seg_id": 0, "t0": 3304.5},
    "slots": {"defender": None},          # 身份未确信 → 自动角色化
    "identity_confident": False,
    "evidence": {"period": 1, "margin_s": [0.4, 1.2]},  # demo 证据(勿当真实)
    "meta": {"role": "demo_input"},
}


def stage(title):
    print(f"\n════ {title} ════")


def main():
    plan = {"claim": DEMO_CLAIM, "role": "demo_input", "stages": []}

    stage("1. 预算选句(剩余 8s, 要信息最密)")
    idx = pick_by_budget(DEMO_CLAIM["verdict"], 8.0, "longest")
    plan["stages"].append({"pick_variant_idx": idx})

    stage("2. 渲染 Hero 句")
    lines = render_hero_lines(DEMO_CLAIM, style_idx=idx)
    for ln in lines:
        print(f"  [{ln.t:>5.1f}s][{ln.discourse}] {ln.text}")

    stage("3. 数字守门 v2")
    gated = gate_lines(lines, DEMO_CLAIM)
    blocked = sum(1 for a, b in zip(lines, gated) if a.text != b.text)
    print(f"  被降级句: {blocked}(预期 0, 模板构造性无数字)")
    for ln in gated:
        r = gate_numbers_v2(ln.text, DEMO_CLAIM)
        assert r.ok or getattr(ln, "_gate_blocked", False), r.reason

    stage("4. TTS 时长实测(15-25s 预算)")
    kept, total, status = measure_and_fit(gated, tag="demo_hero")
    print(f"  总时长 {total}s → {status}")

    stage("5. 撤回重放(M3 几何失效 → verdict 句静默)")
    after, n_wd = apply_withdrawals(
        kept, [{"claim_ref": DEMO_CLAIM["claim_id"], "reason": "geometry_invalidation"}])
    print(f"  撤回 {n_wd} 句, 存活 {len(after)}/{len(kept)}(严重撤回=静默)")

    stage("6. 三 verdict 路由快览")
    for v in VERDICTS:
        c2 = dict(DEMO_CLAIM, verdict=v)
        l2 = render_hero_lines(c2, style_idx=0)
        print(f"  {v:<14} → {l2[1].text[:38]}…")

    plan["stages"] += [{"lines": [{"t": l.t, "text": l.text, "discourse": l.discourse,
                                   "claim_ref": l.claim_ref} for l in kept],
                        "tts_total_s": total, "tts_status": status,
                        "withdrawn": n_wd, "after_withdraw": len(after)}]
    OUT.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nCommentaryPlan(demo) → {OUT}")


if __name__ == "__main__":
    main()
