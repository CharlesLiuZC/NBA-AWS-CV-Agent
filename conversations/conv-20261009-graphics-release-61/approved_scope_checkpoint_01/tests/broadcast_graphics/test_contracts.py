from __future__ import annotations

import copy
import math

import pytest

from tools.broadcast_graphics.contracts import (
    GraphicsSpecValidationError,
    graphics_spec_sha256,
    validate_graphics_spec,
)


def valid_spec() -> dict:
    ref = {
        "run_id": "run-a",
        "revision": "rev-1",
        "seg_id": "seg-1",
        "source_frame_index": 45,
        "source_pts_seconds": 1.5,
        "builder_version": "state-builder-v0.2",
        "cut_id": "cut-1",
    }
    spec = {
        "schema_version": "nba_graphics_spec/v2",
        "run_id": "run-a",
        "revision": "rev-1",
        "state_ref": ref,
        "source_ref": {
            "media_id": "media-1",
            "source_sha256": "a" * 64,
            "seg_id": "seg-1",
            "source_frame_index": 45,
            "source_pts_seconds": 1.5,
        },
        "timeline": {
            "occurrence_id": "occ-1",
            "presentation_mode": "freeze",
            "presentation_pts_seconds": 0.0,
            "reveal_stage": 3,
            "source_pts_seconds": 1.5,
            "source_pts_range": [1.5, 1.5],
        },
        "camera": {
            "schema_version": "camera_mapping/v1",
            "run_id": "run-a",
            "revision": "rev-1",
            "state_ref": ref,
            "status": "valid",
            "cut_id": "cut-1",
            "source_frame_index": 45,
            "source_pts_seconds": 1.5,
            "frame": {"width_px": 200, "height_px": 120},
            "valid_from_source_pts_seconds": 1.0,
            "valid_until_source_pts_seconds": 2.0,
            "source_unit": "court_ft",
            "target_unit": "image_px",
            "provenance_mode": "manual_corrected",
            "temporal_mode": "offline_smoothed",
            "content_sha256": "b" * 64,
        },
        "frame": {
            "width_px": 200,
            "height_px": 120,
            "source_frame_index": 45,
            "source_pts_seconds": 1.5,
        },
        "layers": [
            {
                "layer_id": "caption-1",
                "kind": "caption",
                "semantic_type": "caption",
                "claim_id": "claim-1",
                "coordinate_space": "image_px",
                "unit": "px",
                "resolved_geometry": {
                    "safe_zone": "top_center",
                    "text": "上游审核原文",
                    "text_source": "claim.allowed_phrases",
                },
                "style": {"preset": "clean_broadcast_v2", "role": "observed"},
                "lifecycle": {"active": True, "withdrawal_reason": None, "source_pts_range": [1.5, 1.5]},
                "evidence_refs": [{"ref_id": "evidence:1", "source_kind": "worldstate", "sha256": "c" * 64}],
            }
        ],
        "skipped": [],
        "bindings": {"identity": {"status": "NOT_AVAILABLE", "content_sha256": None}, "mask_refs": []},
        "render_config": {"style_preset": "clean_broadcast_v2"},
        "publication_status": "UNPUBLISHED_COMPILED",
        "hashes": {
            "visual_spec_sha256": "d" * 64,
            "claim_graph_sha256": "e" * 64,
            "frame_state_sha256": "f" * 64,
            "camera_mapping_sha256": "1" * 64,
        },
    }
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    return spec


def rehash(spec: dict) -> dict:
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    return spec


def test_valid_contract_and_hash_binding():
    validate_graphics_spec(valid_spec())
    tampered = valid_spec()
    tampered["layers"][0]["resolved_geometry"]["text"] = "被篡改"
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(tampered)
    assert caught.value.code == "GRAPHICS_SPEC_HASH"


@pytest.mark.parametrize("value", [None, "1.5", math.nan, math.inf])
def test_pts_missing_string_or_nonfinite_has_deterministic_error(value):
    spec = valid_spec()
    spec["source_ref"]["source_pts_seconds"] = value
    if not isinstance(value, float) or math.isfinite(value):
        rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == "FINITE_NUMBER"


def test_same_run_revision_frame_and_pts_are_strict():
    for path, value in (
        (("state_ref", "revision"), "rev-stale"),
        (("frame", "source_frame_index"), 46),
        (("timeline", "source_pts_seconds"), 1.6),
        (("camera", "state_ref", "seg_id"), "seg-2"),
    ):
        spec = valid_spec()
        target = spec
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        if not isinstance(value, float) or math.isfinite(value):
            rehash(spec)
        with pytest.raises(GraphicsSpecValidationError) as caught:
            validate_graphics_spec(spec)
        assert caught.value.code == "BINDING_MISMATCH"


def test_style_reveal_semantic_kind_and_free_geometry_are_closed():
    spec = valid_spec()
    spec["render_config"]["style_preset"] = "../../arbitrary.js"
    spec["layers"][0]["style"]["preset"] = "../../arbitrary.js"
    rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == "STYLE_PRESET"

    spec = valid_spec()
    spec["timeline"]["reveal_stage"] = 4
    rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == "REVEAL_STAGE"

    spec = valid_spec()
    spec["layers"][0]["kind"] = "halo"
    rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == "SEMANTIC_KIND_MISMATCH"

    spec = valid_spec()
    spec["layers"][0]["resolved_geometry"]["asset_path"] = "C:/arbitrary.png"
    rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == "GEOMETRY_KEYS"


def test_mask_binding_wrong_frame_size_or_review_boundary_is_rejected():
    mask = {
        "mask_ref": "mask:" + "9" * 64,
        "sha256": "9" * 64,
        "subject_ref": "p1",
        "review_status": "human_approved",
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "ground_contact_state": "grounded",
        "ground_contact_point_px": [40, 60],
        "review_evidence_sha256": "8" * 64,
        "source_frame_index": 45,
        "source_pts_seconds": 1.5,
        "width_px": 200,
        "height_px": 120,
    }
    for key, value, code in (
        ("source_frame_index", 46, "BINDING_MISMATCH"),
        ("width_px", 201, "BINDING_MISMATCH"),
        ("source_pts_seconds", math.nan, "FINITE_NUMBER"),
        ("review_status", "agent_reviewed_approved", "MASK_REVIEW_BOUNDARY"),
    ):
        spec = valid_spec()
        spec["bindings"]["mask_refs"] = [copy.deepcopy(mask)]
        spec["bindings"]["mask_refs"][0][key] = value
        if not isinstance(value, float) or math.isfinite(value):
            rehash(spec)
        with pytest.raises(GraphicsSpecValidationError) as caught:
            validate_graphics_spec(spec)
        assert caught.value.code == code


def local_directed_spec():
    spec = valid_spec()
    spec["publication_status"] = "LOCAL_VALIDATION"
    layer = spec["layers"][0]
    layer.update({"kind": "connector", "semantic_type": "corridor"})
    layer["resolved_geometry"] = {
        "points_px": [[40, 60], [80, 60]], "continuity_ok": True,
        "relation_kind": "directed_relationship", "approved_direction": True,
        "direction_evidence_ref_ids": ["evidence:1"],
    }
    layer["evidence_refs"][0]["source_kind"] = "directed_relationship"
    return rehash(spec)


def test_local_directed_connector_contract_accepts_typed_immutable_evidence():
    validate_graphics_spec(local_directed_spec())


@pytest.mark.parametrize("mutation,code", [
    ("missing_approval", "DIRECTION_APPROVAL"),
    ("unsupported_relation", "DIRECTION_APPROVAL"),
    ("unbound_ref", "DIRECTION_EVIDENCE"),
    ("untyped_evidence", "DIRECTION_EVIDENCE"),
    ("unhashed_evidence", "DIRECTION_EVIDENCE"),
    ("production", "DIRECTION_LOCAL_ONLY"),
])
def test_directed_material_cannot_bypass_compiler_contract_binding(mutation, code):
    spec = local_directed_spec()
    layer = spec["layers"][0]
    geometry = layer["resolved_geometry"]
    if mutation == "missing_approval":
        geometry.pop("approved_direction")
    elif mutation == "unsupported_relation":
        geometry["relation_kind"] = "role_relationship_schematic"
    elif mutation == "unbound_ref":
        geometry["direction_evidence_ref_ids"] = ["evidence:other"]
    elif mutation == "untyped_evidence":
        layer["evidence_refs"][0]["source_kind"] = "worldstate"
    elif mutation == "unhashed_evidence":
        layer["evidence_refs"][0].pop("sha256")
    else:
        spec["publication_status"] = "UNPUBLISHED_COMPILED"
    rehash(spec)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        validate_graphics_spec(spec)
    assert caught.value.code == code
