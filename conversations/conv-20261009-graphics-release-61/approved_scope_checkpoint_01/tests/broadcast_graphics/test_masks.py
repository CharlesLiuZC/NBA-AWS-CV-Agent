from __future__ import annotations

import copy

import numpy as np
import pytest

from tools.broadcast_graphics.compositor import render_frame
from tools.broadcast_graphics.contracts import graphics_spec_sha256
from tools.broadcast_graphics.geometry import normalize_alpha


def _spec() -> dict:
    spec = {
        "schema_version": "nba_graphics_spec/v2",
        "run_id": "test-mask-run",
        "revision": "r1",
        "state_ref": {"run_id": "test-mask-run", "revision": "r1", "seg_id": "s1", "source_frame_index": 3, "source_pts_seconds": 1.0, "builder_version": "test-builder"},
        "source_ref": {"media_id": "m1", "source_sha256": "1" * 64, "seg_id": "s1", "source_frame_index": 3, "source_pts_seconds": 1.0},
        "timeline": {"occurrence_id": "occ1", "presentation_mode": "freeze", "presentation_pts_seconds": 2.0, "source_pts_seconds": 1.0, "source_pts_range": [1.0, 1.0], "reveal_stage": 3},
        "camera": {"schema_version": "camera_mapping/v1", "run_id": "test-mask-run", "revision": "r1", "status": "valid", "content_sha256": "2" * 64,
                   "state_ref": {"run_id": "test-mask-run", "revision": "r1", "seg_id": "s1", "source_frame_index": 3, "source_pts_seconds": 1.0},
                   "cut_id": None, "source_frame_index": 3, "source_pts_seconds": 1.0,
                   "frame": {"width_px": 64, "height_px": 48}, "valid_from_source_pts_seconds": 1.0,
                   "valid_until_source_pts_seconds": 1.0, "source_unit": "court_ft", "target_unit": "image_px",
                   "provenance_mode": "test_fixture", "temporal_mode": "exact_frame"},
        "frame": {"width_px": 64, "height_px": 48, "source_frame_index": 3, "source_pts_seconds": 1.0},
        "layers": [{
            "layer_id": "zone1", "kind": "zone_stripes", "semantic_type": "corridor", "claim_id": "c1",
            "coordinate_space": "image_px", "unit": "px",
            "resolved_geometry": {"polygon_px": [[0, 0], [63, 0], [63, 47], [0, 47]]},
            "style": {"preset": "clean_broadcast_v2", "role": "derived"},
            "lifecycle": {"active": True, "withdrawal_reason": None, "source_pts_range": [1.0, 1.0]},
            "evidence_refs": [{"ref_id": "e1", "source_kind": "test"}],
        }],
        "skipped": [],
        "bindings": {"identity": {"status": "NOT_AVAILABLE", "content_sha256": None},
                     "mask_refs": [{"mask_ref": "mask:" + "3" * 64, "subject_ref": "track_1", "sha256": "3" * 64,
                                    "source_frame_index": 3, "source_pts_seconds": 1.0, "width_px": 64, "height_px": 48,
                                    "review_status": "human_approved", "provenance_mode": "test_fixture", "temporal_mode": "exact_frame",
                                    "ground_contact_state": "grounded", "ground_contact_point_px": [20.0, 30.0], "review_evidence_sha256": "7" * 64}]},
        "render_config": {"style_preset": "clean_broadcast_v2"},
        "publication_status": "LOCAL_VALIDATION",
        "hashes": {"visual_spec_sha256": "4" * 64, "claim_graph_sha256": "5" * 64, "frame_state_sha256": "6" * 64, "camera_mapping_sha256": "2" * 64, "graphics_spec_sha256": "0" * 64},
    }
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    return spec


def _record(alpha: np.ndarray) -> dict:
    return {
        "alpha": alpha,
        "review": {"status": "approved"},
        "sha256": "3" * 64,
        "source_frame_index": 3,
        "source_pts_seconds": 1.0,
        "width_px": 64,
        "height_px": 48,
    }


def test_mask_shape_and_finite_values_are_fail_closed() -> None:
    with pytest.raises(ValueError, match="does not match"):
        normalize_alpha(np.zeros((4, 4), np.uint8), (5, 5))
    invalid = np.zeros((5, 5), np.float32)
    invalid[0, 0] = np.nan
    with pytest.raises(ValueError, match="NaN"):
        normalize_alpha(invalid, (5, 5))


def test_only_exact_graphics_spec_mask_binding_restores_source_pixels() -> None:
    frame = np.full((48, 64, 3), (90, 100, 110), np.uint8)
    alpha = np.zeros((48, 64), np.uint8)
    alpha[:, :32] = 255
    rendered, ledger = render_frame(frame, _spec(), {"track_1": _record(alpha)})
    assert np.array_equal(rendered[:, :32], frame[:, :32])
    assert not np.array_equal(rendered[:, 40:], frame[:, 40:])
    assert ledger["occlusion"]["approved_subject_refs"] == ["track_1"]

    bad = _record(alpha)
    bad["source_frame_index"] = 4
    _, rejected = render_frame(frame, _spec(), {"track_1": bad})
    assert rejected["occlusion"]["approved_subject_refs"] == []
    assert rejected["occlusion"]["rejected_masks"][0]["reason"] == "mask_binding_metadata_mismatch"
    assert rejected["rendered_layers"] == []
    assert any(row["reason"] == "APPROVED_MASK_DATA_UNAVAILABLE" for row in rejected["withheld_layers"])


def test_missing_approved_alpha_never_draws_ground_geometry() -> None:
    frame = np.full((48, 64, 3), 80, np.uint8)
    rendered, ledger = render_frame(frame, _spec())
    assert np.array_equal(rendered, frame)
    assert ledger["status"] == "BLOCKED"

