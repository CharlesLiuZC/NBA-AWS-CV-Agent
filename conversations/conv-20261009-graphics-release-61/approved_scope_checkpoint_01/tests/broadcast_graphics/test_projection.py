import numpy as np
import pytest

from tools.broadcast_graphics.geometry import project_points, sample_court_circle
from tools.broadcast_graphics.compositor import _connector_direction_approved
from tools.broadcast_graphics.effects import connector


def test_circle_is_densely_sampled_before_projection() -> None:
    circle = sample_court_circle([25.0, 14.0], 1.5, samples=96)
    assert circle.shape == (96, 2)
    projected = project_points(circle, [[8.0, 0.5, 100.0], [0.2, 3.0, 200.0], [0.001, 0.002, 1.0]])
    assert projected.shape == (96, 2)
    assert np.isfinite(projected).all()
    assert np.ptp(projected[:, 0]) > np.ptp(projected[:, 1])


def test_projection_rejects_undersampled_or_singular_input() -> None:
    with pytest.raises(ValueError, match="at least 64"):
        sample_court_circle([0, 0], 1.0, samples=32)
    with pytest.raises(ValueError, match="infinity"):
        project_points([[1, 2]], [[1, 0, 0], [0, 1, 0], [0, 0, 0]])


def test_arrow_material_uses_only_bound_direction_evidence_and_ordered_tip() -> None:
    geometry = {"points_px": [[40, 80], [180, 80]], "relation_kind": "observed_motion_prefix",
                "approved_direction": True, "direction_evidence_ref_ids": ["direction-1"]}
    layer = {"semantic_type": "corridor", "claim_id": "observed-motion", "resolved_geometry": geometry,
             "evidence_refs": [{"ref_id": "direction-1", "source_kind": "observed_motion_prefix", "sha256": "a" * 64}]}
    spec = {"publication_status": "LOCAL_VALIDATION"}
    assert _connector_direction_approved(layer, spec)
    directed, metrics = connector.render((160, 220), geometry, {}, direction_approved=True)
    ordinary, unsupported = connector.render((160, 220), geometry, {})
    assert metrics["arrowhead_points_px"][0] == [180, 80]
    assert all(point[0] < 180 for point in metrics["arrowhead_points_px"][1:])
    assert unsupported["direction_status"] == "UNSUPPORTED_DIRECTION_EVIDENCE"
    assert directed[70, 155, 3] > ordinary[70, 155, 3]
    reverse = dict(geometry, points_px=list(reversed(geometry["points_px"])))
    _, reversed_metrics = connector.render((160, 220), reverse, {}, direction_approved=True)
    assert reversed_metrics["arrowhead_points_px"][0] == [40, 80]
    assert all(point[0] > 40 for point in reversed_metrics["arrowhead_points_px"][1:])
    layer["evidence_refs"][0]["source_kind"] = "reviewed_annotation"
    assert not _connector_direction_approved(layer, spec)
    layer["evidence_refs"][0]["source_kind"] = "observed_motion_prefix"
    layer["evidence_refs"][0]["sha256"] = None
    assert not _connector_direction_approved(layer, spec)
    assert not _connector_direction_approved(layer, {"publication_status": "PUBLISHED"})


def test_undirected_connector_never_gains_arrow_from_style_or_unbound_flag() -> None:
    plain = {"points_px": [[40, 80], [180, 80]], "relation_kind": "role_relationship_schematic"}
    original, metrics = connector.render((160, 220), plain, {})
    attempted, attempted_metrics = connector.render((160, 220), dict(plain, approved_direction=True,
                                                     direction_evidence_ref_ids=["invented"]),
                                                    {"arrow": True}, direction_approved=True)
    assert np.array_equal(original, attempted)
    assert metrics["direction_status"] == attempted_metrics["direction_status"] == "UNDIRECTED"
    with pytest.raises(ValueError, match="nonzero"):
        connector.render((160, 220), {"points_px": [[40, 80], [40, 80]],
                                     "relation_kind": "directed_relationship", "approved_direction": True,
                                     "direction_evidence_ref_ids": ["e"]}, {}, direction_approved=True)
    with pytest.raises(ValueError, match="ball flight"):
        connector.render((160, 220), dict(plain, relation_kind="ball_flight"), {})

