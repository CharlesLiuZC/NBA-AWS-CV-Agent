# -*- coding: utf-8 -*-
"""兼容层：strands 缺席时 @tool 退化为恒等装饰器（离线测试/裸跑工具仍可用）。"""
try:
    from strands import tool  # noqa: F401
except ImportError:  # pragma: no cover
    def tool(fn):
        fn._is_nba_tool = True
        return fn
