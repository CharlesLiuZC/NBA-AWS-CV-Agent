#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""六类撤回案例——完整性与就绪度测试(A-4 骨架)。
当前只 PASS 两类事: ①案例数据 schema 完整 ②依赖未落地时全部显式 NOT_RUN。
各案例的行为断言在 T3/T4 落地后由 Owner 启用(把 skip 改为真实 mutation+断言)。
诚实边界: 本文件 PASS 不代表任何撤回门已通过(V4), 只代表构造表可用且无假绿。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cases import CASES  # noqa: E402

REQUIRED = {"id", "priority", "status", "depends", "episode", "t0",
            "mutation", "expect", "forbid", "evidence", "fixture_refs"}
VALID_STATUS = {"NOT_RUN", "RUNNABLE", "PASS", "FAIL", "DEGRADED"}


def test_cases_schema_integrity():
    assert len(CASES) == 6, f"六类案例, 实际 {len(CASES)}"
    ids = [c["id"] for c in CASES]
    assert len(set(ids)) == 6, "案例 id 必须唯一"
    for c in CASES:
        missing = REQUIRED - set(c)
        assert not missing, f"{c.get('id')} 缺字段 {missing}"
        assert c["status"] in VALID_STATUS, f"{c['id']} status 非法"
        assert c["mutation"] and c["expect"] and c["forbid"] and c["evidence"], \
            f"{c['id']} 四要素必须非空"
        assert c["episode"] == "houdal_0201_rehearsal", "统一锚定已冻结 episode"


def test_not_yet_landed_cases_must_be_not_run():
    """依赖模块存在性检查: T3/T4 未落地时, 对应案例必须保持 NOT_RUN(防假绿)。"""
    has_t3 = (Path("world_model") / "window_race.py").exists() or \
             Path("world_model/window_race").exists()
    has_t4 = Path("world_model/claim_ledger.py").exists() or \
             Path("claims").exists()
    for c in CASES:
        needs_t3 = "T3_window_race" in c["depends"]
        needs_t4 = "T4_claim_ledger" in c["depends"]
        if (needs_t3 and not has_t3) or (needs_t4 and not has_t4):
            assert c["status"] == "NOT_RUN", \
                f"{c['id']} 依赖未落地却标 {c['status']} = 假绿, 禁止"


def test_each_case_placeholder_skip():
    """占位用例: 依赖落地前显式 skip(NOT_RUN), 落地后 Owner 替换为真实断言。"""
    import pytest
    for c in CASES:
        if c["status"] == "NOT_RUN":
            pytest.skip(f"{c['id']} NOT_RUN: 依赖 {c['depends']} 未落地")
        else:  # RUNNABLE 但真实断言未接——仍然不许假绿
            pytest.fail(f"{c['id']} 已标 {c['status']} 但尚未接入真实断言(Owner 待办)")
