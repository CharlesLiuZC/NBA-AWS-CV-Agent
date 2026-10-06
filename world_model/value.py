#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""value.py — DecisionValue / CreationValue v0(手册 §8.3-8.4, §24;CHAMPION_ROADMAP Gate6 前置)

V(a) 组合(全部可解释, 权重可调):
  openness      目标队友 open_px 越大越好(归一)
  risk          最近防守者 pressure_score(越高越险)
  gravity_pull  本方引力牵引(gravity_proxy 均值)
  xfg           官方数据接入前恒 N/A(I-2 禁猜)

DecisionValue = V(actual) − E[V(alternatives)]
CreationValue(SCV) = Space_after − Space_before(space_control 场均值差)
纯函数+CLI;单位=px(v0 诚实边界)"""
import json
import math

W = {"open": 0.45, "risk": 0.35, "gravity": 0.20}


def _norm_open(px, cap=900.0):
    return min(1.0, (px or 0) / cap)


def value_action(target_mate, nearest_def, mate_gravity):
    # openness = 队友自身的 open_px(离最近防守者距离,space_control 注入);
    # 局部观测拿不到时按 0 计(诚实不编造),不用"离持球人距离"冒充
    o = _norm_open(target_mate.get("open_px"))
    r = (nearest_def or {}).get("pressure_toward_me", 0.0)
    g = mate_gravity or 0.0
    v = W["open"] * o + W["risk"] * (1 - r) + W["gravity"] * max(0.0, g)
    return round(v, 3), {"open": round(o, 3), "risk_norm": round(1 - r, 3), "gravity": g}


def decision_value(v_actual, v_alts):
    if not v_alts:
        return None
    e = sum(v for v in v_alts) / len(v_alts)
    return round(v_actual - e, 3)


def creation_value(space_before, space_after):
    """空间场均值差(正=进攻方空间扩大); 输入=space.field 网格"""
    if not space_before or not space_after:
        return None
    def mean(g):
        return sum(sum(r) for r in g) / sum(len(r) for r in g)
    return round(mean(space_after) - mean(space_before), 4)


def demo(run_jsonl="artifacts/runs/20261002-164143-0362da728ad6/worldstate_space.jsonl"):
    rows = [json.loads(l) for l in open(run_jsonl, encoding="utf-8")]
    best = None
    for i in range(1, len(rows)):
        b0 = rows[i - 1].get("ball", {}).get("possessor")
        b1 = rows[i].get("ball", {}).get("possessor")
        if b0 and b1 and b0 != b1 and rows[i].get("space", {}).get("field"):
            best = (i, b0, b1)
            break
    if not best:
        print("窗口内无持有权切换样本"); return
    i, frm, to = best
    sb = rows[i - 1].get("space", {}).get("field")
    sa = rows[i].get("space", {}).get("field")
    scv = creation_value(sb, sa) if (sb and sa) else None
    print(f"演示: 帧序{i} 持球权 {frm} → {to} | SCV(空间场均值差)={scv}")


if __name__ == "__main__":
    demo()
