# -*- coding: utf-8 -*-
"""
xFG% 预期命中率模型（NBA 官方口径的近似实现）
═══════════════════════════════════════════════════════════════════════════
## 官方定义（NBA 中国官网 /inside-the-game/glossary）

    xFG% 预期命中率
    定义：基于球员追踪数据，每次投篮情况下，NBA 普通球员的预期投篮命中率。

配套指标：FG%（实际）、FG%+（实际−预期）、MADE xFG%、MISS xFG%、MIN xFG% MADE、
2PT xFG%、3PT xFG%、DEF DIST（出手瞬间球与防守者距离）、DEF PS（防守压力）。

## 本实现的性质（**必须明确**）

NBA 的 xFG% 是**专有模型**，输入是完整的球员追踪数据（每秒 25 帧的 10 人坐标 + 球）。
我们手上没有这个模型，也拿不到它的权重。

所以本模块做的是**可解释的近似**：

    xFG% ≈ 基础命中率(距离, 二分/三分)
         × 防守距离系数(DEF DIST)
         × 出手方式系数(style)
         × 防守压力系数(DEF PS)
         × 体能/节次修正(可选)

基础命中率取自**公开的 NBA 联盟平均投篮分布**；各系数是可调参数（见 COEF）。
**输出应标注为「估算 xFG%」**，与实际官方值区分。若分析数据里带官方 xFG%，
应当同时显示两个值（这正是需求要的「预测值 + 官方值」）。

可解释性是刻意设计：解说要能说清"为什么这球难"，而不是给个黑箱数字。
"""

import math

# ═══ 基础命中率：按距离分档（NBA 联盟平均，2023-25 三个赛季粗略值）═══
BASE_BANDS = [
    # (最小距离m, 最大距离m, 基础命中率)
    (0.00, 0.91, 0.660),    # 0–3 ft   篮下
    (0.91, 1.83, 0.560),    # 3–6 ft
    (1.83, 3.05, 0.455),    # 6–10 ft
    (3.05, 4.88, 0.410),    # 10–16 ft
    (4.88, 7.01, 0.395),    # 16–23 ft 长两分
    (7.01, 7.62, 0.365),    # 23–25 ft 三分线附近
    (7.62, 9.14, 0.355),    # 25–30 ft
    (9.14, 12.00, 0.305),   # 30–39 ft 超远
    (12.00, 99.0, 0.080),   # 39 ft+   半场抛
]

# ═══ 防守距离系数（DEF DIST：出手瞬间球与最近防守者的距离）═══
DEF_DIST_COEF = [
    (0.00, 0.61, 0.62),   # 0–2 ft  贴脸
    (0.61, 1.22, 0.78),   # 2–4 ft  紧逼
    (1.22, 1.83, 0.92),   # 4–6 ft  有干扰
    (1.83, 2.44, 1.02),   # 6–8 ft  半空位
    (2.44, 3.05, 1.10),   # 8–10 ft 空位
    (3.05, 99.0, 1.16),   # 10 ft+  大空位
]

# ═══ 出手方式系数 ═══
STYLE_COEF = {
    "dunk": 1.55, "alley_oop": 1.42, "layup": 1.12, "tip": 1.05,
    "hook": 0.98, "floater": 0.94, "putback": 0.96, "bank": 1.06,
    "jumper": 1.00, "fadeaway": 0.86,
}

# ═══ 防守压力系数（DEF PS：NBA 专有算法；此处用受迫程度近似）═══
DEF_PS_COEF = {
    "wide_open": 1.00,   # 无人在 6 ft 内
    "open":      0.97,
    "tight":     0.90,
    "very_tight": 0.84,
}

# ═══ 场景修正 ═══
CONTEXT_COEF = {
    "catch_and_shoot": 1.03,   # 接球就投（有准备）
    "pull_up":        0.97,    # 干拔
    "off_screen":     0.95,    # 借掩护跑出来投
    "late_clock":     0.88,    # 24 秒将尽被迫出手
    "clutch":         0.95,    # 关键时刻（心理压力）
    "fastbreak":      1.08,    # 快攻（防守未落位）
    "second_chance":  0.98,    # 二次进攻
}

STYLE_CN = {
    "dunk": "扣篮", "alley_oop": "空接", "layup": "上篮", "tip": "拨球",
    "hook": "勾手", "floater": "抛投", "putback": "补篮", "bank": "打板",
    "jumper": "跳投", "fadeaway": "后仰跳投",
}


def _band(table, v):
    for lo, hi, coef in table:
        if lo <= v < hi:
            return coef
    return table[-1][2]


def defense_sensitivity(dist_m):
    """防守惩罚的距离敏感度 k。

    关键校准：**同一个防守距离，对近距离投篮的杀伤远小于对远距离投篮**。
    一个贴防下的上篮仍是好机会（约 50%）；一个贴防下的三分几乎是废球（约 25%）。
    所以惩罚要按出手距离缩放：
        k < 1  → 惩罚减弱（篮下）
        k > 1  → 惩罚放大（外线）
    """
    if dist_m <= 1.0:
        return 0.72
    if dist_m <= 2.5:
        return 0.85
    if dist_m <= 4.5:
        return 1.00
    if dist_m <= 6.5:
        return 1.15
    return 1.28


def apply_sensitivity(coef, dist_m):
    """把「相对 1.0 的偏离量」按敏感度缩放。

    两个方向不对称：
      · 惩罚（coef<1）在**近距离减弱**（贴防也拦不住上篮）、远距离放大
      · 红利（coef>1）在**超远距离打折**——30 英尺外，空位也没那么值钱了
    """
    if coef == 1.0:
        return 1.0
    if coef > 1.0 and dist_m > 8.0:
        k = max(0.35, 1.0 - (dist_m - 8.0) * 0.20)
        return 1.0 + (coef - 1.0) * k
    k = defense_sensitivity(dist_m)
    return 1.0 + (coef - 1.0) * k


def base_rate(dist_m):
    return _band(BASE_BANDS, dist_m)


def estimate(dist_m, def_dist_m=None, style="jumper", def_ps=None,
             context=None, is_three=None, fatigue=1.0):
    """估算 xFG%（0–1）。

    dist_m     出手点到篮筐的水平距离（米）
    def_dist_m 出手瞬间最近防守者距离（米）。None = 未知（不加修正）
    style      出手方式（见 STYLE_COEF）
    def_ps     防守压力档（wide_open/open/tight/very_tight）。None = 由 def_dist_m 推断
    context    场景（见 CONTEXT_COEF），可为字符串或列表
    is_three   是否三分；None = 自动判断
    fatigue    体能系数（<1 表示疲劳）

    返回 dict：xfg / 各因子明细 / 难度标签
    """
    base = base_rate(dist_m)

    f_def = 1.0
    ps_given = def_ps is not None          # 用户显式给了 DEF PS？
    if def_dist_m is not None:
        f_def = apply_sensitivity(_band(DEF_DIST_COEF, def_dist_m), dist_m)
        if not ps_given:
            # 仅用于展示标签，**不重复计入系数**（否则防守惩罚被算两遍）
            def_ps = ("wide_open" if def_dist_m >= 1.83 else
                      "open" if def_dist_m >= 1.22 else
                      "tight" if def_dist_m >= 0.61 else "very_tight")
    # DEF PS 只在独立给定时才作为单独因子（它是 NBA 专有算法，不等于防守距离）
    f_ps = apply_sensitivity(DEF_PS_COEF.get(def_ps, 1.0), dist_m) if ps_given else 1.0

    f_style = STYLE_COEF.get(style, 1.0)

    f_ctx = 1.0
    if context:
        ctxs = [context] if isinstance(context, str) else list(context)
        for c in ctxs:
            f_ctx *= CONTEXT_COEF.get(c, 1.0)

    xfg = base * f_def * f_ps * f_style * f_ctx * fatigue
    xfg = max(0.01, min(0.99, xfg))

    # 难度标签（用于解说的"这球多难"）
    if xfg >= 0.60:
        diff = "轻松"
    elif xfg >= 0.45:
        diff = "正常"
    elif xfg >= 0.33:
        diff = "偏难"
    elif xfg >= 0.22:
        diff = "很难"
    else:
        diff = "极难"

    return {
        "xfg": round(xfg, 4),
        "xfg_pct": f"{xfg*100:.1f}%",
        "distance_m": round(dist_m, 2),
        "distance_ft": round(dist_m / 0.3048, 1),
        "is_three": bool(is_three) if is_three is not None else (dist_m >= 7.239),
        "style": style,
        "style_cn": STYLE_CN.get(style, style),
        "def_dist_m": None if def_dist_m is None else round(def_dist_m, 2),
        "def_ps": def_ps,
        "factors": {
            "base": round(base, 4),
            "defender_distance": round(f_def, 3),
            "defensive_pressure": round(f_ps, 3),
            "shot_type": round(f_style, 3),
            "context": round(f_ctx, 3),
            "fatigue": round(fatigue, 3),
        },
        "difficulty": diff,
    }


def compare_with_official(est, official_xfg):
    """把估算值与企业/官方值并列，并给出 FG%+ 式的差值。"""
    if official_xfg is None:
        return {"estimated_xfg": est["xfg"], "official_xfg": None,
                "delta": None, "note": "无官方值"}
    d = est["xfg"] - official_xfg
    return {
        "estimated_xfg": est["xfg"],
        "official_xfg": round(official_xfg, 4),
        "delta": round(d, 4),
        "delta_signed": ("+" if d >= 0 else "") + f"{d*100:.1f}%",
        "note": "估算高于官方" if d > 0.03 else ("估算低于官方" if d < -0.03 else "两者接近"),
    }


def fmt_annotation(est, official_xfg=None):
    """生成标注在弧线旁的文本（附件图 1 要的效果）。"""
    parts = [f"{est['distance_ft']:.1f} ft ({est['distance_m']:.1f} m)",
             f"xFG% {est['xfg_pct']}"]
    if official_xfg is not None:
        parts.append(f"官方 {official_xfg*100:.1f}%")
        d = est["xfg"] - official_xfg
        parts.append(f"Δ{d*100:+.1f}%")
    if est["def_dist_m"] is not None:
        parts.append(f"防守 {est['def_dist_m']:.1f} m")
    parts.append(est["difficulty"])
    return " · ".join(parts)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print("=== 距离 × 防守距离 → 估算 xFG% ===\n")
    defs = [0.3, 0.9, 1.5, 2.1, 3.0, 4.5]
    print(f"{'距离':>7} |" + "".join(f"{d:>7.1f}m" for d in defs))
    for d in (0.6, 1.5, 3.0, 4.5, 6.0, 7.5, 9.0):
        row = "".join(f"{estimate(d, dd)['xfg']*100:>8.1f}" for dd in defs)
        print(f"{d:>6.1f}m |{row}")

    print("\n=== 出手方式影响（距离 4 m，防守 1.5 m）===")
    for st in ("dunk", "layup", "bank", "hook", "floater", "jumper", "fadeaway"):
        e = estimate(4.0, 1.5, st)
        print(f"  {e['style_cn']:<6} xFG% {e['xfg_pct']:>6}  [{e['difficulty']}]")

    print("\n=== 标注文本示例 ===")
    e = estimate(9.14, 1.2, "jumper", context="pull_up")
    print("  无官方值:", fmt_annotation(e))
    print("  有官方值:", fmt_annotation(e, 0.352))
