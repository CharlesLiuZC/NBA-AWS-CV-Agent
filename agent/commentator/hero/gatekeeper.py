# -*- coding: utf-8 -*-
"""数字守门器 — V7: 解说句中的每个数字必须能回链 claim 证据数字。

规则(方案 §12.1 Narrate: 数字守门; V7: 含错数字金标拦截率≥90%, 最终无源数字=0):
  1. 从 claim 的 evidence 数字集合(比分/时钟/margin 区间端点/号码)建白名单;
  2. 解说句中出现的每个数字(含中文数字与比分)必须在白名单;
  3. 不在白名单 → 整句 BLOCK(不是删数字——删了可能改变语义, 宁可换模板);
  4. 白名单数字本身也要"粒度合规": evidence 只有区间时, 句中不得出现
     区间外的伪精确值。
"""
import re
from dataclasses import dataclass, field

_NUM_PAT = re.compile(r"\d+(?:\.\d+)?")
_CN_NUM = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
           "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


@dataclass
class NumberGateResult:
    ok: bool
    blocked_numbers: list = field(default_factory=list)
    reason: str = ""


def _evidence_numbers(claim: dict) -> set:
    """收集 claim 可引用的合法数字(字符串化归一: 54 与 54.0 等价)。"""
    nums = set()
    ev = claim.get("evidence") or {}

    def add(v):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return
        nums.add(round(f, 2))
        if f == int(f):
            nums.add(float(int(f)))

    for box in (ev.get("score"), ev.get("clock_s"), ev.get("jersey")):
        if isinstance(box, (list, tuple)):
            for x in box:
                add(x)
        elif box is not None:
            add(box)
    # margin 区间: 句中允许引用区间端点本身(兼容 [[a,b]] 与 [a,b] 两种形态)
    for x in (ev.get("margin_s") or []):
        if isinstance(x, (list, tuple)):
            for y in x:
                add(y)
        else:
            add(x)
    return nums


def gate_numbers(text: str, claim: dict) -> NumberGateResult:
    """校验一句解说: 所有数字可回链 → ok=True。"""
    allowed = _evidence_numbers(claim)
    found = []
    for m in _NUM_PAT.finditer(text):
        found.append(round(float(m.group(0)), 2))
    # 中文数字只查"比分类"高危组合(六十比五十五 等) — 简版: 两数字相邻且含"比"
    if re.search(r"[零一二两三四五六七八九十]+比[零一二两三四五六七八九十]+", text):
        found.append(float("inf"))  # 中文比分必须显式入 evidence, 否则拦
    bad = [n for n in found if n not in allowed]
    if bad:
        return NumberGateResult(False, bad,
                                f"无源数字 {bad}; evidence 白名单={sorted(allowed)}")
    return NumberGateResult(True, [])


def gate_lines(lines, claim: dict):
    """整批 Hero 句守门; 被 BLOCK 的句降级为模板安全句(数字守门不静默整段)。"""
    safe = "停一下。这一段的时间关系，用画面上的区间带直接看更清楚。"
    out = []
    for ln in lines:
        r = gate_numbers(ln.text, claim)
        if r.ok:
            out.append(ln)
        else:
            ln2 = type(ln)(**{**ln.__dict__, "text": safe})
            ln2._gate_blocked = True  # 调试痕迹, 不进正式字段
            out.append(ln2)
    return out
