# -*- coding: utf-8 -*-
"""VisualSpec — claim → 画面编译层(T5,方案 §9.2/§12.1 Visualize 行,工程版 §8 阶段 H)。

Renderer 的唯一输入;Renderer 不重算事实(cv/render 直读 tracks/events 属已知旁路缺口,
由本层产出 visual_spec.json 后切除)。只读消费 claims/(T4)与 window_race sidecar(T3),
不 import 不修改 claims/counterfactual/world_model 任何模块。
"""
from .spec import build_spec, validate_spec, write_spec  # noqa: F401
