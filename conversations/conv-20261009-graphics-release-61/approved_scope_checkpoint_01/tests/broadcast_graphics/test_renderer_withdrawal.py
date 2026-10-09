from __future__ import annotations

import numpy as np
import copy

from tools.broadcast_graphics.compositor import render_frame
from tools.broadcast_graphics.contracts import graphics_spec_sha256


def _withdrawal_spec() -> dict:
    spec = {
        "schema_version": "nba_graphics_spec/v2",
        "run_id": "withdraw-run", "revision": "r1",
        "state_ref": {"run_id": "withdraw-run", "revision": "r1", "seg_id": "s", "source_frame_index": 10, "source_pts_seconds": 2.0, "builder_version": "b"},
        "source_ref": {"media_id": "m", "source_sha256": "1" * 64, "seg_id": "s", "source_frame_index": 10, "source_pts_seconds": 2.0},
        "timeline": {"occurrence_id": "o", "presentation_mode": "resume", "presentation_pts_seconds": 4.0, "source_pts_seconds": 2.0, "source_pts_range": [1.0, 2.0], "reveal_stage": 3},
        "camera": {"schema_version": "camera_mapping/v1", "run_id": "withdraw-run", "revision": "r1", "status": "valid", "content_sha256": "2" * 64,
                   "state_ref": {"run_id": "withdraw-run", "revision": "r1", "seg_id": "s", "source_frame_index": 10, "source_pts_seconds": 2.0},
                   "cut_id": None, "source_frame_index": 10, "source_pts_seconds": 2.0,
                   "frame": {"width_px": 80, "height_px": 60}, "valid_from_source_pts_seconds": 2.0,
                   "valid_until_source_pts_seconds": 2.0, "source_unit": "court_ft", "target_unit": "image_px",
                   "provenance_mode": "test_fixture", "temporal_mode": "exact_frame"},
        "frame": {"width_px": 80, "height_px": 60, "source_frame_index": 10, "source_pts_seconds": 2.0},
        "layers": [{
            "layer_id": "caption", "kind": "caption", "semantic_type": "caption", "claim_id": "c",
            "coordinate_space": "image_px", "unit": "px",
            "resolved_geometry": {"safe_zone": "top_center", "text": "起跳后地面图层撤回；结果未知", "text_source": "claim.allowed_phrases"},
            "style": {"preset": "clean_broadcast_v2", "role": "observed"},
            "lifecycle": {"active": True, "withdrawal_reason": None, "source_pts_range": [2.0, 2.0]},
            "evidence_refs": [{"ref_id": "e", "source_kind": "reviewed_annotation"}],
        }],
        "skipped": [{"claim_id": "c", "semantic_type": "role_highlight", "reason_code": "AIRBORNE_GROUND_WITHDRAWN"}],
        "bindings": {"identity": {"status": "NOT_AVAILABLE", "content_sha256": None}, "mask_refs": []}, "render_config": {"style_preset": "clean_broadcast_v2"}, "publication_status": "LOCAL_VALIDATION",
        "hashes": {"visual_spec_sha256": "3" * 64, "claim_graph_sha256": "4" * 64, "frame_state_sha256": "5" * 64, "camera_mapping_sha256": "2" * 64, "graphics_spec_sha256": "0" * 64},
    }
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    return spec


def test_airborne_compiler_withdrawal_never_recreates_floor_geometry() -> None:
    frame = np.full((60, 80, 3), 80, np.uint8)
    _, ledger = render_frame(frame, _withdrawal_spec())
    assert all(row["kind"] not in {"halo", "zone_stripes", "connector", "trail"} for row in ledger["rendered_layers"])
    assert any(row["reason"] == "AIRBORNE_GROUND_WITHDRAWN" for row in ledger["withheld_layers"])


def test_unknown_identity_keeps_only_an_approved_generic_screen_label() -> None:
    spec = _withdrawal_spec()
    layer = spec["layers"][0]
    layer.update({"kind": "follow_label", "semantic_type": "role_highlight",
                  "resolved_geometry": {"anchor_px": [40, 40], "subject_ref": "track-unknown", "identity_state": "unknown", "text": "球员", "bbox_hint": None}})
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    frame = np.full((60, 80, 3), 80, np.uint8)
    _, ledger = render_frame(frame, spec)
    assert ledger["rendered_layers"][0]["kind"] == "follow_label"
    wrong = copy.deepcopy(spec)
    wrong["layers"][0]["resolved_geometry"]["text"] = "#99"
    wrong["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(wrong)
    rendered, withdrawn = render_frame(frame, wrong)
    assert np.array_equal(rendered, frame)
    assert not withdrawn["rendered_layers"]

