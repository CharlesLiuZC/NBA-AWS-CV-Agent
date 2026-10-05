# -*- coding: utf-8 -*-
"""三 verdict 模板路由 — 方案 §9.2 骨架的工程化。

输入 claim(方案 §7.1 结构 + window race 摘要), 输出 Hero 解说句(带 claim_ref)。
规则:
  1. 每句绑定 claim_ref; 模板只做填槽, 不自由生成;
  2. 球员名槽位: 优先 identity_confident 的角色名, 否则"持球人/接应点/防守人";
     不硬编码现役名单(方案 §9.2);
  3. 时间先后措辞 = D 派生话语, 必须带假设限定; 不显示伪精确秒数
     (粒度跟随输入: 只有区间就只说先后/接近, 方案 §9.2 末段);
  4. verdict 三值外(unsupported/insufficient)走第四模板: 诚实降级。
"""
from dataclasses import dataclass

from .variants import get_variants

VERDICTS = ("robust_open", "robust_closed", "indeterminate", "insufficient")

# 每个 verdict × 2 个风格变体(P0-B 语料库的种子; 全部过数字守门)
_TEMPLATES = {v: [it["text"] for it in get_variants(v)] for v in VERDICTS}


@dataclass
class HeroLine:
    t: float          # presentation 秒(Hero 时间轴)
    text: str
    claim_ref: str
    discourse: str    # O | D | S | F (方案 §2.1)
    verdict: str


def _slot(claim: dict, key: str, fallback: str) -> str:
    """槽位取值: claim 携带的命名槽优先, 身份不确定自动角色化。"""
    v = (claim.get("slots") or {}).get(key)
    if not v:
        return fallback
    return v if claim.get("identity_confident") else fallback


def render_hero_lines(claim: dict, style_idx: int = 0) -> list:
    """claim → Hero 解说句序列(3-5 句, 15-25s 预算由 duration 侧裁剪)。

    claim 契约(最小):
      verdict: robust_open|robust_closed|indeterminate|insufficient
      claim_id: str
      slots: {target, defender} (可空; 空则角色化)
      identity_confident: bool
    """
    verdict = claim.get("verdict")
    if verdict not in VERDICTS:
        verdict = "insufficient"
    tpl = _TEMPLATES[verdict][style_idx % len(_TEMPLATES[verdict])]
    text = tpl.format(
        target_slot=_slot(claim, "target", "弱侧接应点"),
        defender_slot=_slot(claim, "defender", "回位防守人"),
    )
    lines = [
        HeroLine(t=3.0, text="停一下，先看这一下发生了什么。", claim_ref=claim.get("claim_id", "?"),
                 discourse="O", verdict=verdict),
        HeroLine(t=5.0, text=text, claim_ref=claim.get("claim_id", "?"),
                 discourse="D", verdict=verdict),
    ]
    if verdict in ("robust_open", "robust_closed"):
        lines.append(HeroLine(
            t=11.0, text="这是当时可行性的解释，结果由比赛完成。",
            claim_ref=claim.get("claim_id", "?"), discourse="D", verdict=verdict))
    return lines
