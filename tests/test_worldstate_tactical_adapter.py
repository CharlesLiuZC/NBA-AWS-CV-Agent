"""WorldState -> TacticalBoardState contract tests."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

from tools.tactical_board.renderer import render_svg
from tools.tactical_board.worldstate_adapter import (
    TacticalBoardAdapterError,
    frame_state_to_tactical_scene,
    visual_spec_to_tactical_scene,
)


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "worldstate_5v5_frame.json"


def _fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _scene(frame):
    return frame_state_to_tactical_scene(
        frame,
        run_id="run_fixture_houdal",
        revision="r0003",
        state_ref=frame["state_ref"],
        focus_policy="sparse",
    )


def test_fixture_compiles_complete_five_on_five_and_referee():
    scene = _scene(_fixture())
    assert scene["schema_version"] == "tactical_board.v1"
    assert len(scene["players"]) == 10
    assert len(scene["officials"]) == 1
    assert sum(player["position"] is not None for player in scene["players"]) == 9
    assert scene["ball"]["position"] == [25.0, 9.0]
    assert scene["gravity"]["expected"]["source"] == "official"
    assert scene["gravity"]["actual"]["source"] == "official"
    assert scene["gravity"]["proxy"]["source"] == "derived_proxy"
    assert scene["focus_policy"] == "focused"

    # The same state is directly consumable by the deterministic renderer.
    svg = render_svg(scene)
    ET.fromstring(svg)
    assert svg.count('class="entity player"') == 9
    assert "unknown position" in svg


def test_projection_provenance_is_required_and_null_is_preserved():
    frame = _fixture()
    frame["players"][0].pop("court_xy_provenance")
    scene = _scene(frame)
    player = next(p for p in scene["players"] if p["id"] == "HOU_1")
    assert player["position"] is None
    assert player["position_provenance"]["reason"] == "projection_provenance_missing"

    # A pixel point with an image-space declaration is not a court point.
    frame = _fixture()
    frame["players"][1]["court_xy_provenance"] = {
        "status": "valid", "space": "image", "unit": "px", "source": "detector"
    }
    scene = _scene(frame)
    assert scene["players"][1]["position"] is None


def test_state_ref_namespace_is_mandatory_and_visual_spec_is_overlay_only():
    frame = _fixture()
    with pytest.raises(TacticalBoardAdapterError):
        frame_state_to_tactical_scene(
            frame,
            run_id="run_fixture_houdal",
            revision="r0003",
            state_ref={"seg_id": "seg_01", "source_frame_index": 184, "source_t_s": 12.4},
        )

    with pytest.raises(TacticalBoardAdapterError):
        frame_state_to_tactical_scene(
            frame,
            run_id="run-other",
            revision="r0003",
            state_ref=frame["state_ref"],
        )

    scene = visual_spec_to_tactical_scene(
        {"spec_id": "vs-1", "renderer_contract": {"insights": [{"kind": "help_late", "value": -0.4}]}},
        frame,
        run_id="run_fixture_houdal",
        revision="r0003",
        state_ref=frame["state_ref"],
    )
    assert scene["visual_spec_ref"]["spec_id"] == "vs-1"
    assert scene["insights"][0]["kind"] == "help_late"\n