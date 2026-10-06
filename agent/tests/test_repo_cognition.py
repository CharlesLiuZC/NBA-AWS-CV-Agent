# -*- coding: utf-8 -*-
"""repo_cognition 工具离线测试(问答链 repo 认知读取路径)。
跑法: cd agent && python -m pytest tests/test_repo_cognition.py -q
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from commentator.tools.repo_cognition import search_entries, repo_cognition  # noqa: E402


def test_search_hits_unique_writer():
    hits = search_entries(
        "state_builder.py[DB9T]: F:FrameState 唯一 writer:tracks+events→worldstate | R:code:world_model/pipeline_entry.py | A:build | S:as-of 防未来泄漏",
        "state_builder 唯一 writer", 4)
    assert hits and hits[0]["file"] == "state_builder.py"
    assert hits[0]["score"] == 3


def test_search_no_hit_returns_empty():
    assert search_entries("x.py[T]: F:职责 | R:- | A:- | S:-", "不存在的关键词xyzq", 4) == []


def test_tool_end_to_end_offline():
    """走 @tool 入口读仓库根真卷:必须命中已入库条目(索引随仓库分发的验收)。"""
    out = repo_cognition("state_builder 唯一")
    import json
    d = json.loads(out)
    assert d["count"] >= 1
    assert any("唯一" in e["entry"] for e in d["entries"])
