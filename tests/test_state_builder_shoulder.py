# -*- coding: utf-8 -*-
"""shoulder_mid 骨骼退化回归(卡点修复:ZCHHF shard7 崩溃)。
复现:AWS 满载线 20:25 实锤 state_builder L132 运算符优先级——三元落进 xy= 参数,
k[5] 归零时 xy 收到 PosePoint 对象 → pydantic ValidationError,ZCHHF shard7 崩为半截
(触发形态=track_17823@t=8060.45,kpts17[5]=[0,0,0.02])。
同时锁定:k[6] 单独归零时不得与(0,0)求伪中点(对齐 hip_mid L36 双点门,禁造假坐标)。
跑法: cd 仓库根 && python -m pytest tests/test_state_builder_shoulder.py -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "world_model"))

from pipeline_entry import build_worldstate  # noqa: E402  唯一入口(no-bypass)


def _shoulder(tmp_path, k5, k6):
    k = [[0.0, 0.0, 0.0]] * 17
    k[0] = [100.0, 90.0, 0.9]
    k[5], k[6] = k5, k6
    tracks = tmp_path / "t.jsonl"
    tracks.write_text(json.dumps({"frame": 1, "t": 10.0, "seg_id": 0,
                                  "players": [{"id": 7, "bbox": [1, 2, 3, 4],
                                               "conf": 0.8, "kpts17": k}]}) + "\n",
                       encoding="utf-8")
    events = tmp_path / "e.json"
    events.write_text(json.dumps({"events": []}), encoding="utf-8")
    out = tmp_path / "ws.jsonl"
    build_worldstate(tracks, events, None, out)
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[0]["players"][0]["pose"]["shoulder_mid"]


def test_k5_zeroed_no_crash(tmp_path):
    """k5 归零(卡点触发形态):不崩,visible=False 且 xy=None(禁编造)。"""
    sm = _shoulder(tmp_path, [0.0, 0.0, 0.02], [80.0, 60.0, 0.9])
    assert sm["visible"] is False and sm["xy"] is None


def test_k6_zeroed_no_fabricated_mid(tmp_path):
    """k6 归零:k5 有效也不得与(0,0)求伪中点(hip_mid 同款双点门)。"""
    sm = _shoulder(tmp_path, [60.0, 50.0, 0.9], [0.0, 0.0, 0.02])
    assert sm["visible"] is False and sm["xy"] is None


def test_both_valid_mid(tmp_path):
    """双点有效:真中点,visible=True。"""
    sm = _shoulder(tmp_path, [60.0, 50.0, 0.9], [80.0, 70.0, 0.9])
    assert sm["visible"] is True
    assert sm["xy"] == pytest.approx([70.0, 60.0])
