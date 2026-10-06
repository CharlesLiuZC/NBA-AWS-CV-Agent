# -*- coding: utf-8 -*-
"""teacher.py xfg_est 话语纪律负例测试(Handoff §43 红线,T2 卡5 BP-2)
话语纪律:官方 packet 未接入前 xfg_est 恒 null——prompt 端不得邀请 0-1 估计,
解析端必须钉死(LLM 填了数值也落 null)。离线运行,不调百炼。
跑法: cd 仓库根 && python -m pytest tests/test_teacher_xfg.py -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from teacher import sanitize, SCHEMA_DESC, SYSTEM  # noqa: E402


def test_sanitize_pins_xfg_est_null():
    """LLM 不听话填了 0.7 → 落盘前必须钉死为 null。"""
    obj = {"event_id": "e1", "alternatives": [
        {"action": "pass_corner", "xfg_est": 0.7, "risk": "low"},
        {"action": "shoot", "xfg_est": 0.42, "risk": "high"},
    ]}
    out = sanitize(obj)
    assert all(alt["xfg_est"] is None for alt in out["alternatives"])


def test_sanitize_keeps_null_and_missing():
    """已是 null / 缺键 → 不动,无副作用。"""
    out = sanitize({"alternatives": [{"action": "a", "xfg_est": None},
                                     {"action": "b"}]})
    assert out["alternatives"][0]["xfg_est"] is None
    assert "xfg_est" not in out["alternatives"][1]


def test_sanitize_tolerates_bad_shapes():
    """非 dict/无 alternatives → 原样返回,不崩。"""
    assert sanitize(None) is None
    assert sanitize("raw") == "raw"
    assert sanitize({}) == {}


def test_schema_desc_no_probability_invite():
    """xfg_est 行不得再出现 0-1 估计邀请(原病灶 '0.0-1.0或null');
    confidence 0.0-1.0 是 Teacher 自报置信度,合法保留。"""
    line = next(l for l in SCHEMA_DESC.splitlines() if "xfg_est" in l)
    assert "0.0-1.0" not in line
    assert "恒null" in line  # 必须明示恒 null 语义


def test_system_rules_pin_xfg_null():
    """SYSTEM 规则必须明示 xfg_est 一律 null。"""
    assert "xfg_est" in SYSTEM and "null" in SYSTEM
