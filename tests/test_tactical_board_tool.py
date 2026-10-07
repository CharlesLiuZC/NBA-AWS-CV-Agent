"""Contract tests for the versioned, read-only tactical-board tool seam."""

from __future__ import annotations

import json

from agent.commentator.runtime.http_server import _invocation_context
from agent.commentator.tools.tactical_board import (
    get_tactical_state,
    get_space_field,
    render_tactical_board,
)


def test_tool_requires_published_root(monkeypatch):
    monkeypatch.delenv("NBAWS_PUBLISHED_ROOT", raising=False)
    result = json.loads(get_tactical_state("run-a", "r1", 12))
    assert result["status"] == "NOT_AVAILABLE"
    assert result["run_id"] == "run-a"


def test_tool_reads_only_matching_version_and_renders(monkeypatch, tmp_path):
    root = tmp_path / "published"
    path = root / "run-a" / "r1"
    path.mkdir(parents=True)
    scene = {
        "schema_version": "tactical_board.v1",
        "run_id": "run-a",
        "revision": "r1",
        "state_ref": {
            "run_id": "run-a",
            "revision": "r1",
            "seg_id": "seg-1",
            "source_frame_index": 12,
            "source_t_s": 12.4,
        },
        "timestamp": 12.4,
        "court": {"projection": "court_xy_ft"},
        "players": [
            {"id": "o1", "team": "offense", "position": [25, 9]},
            {"id": "unknown", "team": "unknown", "position": None, "projection": "unknown"},
        ],
        "officials": [],
        "ball": {"id": "ball", "position": [25, 9]},
        "gravity": {
            "official": {"value": 2.0, "source": "official"},
            "proxy": {"value": 0.4, "source": "computed_proxy"},
        },
        "evidence_refs": [{"claim_id": "c1"}],
    }
    (path / "tactical_board.json").write_text(json.dumps(scene), encoding="utf-8")
    monkeypatch.setenv("NBAWS_PUBLISHED_ROOT", str(root))

    state = json.loads(get_tactical_state("run-a", "r1"))
    assert state["status"] == "OK"
    assert state["state"]["gravity"]["official"]["source"] == "official"
    assert state["state"]["gravity"]["proxy"]["source"] == "computed_proxy"

    rendered = json.loads(render_tactical_board("run-a", "r1"))
    assert rendered["status"] == "OK"
    assert rendered["format"] == "svg"
    assert "data-entity-id=\"o1\"" in rendered["svg"]
    # The unknown point is withheld by the renderer rather than moved to (0, 0).
    assert "unknown" in rendered["svg"]

    mismatch = json.loads(get_tactical_state("run-a", "r2"))
    assert mismatch["status"] == "NOT_AVAILABLE"

    wrong_frame = json.loads(get_tactical_state("run-a", "r1", 13))
    assert wrong_frame["status"] == "NOT_AVAILABLE"

    wrong_time = json.loads(get_space_field("run-a", "r1", 12.5))
    assert wrong_time["status"] == "NOT_AVAILABLE"


def test_runtime_context_rejects_partial_or_fabricated_scene_fields():
    context, error = _invocation_context({"prompt": "show board", "run_id": "run-a"})
    assert context is None
    assert "revision" in error

    context, error = _invocation_context({
        "prompt": "show board",
        "run_id": "run-a",
        "revision": "r1",
        "source_frame_index": 12,
        "scene": {"players": []},
    })
    assert error is None
    assert "scene" not in context
    assert context["presentation_policy"]["mode"] == "focused"
