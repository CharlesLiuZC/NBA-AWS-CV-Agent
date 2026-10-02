# -*- coding: utf-8 -*-
"""NFR-3 切镜检测单测：直方图回退检测硬切、冷却窗口、主选实现冒烟。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rtchain.core.segments import SceneCutDetector


def _solid(color):
    return np.full((180, 320, 3), color, dtype=np.uint8)


def test_hist_fallback_detects_cut():
    d = SceneCutDetector(force="hist", cooldown_s=0.0)
    assert d.process(_solid((50, 60, 200)), 0.0) is False
    assert d.process(_solid((50, 60, 200)), 0.1) is False   # 同内容不切
    assert d.process(_solid((200, 60, 50)), 0.2) is True    # 硬切换切


def test_cooldown_suppresses_burst():
    d = SceneCutDetector(force="hist", cooldown_s=1.0)
    d.process(_solid((50, 60, 200)), 0.0)
    assert d.process(_solid((200, 60, 50)), 0.1) is True
    assert d.process(_solid((50, 60, 200)), 0.2) is False   # 冷却期内压制
    assert d.process(_solid((200, 60, 50)), 1.5) is True    # 冷却期外放行


def test_scenedetect_smoke():
    """主选实现（若可用）冒烟：连续同色帧不应误报切镜。"""
    d = SceneCutDetector()
    assert d.impl in ("scenedetect", "hist")
    assert d.process(_solid((60, 60, 60)), 0.0) is False
    assert d.process(_solid((60, 60, 60)), 0.1) is False


if __name__ == "__main__":
    test_hist_fallback_detects_cut()
    test_cooldown_suppresses_burst()
    test_scenedetect_smoke()
    print("test_segments: ALL PASSED")
