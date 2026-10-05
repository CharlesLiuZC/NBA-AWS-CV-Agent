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

VERDICTS = ("robust_open", "robust_closed", "indeterminate", "insufficient")

# 每个 verdict × 2 个风格变体(P0-B 语料库的种子; 全部过数字守门)
_TEMPLATES = {
    "robust_open": [
        "停一下。关键不是看起来空，而是球和防守谁先到。把速度估计在这组范围内扰动，球仍先到{target_slot}的接应区。",
        "暂停看这一下。{defender_slot}的回位路线存在，但在这组假设范围内，传球走廊始终先被球到达——窗口稳定存在。",
    ],
    "robust_closed": [
        "停一下。终点看着空，但{defender_slot}能从中段先到传球走廊。这条路线已经来不及。",
        "暂停一下。不是接应点不好，而是防守的截线时刻在这组假设下都早于球——窗口已经关闭。",
    ],
    "indeterminate": [
        "停一下。位置证据支持这条路线，但球速与防守反应的区间重叠。这里无法可靠宣布最佳选择。",
        "暂停看这里。进攻与防守的时间带互相咬住，扰动假设后先后关系会翻转——这一球只能说不确定。",
    ],
    "insufficient": [
        "停一下。这一段的可回溯证据不足以支撑时间比较，我们不猜。",
        "暂停。这条走廊的几何或轨迹证据有缺口，系统主动不给出结论。",
    ],
}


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
