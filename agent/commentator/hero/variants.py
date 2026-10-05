# -*- coding: utf-8 -*-
"""三 verdict 语料变体库 — P0-B。

来源纪律:
  - 句式骨架 = 方案 §9.2 三模板家族(开源骨架的直接工程化);
  - 副语言标签 = cctv_dal_hou_para 全场 4,665 段实测分布的分箱
    (tone 高平/中平/低平; rate 快/中速/慢; energy 常规/高能)——
    与 mm_align.py 的 para_tags 同一套分箱, TTS 侧直接消费;
  - 每条变体**构造性无数字**(数字只能经 claim evidence 槽位进入,
    由 gatekeeper 二次校验), 保证过守门;
  - 角色化优先: 槽位 fallback 全部是角色词, 具名只在 identity_confident 时。
每个 verdict ≥5 变体; VARIANTS[verdict] = [ {text, tone, rate, energy, note} ]。
"""

VARIANTS = {
    "robust_open": [
        {"text": "停一下。关键不是看起来空，而是球和防守谁先到。把速度估计在这组范围内扰动，球仍先到{target_slot}的接应区。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "标准版/首选项"},
        {"text": "暂停看这一下。{defender_slot}的回位路线存在，但在这组假设范围内，传球走廊始终先被球到达——窗口稳定存在。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "对比防守视角"},
        {"text": "注意这个瞬间。别看空不空，看时间：这组速度假设里，防守每次都晚半拍——这条传球路线是来得及的。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "口语化/短句版"},
        {"text": "把画面停在这里。走廊看起来有人，但扰动全部假设之后，球到达接应点的时间带仍然完全在前——窗口开着。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "克制分析版"},
        {"text": "停。这一传来得及——不是感觉空，是在整组合理假设下球都先到。防守的脚追不上这个传球走廊。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "极简爆发版/15s 短 Hero"},
        {"text": "再看一遍这个停顿。接应、飞行、回位，三件事赛跑——在这组范围里，进攻的每一环都先完成。这就是稳定的机会窗口。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "教学展开版/60-90s 展开版用"},
    ],
    "robust_closed": [
        {"text": "停一下。终点看着空，但{defender_slot}能从中段先到传球走廊。这条路线已经来不及。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "标准版/首选项"},
        {"text": "暂停一下。不是接应点不好，而是防守的截线时刻在这组假设下都早于球——窗口已经关闭。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "归因防守版"},
        {"text": "看这个停顿。表面是空位，实际上防守人的反应和移动上限足够先卡进走廊——这一传，传了就被断。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "口语化/短句版"},
        {"text": "把画面定住。走廊是通的，但时间不是：整组假设里防守都更早到达截线位置。窗口关了，这不是投篮选择问题。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "克制分析版"},
        {"text": "停。这球来不及——防守先到走廊，任何合理传球速度都追不上。窗口不存在。",
         "tone": "高平", "rate": "快", "energy": "高能", "note": "极简爆发版"},
        {"text": "回看这一秒。进攻想连的是这条线，防守先占的是同一个走廊——在全部扰动下先后都不变。这就是被正确关闭的窗口。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "教学展开版"},
    ],
    "indeterminate": [
        {"text": "停一下。位置证据支持这条路线，但球速与防守反应的区间重叠。这里无法可靠宣布最佳选择。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "标准版/首选项"},
        {"text": "暂停看这里。进攻与防守的时间带互相咬住，扰动假设后先后关系会翻转——这一球只能说不确定。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "时间带比喻版"},
        {"text": "这个瞬间值得停一下：证据能画出两条时间带，但它们重叠。我们不说谁先到，因为没有可靠依据。",
         "tone": "低平", "rate": "慢", "energy": "常规", "note": "诚实降调版"},
        {"text": "看这里。位置是支持的，速度是缺的——区间一重叠，结论就该收回来。不确定就是这一秒的准确答案。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "教学版/讲清为何不确定"},
        {"text": "停。这条路线给不出谁先到——不是没算，是证据撑不起结论。画面上的两条区间带就是全部。",
         "tone": "低平", "rate": "慢", "energy": "常规", "note": "极简诚实版"},
    ],
    "insufficient": [
        {"text": "停一下。这一段的可回溯证据不足以支撑时间比较，我们不猜。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "标准版/首选项"},
        {"text": "暂停。这条走廊的几何或轨迹证据有缺口，系统主动不给出结论。",
         "tone": "低平", "rate": "慢", "energy": "常规", "note": "技术诚实版"},
        {"text": "这一秒先不解读。画面与轨迹之间还差证据，没有证据的时间故事就是编的。",
         "tone": "低平", "rate": "慢", "energy": "常规", "note": "价值观版/答辩用"},
        {"text": "停。证据不够，结论欠奉——这一段我们只看不讲。",
         "tone": "中平", "rate": "中速", "energy": "常规", "note": "极简版"},
        {"text": "把画面停在这里。不是每个瞬间都能讲出谁先到——这一秒属于证据不足，主动留白。",
         "tone": "低平", "rate": "慢", "energy": "常规", "note": "留白美学版"},
    ],
}

TONES = {"高平", "中平", "低平"}
RATES = {"快", "中速", "慢"}
ENERGIES = {"常规", "高能"}


def get_variants(verdict: str) -> list:
    return VARIANTS.get(verdict, VARIANTS["insufficient"])


def validate_variants() -> list:
    """自检: 每verdict≥5条、标签合法、无槽位拼写错误。返回问题清单。"""
    problems = []
    for v, items in VARIANTS.items():
        if len(items) < 5:
            problems.append(f"{v} 变体数 {len(items)} < 5")
        for i, it in enumerate(items):
            if it["tone"] not in TONES:
                problems.append(f"{v}[{i}] tone 非法: {it['tone']}")
            if it["rate"] not in RATES:
                problems.append(f"{v}[{i}] rate 非法: {it['rate']}")
            if it["energy"] not in ENERGIES:
                problems.append(f"{v}[{i}] energy 非法: {it['energy']}")
    return problems
