# -*- coding: utf-8 -*-
"""撤回联动 — 方案 §8: claim withdrawn → 对应解说句降级/静默。

输入: HeroLine 序列 + 撤回事件列表 [{claim_ref, reason}]。
行为: 命中句替换为诚实降级句(或整句静默, 由 severity 决定);
      verdict 主句被撤 → 整段退 insufficient 模板(不硬讲)。
"""
SEVERE = ("geometry_invalidation", "corridor_evidence_removal",
          "official_join_ambiguity")  # 这些撤回直接摧毁 verdict
DEGRADE_TEXT = "刚才那条结论的证据被撤回了，这一段我们不说。"


def apply_withdrawals(lines, withdrawals):
    """withdrawals: [{claim_ref, reason}] → (new_lines, n_withdrawn)"""
    wd = {w["claim_ref"]: w.get("reason", "") for w in withdrawals}
    if not wd:
        return list(lines), 0
    out, n = [], 0
    verdict_killed = any(ln.claim_ref in wd and ln.discourse == "D" and
                         wd[ln.claim_ref] in SEVERE for ln in lines)
    for ln in lines:
        if ln.claim_ref in wd:
            n += 1
            reason = wd[ln.claim_ref]
            if verdict_killed or reason in SEVERE:
                continue  # 静默(整段退模板由调用方用 insufficient 重渲)
            replacement = ln.__class__(**{**ln.__dict__, "text": DEGRADE_TEXT})
            replacement._withdrawn = True
            out.append(replacement)
        else:
            out.append(ln)
    return out, n
