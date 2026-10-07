"""WorldState -> TacticalBoardState contract and renderer integration tests."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tactical_board.renderer import render_svg  # noqa: E402
from tools.tactical_board.worldstate_adapter import (  # noqa: E402
    TacticalBoardAdapterError,
    frame_state_to_tactical_scene,
)


FIXTURE = ROOT / "tests" / "fixtures" / "worldstate_5v5_frame.json"


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _scene():
    state = _fixture()
    return frame_state_to_tactical_scene(
        state,
        run_id="run_fixture_houdal",
        revision="r0003",
        state_ref=state["state_ref"],
    )


def test_frame_state_compiles_to_versioned_five_on_five_scene():
    scene = _scene()
    assert scene["schema_version"] == "tactical_board.v1"
    assert scene["state_ref"]["source_frame_index"] == 184
    assert scene["state_ref"]["seg_id"] == "seg_01"
    assert len(scene["players"]) == 10
    assert len(scene["officials"]) == 1
    assert scene["offense_team"] == "HOU"
    assert scene["defense_team"] == "DAL"
    assert scene["ball"]["position"] == [25.0, 9.0]
    assert scene["gravity"]["expected"]["source"] == "official"
    assert scene["gravity"]["actual"]["source"] == "official"
    assert scene["gravity"]["proxy"]["source"] == "derived_proxy"
    assert scene["players"][-1]["position"] is None
    assert scene["players"][-1]["position_provenance"]["reason"] == "occluded"


def test_scene_renders_as_parseable_svg_with_complete_entities():
    svg = render_svg(_scene())
    ET.fromstring(svg)
    # One defender is intentionally occluded in the fixture.  The state keeps
    # that player as unknown, while the renderer draws only nine valid court
    # positions and lists the withheld entity in its evidence panel.
    assert svg.count('class="entity player"') == 9
    assert 'class="entity referee"' in svg
    assert 'class="entity ball"' in svg
    assert 'data-card="GRAVITY___supplied_metrics"' in svg
    # Unknown DAL_5 is listed in the evidence panel, never dropped at (0, 0).
    assert "DAL_5" in svg and "unknown position" in svg


def test_bare_coordinates_are_withheld_until_projection_is_explicit():
    state = _fixture()
    state["players"][0].pop("court_xy_provenance")
    state["ball"].pop("xy_provenance")
    scene = frame_state_to_tactical_scene(
        state,
        run_id="run_fixture_houdal",
        revision="r0003",
        state_ref=state["state_ref"],
    )
    assert scene["players"][0]["position"] is None
    assert scene["players"][0]["position_provenance"]["reason"] == "projection_provenance_missing"
    assert scene["ball"]["position"] is None
    assert scene["ball"]["position_provenance"]["reason"] == "projection_provenance_missing"


def test_state_ref_is_required_and_namespace_must_match():
    state = _fixture()
    with pytest.raises(TacticalBoardAdapterError):
        frame_state_to_tactical_scene(
            state,
            run_id="run_fixture_houdal",
            revision="r0003",
            state_ref={"run_id": "run_fixture_houdal", "revision": "r0003"},
        )
    with pytest.raises(TacticalBoardAdapterError):
        frame_state_to_tactical_scene(
            state,
            run_id="other_run",
            revision="r0003",
            state_ref=state["state_ref"],
        )


def test_external_coordinate_provenance_allows_pydantic_compat_input():
    # The current Pydantic v1 FrameState has no projection sidecar fields.  The
    # adapter accepts an explicit caller-owned provenance table for that bridge,
    # without trusting the legacy bare court_xy/ball.xy values by itself.
    from world_model.schema import BallState, FrameState, PlayerState

    fs = FrameState(
        frame_id=184,
        timestamp=12.4,
        players=[PlayerState(player_id="HOU_1", team="HOU", track_id=1, court_xy=(25, 9), possession=True)],
        ball=BallState(xy=(25, 9), possessor="HOU_1"),
    )
    ref = {
        "run_id": "run_pydantic",
        "revision": "r1",
        "seg_id": "seg_1",
        "source_frame_index": 184,
        "source_t_s": 12.4,
    }
    provenance = {
        "run_pydantic/seg_1/track_1": {"status": "valid", "space": "court", "unit": "ft", "source": "gold", "evidence_refs": ["gold-p1"]},
        "run_pydantic/seg_1/ball": {"status": "valid", "space": "court", "unit": "ft", "source": "gold", "evidence_refs": ["gold-ball"]},
    }
    scene = frame_state_to_tactical_scene(
        fs,
        run_id="run_pydantic",
        revision="r1",
        state_ref=ref,
        coordinate_provenance=provenance,
    )
    assert scene["players"][0]["position"] == [25.0, 9.0]
    assert scene["ball"]["position"] == [25.0, 9.0]
    assert {item["id"] for item in scene["evidence"]} >= {"gold-p1", "gold-ball"}


def test_tactical_schema_validates_compiled_scene_when_jsonschema_is_available():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json.loads((ROOT / "schemas" / "tactical_board.schema.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(_scene()), key=lambda error: list(error.path))
    assert errors == [], "\n".join(f"{list(error.path)}: {error.message}" for error in errors)
