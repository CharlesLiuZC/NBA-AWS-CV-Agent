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
    # run 数据(如 9-0 攻击波): 端值入白名单
    for x in (ev.get("run") or []):
        if isinstance(x, (list, tuple)):
            for y in x:
                add(y)
        else:
            add(x)
    # margin 区间: 句中允许引用区间端点本身(兼容 [[a,b]] 与 [a,b] 两种形态)
    for x in (ev.get("margin_s") or []):
        if isinstance(x, (list, tuple)):
            for y in x:
                add(y)
        else:
            add(x)
    # 可选扩展白名单(batch 总线用: 官方 metric 值等), 只进白名单不参与方向校验
    for x in (ev.get("extra") or []):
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


# ── v2 扩展(驱动源: artifacts/gold/narration_guard/num_cases.jsonl 24条冻结集) ──
_TEAM = {"火箭": "HOU", "休斯顿": "HOU", "独行侠": "DAL", "达拉斯": "DAL"}
_PERIOD = {"一": 1, "二": 2, "三": 3, "四": 4}
# 未来知识/读心措辞(方案 §2.1: 不把重建观测说成真实心理; §8 timeline 纪律)
_FORBIDDEN = ["就知道.*会", "早就知道", "未卜先知", "心里想", "已经预见"]
_RE_ATTR = re.compile(r"(火箭|休斯顿|独行侠|达拉斯)[^0-9]{0,6}(\d+)\s*比\s*(\d+)[^。]{0,4}(领先|落后|反超|扩大)")
_RE_RUN = re.compile(r"(\d+)\s*比\s*(\d+)\s*(?:的)?(?:攻击波|一波|小高潮)")
_RE_PERIOD = re.compile(r"第([一二三四五])节")
_RE_SCORE_N = re.compile(r"([零一二两三四五六七八九十百]+)\s*比\s*([零一二两三四五六七八九十百]+)")


def gate_numbers_v2(text: str, claim: dict) -> NumberGateResult:
    """v2 = v1 数字白名单 + 节次 + 比分归因方向 + run + 违禁措辞。"""
    ev = claim.get("evidence") or {}
    for pat in _FORBIDDEN:
        if re.search(pat, text):
            return NumberGateResult(False, [], f"违禁措辞(未来知识/读心): {pat}")
    m = _RE_PERIOD.search(text)
    if m and ev.get("period") is not None:
        if _PERIOD.get(m.group(1)) != ev["period"]:
            return NumberGateResult(False, [], f"节次错配: 第{m.group(1)}节 vs evidence period={ev['period']}")
    score = ev.get("score_team") or {}
    if score:
        m = _RE_ATTR.search(text)
        if m:
            team, x, y = _TEAM.get(m.group(1)), float(m.group(2)), float(m.group(3))
            sx, sy = score.get(team), score.get("HOU" if team == "DAL" else "DAL")
            if sx is None or (x, y) not in ((sx, sy), (sy, sx)):
                return NumberGateResult(False, [x, y], f"比分与证据不匹配: {m.group(1)} {x}:{y} vs {score}")
            if (x, y) == (sy, sx):
                return NumberGateResult(False, [], f"比分归属颠倒: {m.group(1)} 应为 {sx} 比 {sy}")
    run = ev.get("run")
    m = _RE_RUN.search(text)
    if m and run:
        if (float(m.group(1)), float(m.group(2))) not in [tuple(map(float, r)) for r in (run if isinstance(run[0], (list, tuple)) else [run])]:
            return NumberGateResult(False, [], f"run 数据无源: {m.group(0)}")
    return gate_numbers(text, claim)
