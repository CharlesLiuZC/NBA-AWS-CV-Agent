# -*- coding: utf-8 -*-
"""official_metric — 官方锚点指标查询（xFG% / Gravity / Leverage，官方优先+自算兜底+置空）。"""
import json

from ..compat import tool

from . import _bus


@tool
def official_metric(name: str, scope: str = "") -> str:
    """查询比赛指标（官方数据优先）。禁编造：查不到返回 null，不给出臆测值。

    Args:
        name: 指标名，如 xFG%、Gravity、Leverage、pace、shot_quality
        scope: 可选限定（队名/球员名），空=不限
    """
    metrics = _bus.metrics()
    hit = None
    for key, val in metrics.items():
        if name.lower() not in key.lower():
            continue
        if scope and scope not in json.dumps(val, ensure_ascii=False):
            continue
        hit = {"metric": key, "value": val}
        break
    return json.dumps(hit or {"metric": name, "value": None,
                              "note": "总线无此指标，宁可说数据不可用也不要编造"}, ensure_ascii=False)
