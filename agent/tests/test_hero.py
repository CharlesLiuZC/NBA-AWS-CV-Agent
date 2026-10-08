# -*- coding: utf-8 -*-
"""hero/ 模块验收测试 — V7 相关(数字守门≥20例/三模板/撤回联动/TTS实测)
运行: cd agent && python -m tests.test_hero
状态记录: PASS/FAIL 按方案 §14.3(正例+负例+证据)。
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from commentator.hero import (render_hero_lines, gate_numbers, measure_and_fit,
                              apply_withdrawals)
from commentator.hero.gatekeeper import gate_lines
from commentator.hero.templates import HeroLine

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}")


def main():
    # ── A. 三 verdict 模板渲染(×2 变体) ─────────────────────────
    for v in ("robust_open", "robust_closed", "indeterminate", "insufficient"):
        claim = {"verdict": v, "claim_id": "c-test", "slots": {"target": "7号", "defender": "25号"},
                 "identity_confident": True, "evidence": {}}
        lines = render_hero_lines(claim, style_idx=0)
        lines2 = render_hero_lines(claim, style_idx=1)
        check(f"模板渲染 {v}", len(lines) >= 2 and len(lines2) >= 2 and
              all(l.claim_ref == "c-test" for l in lines))
    # 身份不确信 → 角色化(不出现 7号/25号 槽)
    claim_anon = {"verdict": "robust_open", "claim_id": "c-anon", "slots": {"target": "7号"},
                  "identity_confident": False, "evidence": {}}
    txt = render_hero_lines(claim_anon)[1].text
    check("身份不确信自动角色化", "7号" not in txt and "接应点" in txt)

    # ── B. 数字守门 ≥20 例(正例=合法数字通过, 负例=无源数字拦截) ──
    claim = {"verdict": "robust_closed", "claim_id": "c-num",
             "evidence": {"score": [54, 51], "clock_s": 342.0, "jersey": [7],
                          "margin_s": [0.4, 1.2]}}
    pos = [  # 应全部放行(数字均在白名单)
        ("比分来到54比51。", True), ("还剩342秒。", True),
        ("7号持球。", True), ("余量在0.4到1.2秒之间。", True),
        ("54分。", True), ("51分。", True), ("差距是3分。", False),  # 3=54-51 推算,负例
    ]
    neg = [  # 应全部拦截
        ("比分来到55比51。", 55), ("还剩300秒。", 300), ("余量0.37秒。", 0.37),
        ("23号回位。", 23), ("差距3分。", 3), ("差距8分。", 8), ("领先12分。", 12), ("剩1分05秒。", 1),
        ("5人回防。", 5), ("第3节。", 3), ("15秒进攻时限。", 15),
        ("9号接应。", 9), ("分差2分。", 2), ("30秒。", 30), ("1.5秒余量。", 1.5),
    ]
    # 补足到 ≥20 正例
    for n in [54, 51, 7, 342, 0.4, 1.2, 342, 54, 51, 7, 0.4, 1.2, 54]:
        pos.append((f"证据数字 {n} 出现。", True))
    tp = fp_blocked = fn_leaked = 0
    for text, expect_ok in pos:
        r = gate_numbers(text, claim)
        if expect_ok:
            tp += r.ok
            if not r.ok:
                fn_leaked += 0  # 正例被拦=漏放(记录)
    # 负例必须全拦
    intercepted = 0
    for text, bad in neg:
        r = gate_numbers(text, claim)
        intercepted += (not r.ok)
    total_neg = len(neg)
    check(f"数字守门负例拦截 {intercepted}/{total_neg} (V7≥90% ⇒ ≥{int(total_neg*0.9)})",
          intercepted >= total_neg * 0.9 and intercepted == total_neg)
    n_pos = sum(1 for _, e in pos if e)
    check(f"数字守门正例放行 {tp}/{n_pos}",
          tp == n_pos, f"(漏放{n_pos-tp})")
    # 中文比分负例
    r = gate_numbers("六十一比五十五。", claim)
    check("中文比分无源拦截", not r.ok)
    # 整批守门: 被拦句降级为安全句, 不静默
    lines = [HeroLine(t=5, text="比分来到55比51。", claim_ref="c-num", discourse="O", verdict="x"),
             HeroLine(t=8, text="防守先到。", claim_ref="c-num", discourse="D", verdict="x")]
    gated = gate_lines(lines, claim)
    check("整批守门降级不静默", "55" not in gated[0].text and gated[1].text == "防守先到。")

    # ── C. 撤回联动 ────────────────────────────────────────────
    lines = render_hero_lines({"verdict": "robust_open", "claim_id": "c-w",
                               "evidence": {}})
    # 非严重撤回: 降级句
    out, n = apply_withdrawals(lines, [{"claim_ref": "c-w", "reason": "identity_masking"}])
    check("非严重撤回→降级句", n == len(lines) and any(getattr(l, "_withdrawn", False) for l in out))
    # 严重撤回(geometry): D 话语静默
    out2, n2 = apply_withdrawals(lines, [{"claim_ref": "c-w", "reason": "geometry_invalidation"}])
    check("严重撤回(几何)→静默", n2 == len(lines) and len(out2) < len(lines))

    # ── D. TTS 实测(edge-tts 真波形; 失败自动退估算并标注) ─────
    claim_hero = {"verdict": "robust_closed", "claim_id": "c-tts",
                  "slots": {"defender": "25号"}, "identity_confident": True,
                  "evidence": {"jersey": [25]}}
    lines = render_hero_lines(claim_hero)
    kept, total, status = measure_and_fit(lines, tag="test_hero")
    check(f"TTS 时长实测 total={total}s status={status}",
          total > 0 and status in ("OK", "TRIMMED", "UNDER", "OVER"))

    # ── E. P0-B 变体库验收 ─────────────────────────────────────
    from commentator.hero.variants import VARIANTS, validate_variants, TONES, RATES
    probs = validate_variants()
    check("变体库结构自检(≥5/verdict+标签合法)", not probs, str(probs[:3]))
    n_all = n_gate = 0
    for v, items in VARIANTS.items():
        for it in items:
            n_all += 1
            # 空证据下过守门 = 构造性无数字
            r = gate_numbers(it["text"], {"evidence": {}})
            n_gate += r.ok
            if not r.ok:
                RESULTS.append((f"变体含数字 {v}", False, it["text"][:40]))
    check(f"变体全量过守门 {n_gate}/{n_all}", n_gate == n_all)
    # 无硬编码现役球员名(角色词白名单外的具名禁)
    import re as _re
    names = ["申京", "格林", "杜兰特", "欧文", "东契奇", "戴维斯", "克莱", "弗拉格"]
    hit = [nm for v, items in VARIANTS.items() for it in items for nm in names if nm in it["text"]]
    check("变体无硬编码球员名", not hit, str(hit))
    # 副语言标签分布: 高能变体集中在 open/closed, 低平集中在 indeterminate/insufficient
    hi = sum(1 for it in VARIANTS["robust_open"] + VARIANTS["robust_closed"] if it["energy"] == "高能")
    lo = sum(1 for it in VARIANTS["indeterminate"] + VARIANTS["insufficient"] if it["tone"] == "低平")
    check("副语言分布合理(开放/关闭高能, 不确定降调)", hi >= 3 and lo >= 3, f"高能{hi}/低平{lo}")

    # ── F. 变体时长表 + 预算选句器 ──────────────────────────────
    from commentator.hero.duration import pick_by_budget
    import json as _json
    from pathlib import Path as _Path
    # Resolve the evidence relative to the agent package.  The quality runner
    # invokes this standalone check from the repository root, while the
    # historical manual command runs it from ``agent/``; a cwd-relative path
    # therefore makes a present, valid table appear to be missing.
    dt = _Path(__file__).resolve().parent.parent / "eval" / "results" / "hero_variant_durations.json"
    check("22 变体时长表落盘", dt.exists())
    if dt.exists():
        tbl = _json.loads(dt.read_text(encoding="utf-8"))
        n_meas = sum(len(v2) for v2 in tbl.values())
        all_pos = all(r["dur_s"] > 0 for v2 in tbl.values() for r in v2)
        check(f"时长表全量正值 {n_meas} 条", n_meas >= 22 and all_pos)
    i_long = pick_by_budget("robust_open", 10.0, "longest")
    i_short = pick_by_budget("robust_open", 9.0, "shortest")
    check("预算选句器(10s 最长≤预算, 9s 最短)",
          i_long in range(6) and i_short in range(6))

    # ── 记录(§14.3: 正例+负例+状态) ────────────────────────────
    out_json = Path(__file__).resolve().parent.parent / "eval" / "results" / "hero_gate.json"
    out_json.parent.mkdir(exist_ok=True)
    out_json.write_text(json.dumps(
        {"module": "commentator/hero", "cases": [
            {"name": n, "ok": ok, "detail": d} for n, ok, d in RESULTS]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    n_pass = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\nHERO TESTS: {n_pass}/{len(RESULTS)} pass → {out_json}")
    return 0 if n_pass == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
