# -*- coding: utf-8 -*-
"""hero/ — T6 claim-bound 解说三件套（方案 §9.2/§12.1/V7）

组成:
  templates.py    三 verdict 模板路由(robust_open/robust_closed/indeterminate)
                  × 风格变体; 填槽只用 claim 事实, 不硬写球员名
  gatekeeper.py   数字守门: 解说句中每个数字必须能回链 claim 的 evidence 数字
                  (V7: 无源数字=0, 错数字金标拦截率≥90%)
  duration.py     TTS 时长实测(edge-tts 真波形) + 字率估算兜底;
                  Hero 预算 15-25s
  withdraw.py     claim withdrawn → 对应解说句降级/静默联动(方案 §8)
纪律(方案 §2.1): 模板措辞按 O/D/S 话语分级——时间先后结论是 D(派生),
必须带假设限定语("在这组速度假设范围内"); 不说概率。
"""
from .templates import render_hero_lines
from .gatekeeper import gate_numbers, NumberGateResult
from .duration import measure_and_fit
from .withdraw import apply_withdrawals

__all__ = ["render_hero_lines", "gate_numbers", "NumberGateResult",
           "measure_and_fit", "apply_withdrawals"]
