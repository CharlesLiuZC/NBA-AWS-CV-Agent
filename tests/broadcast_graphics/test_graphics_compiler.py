from __future__ import annotations

import copy
import hashlib
import json
import math

import pytest

from tools.broadcast_graphics.contracts import GraphicsSpecValidationError, canonical_sha256, validate_graphics_spec
from tools.broadcast_graphics.graphics_compiler import compile_graphics_spec


def compiler_inputs(*, local: bool = False) -> dict:
    run_id, revision, seg_id, frame, pts = "run-a", "rev-1", "seg-1", 45, 1.5
    state_ref = {
        "run_id": run_id,
        "seg_id": seg_id,
        "source_frame_index": frame,
        "source_t_s": pts,
        "pts": None,
        "builder_version": "state-builder-v0.2",
        "cut_id": "cut-1",
    }
    # Production consumers obtain revision/PTS from immutable release bindings;
    # the sole-writer FrameState stays in its canonical shape.
    if not local:
        state_ref.update({"revision": revision, "source_pts_seconds": pts})
    frame_state = {
        "schema_version": "framestate/v2",
        "state_ref": state_ref,
        "frame": {"width_px": 200, "height_px": 120},
        "players": [
            {
                "player_id": "p1",
                "pose": {
                    "ankle_l": {"xy": [40, 60], "visible": True},
                    "ankle_r": {"xy": [40, 60], "visible": True},
                },
            },
            {
                "player_id": "p2",
                "pose": {
                    "ankle_l": {"xy": [80, 60], "visible": True},
                    "ankle_r": {"xy": [80, 60], "visible": True},
                },
            },
        ],
    }
    source_ref = {
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "source_frame_index": frame,
        "source_pts_seconds": pts,
        "media_id": "media-1",
        "source_sha256": "a" * 64,
        "frame": {"width_px": 200, "height_px": 120},
    }
    if local:
        source_ref["publication_status"] = "LOCAL_VALIDATION"
    camera_state_ref = {
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "source_frame_index": frame,
        "source_pts_seconds": pts,
        "builder_version": "state-builder-v0.2",
        "cut_id": "cut-1",
    }
    camera = {
        "schema_version": "camera_mapping/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": camera_state_ref,
        "status": "valid",
        "source_frame_index": frame,
        "source_pts_seconds": pts,
        "cut_id": "cut-1",
        "frame": {"width_px": 200, "height_px": 120},
        "valid_from_source_pts_seconds": 1.0,
        "valid_until_source_pts_seconds": 2.0,
        "source_unit": "court_ft",
        "target_unit": "image_px",
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "H_court_to_image": [[2, 0, 0], [0, 2, 0], [0, 0, 1]],
    }
    as_of = dict(camera_state_ref)
    claim = {
        "claim_id": "claim-main",
        "kind": "scenario",
        "as_of": as_of,
        "evidence_refs": [{"type": "worldstate", "sha256": "c" * 64}],
        "dependency_claim_ids": [],
        "status": "active",
        "display_policy": "show",
        "allowed_phrases": ["证据范围内，窗口仍需观察"],
        "forbidden_phrases": ["Gravity", "xFG", "概率"],
    }
    graph = {
        "schema": "claim_graph/v1",
        "state": "PASS",
        "run_id": run_id,
        "revision": revision,
        "claims": [claim],
    }
    visual = {
        "schema": "visual_spec/v1",
        "run_id": run_id,
        "revision": revision,
        "layers": [
            {
                "type": "role_highlight",
                "layer_id": "role-1",
                "claim_id": "claim-main",
                "geometry": {
                    "subject": {
                        "subject_ref": "p1",
                        "court_xy_ft": [20, 30],
                        "foot_px": [40, 60],
                        "label": "接应点",
                    }
                },
            },
            {
                "type": "corridor",
                "layer_id": "corridor-1",
                "claim_id": "claim-main",
                "geometry": {
                    "holder": "p1",
                    "target": "p2",
                    "points_court_ft": [[20, 30], [30, 30], [40, 30]],
                    "half_width_px": 8,
                    "continuity_ok": True,
                    "relation_kind": "pass_corridor",
                },
            },
            {
                "type": "time_band",
                "layer_id": "time-1",
                "claim_id": "claim-main",
                "band": {"segments": [{"label": "arrival", "range_seconds": [-0.2, 0.4]}]},
            },
            {
                "type": "caption",
                "layer_id": "caption-1",
                "claim_id": "claim-main",
                "text": "证据范围内，窗口仍需观察",
                "safe_zone": "top_center",
            },
        ],
        "timeline": {
            "occurrence_id": "occ-1",
            "presentation_mode": "freeze",
            "presentation_pts_seconds": 0.0,
            "reveal_stage": 3,
        },
    }
    identity = {
        "schema_version": "identity_evidence/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": camera_state_ref,
        "status": "valid",
        "bindings": [
            {
                "subject_ref": "p1",
                "track_id": "p1",
                "identity_state": "confirmed",
                "display_name": "Known Player",
                "jersey_number": "7",
                "bbox_xyxy_px": [30, 20, 50, 60],
                "valid_frame_range": [45, 45],
                "evidence_refs": ["roster-exact"],
            }
        ],
    }
    review = "agent_reviewed_approved" if local else "human_approved"
    masks = []
    for subject, point, digest in (("p1", [40, 60], "d" * 64), ("p2", [80, 60], "e" * 64)):
        row = {
            "schema_version": "nba_mask_sidecar/v1",
            "run_id": run_id,
            "revision": revision,
            "seg_id": seg_id,
            "source_frame_index": frame,
            "source_pts_seconds": pts,
            "width_px": 200,
            "height_px": 120,
            "sha256": digest,
            "subject_ref": subject,
            "review_status": review,
            "provenance_mode": "manual_corrected",
            "temporal_mode": "offline_smoothed",
            "ground_contact_state": "grounded",
            "ground_contact_point_px": point,
            "evidence_refs": ["annotation:/players/foot"],
        }
        if local:
            row.update({"reviewer": "root", "limitations": ["LOCAL_VALIDATION agent review only"]})
        masks.append(row)
    return {
        "visual_spec": visual,
        "claim_graph": graph,
        "frame_state": frame_state,
        "camera_mapping": camera,
        "identity_evidence": identity,
        "source_ref": source_ref,
        "mask_refs": masks,
    }


def compile_case(data: dict) -> dict:
    return compile_graphics_spec(**data)


def test_compile_strict_spec_and_dense_projected_halo():
    spec = compile_case(compiler_inputs())
    validate_graphics_spec(spec)
    assert spec["publication_status"] == "UNPUBLISHED_COMPILED"
    assert {layer["kind"] for layer in spec["layers"]} == {
        "spotlight", "halo", "follow_label", "zone_stripes", "connector", "time_band", "caption"
    }
    halo = next(layer for layer in spec["layers"] if layer["kind"] == "halo")
    assert len(halo["resolved_geometry"]["ground_polygon_px"]) == 96
    caption = next(layer for layer in spec["layers"] if layer["kind"] == "caption")
    assert caption["resolved_geometry"]["safe_zone"] == "top_center"


@pytest.mark.parametrize("status", ["invalid", "stale"])
def test_invalid_or_stale_camera_withholds_all_ground_but_keeps_screen_label(status):
    data = compiler_inputs()
    data["camera_mapping"]["status"] = status
    data["camera_mapping"]["H_court_to_image"] = None
    spec = compile_case(data)
    assert [layer["kind"] for layer in spec["layers"]] == ["follow_label", "time_band", "caption"]
    assert any(row["reason_code"] == "CAMERA_NOT_VALID_FOR_GROUND" for row in spec["skipped"])


def test_airborne_and_unknown_ground_states_emit_no_ground_layers():
    for ground_state in ("airborne", "unknown"):
        data = compiler_inputs()
        for mask in data["mask_refs"]:
            mask["ground_contact_state"] = ground_state
            if ground_state == "unknown":
                mask["ground_contact_point_px"] = None
        spec = compile_case(data)
        assert not ({"spotlight", "halo", "zone_stripes", "connector"} & {layer["kind"] for layer in spec["layers"]})
        assert any(row["reason_code"] in {"AIRBORNE_GROUND_WITHDRAWN", "GROUND_STATE_UNKNOWN"} for row in spec["skipped"])


def test_degraded_claim_can_keep_caption_and_label_but_not_ground():
    data = compiler_inputs()
    claim = data["claim_graph"]["claims"][0]
    claim["status"] = "degraded"
    claim["display_policy"] = "show_with_limit"
    spec = compile_case(data)
    assert {layer["kind"] for layer in spec["layers"]} == {"follow_label", "time_band", "caption"}
    assert any(row["reason_code"] == "LIMITED_CLAIM_GROUND_WITHDRAWN" for row in spec["skipped"])


def test_identity_unknown_is_anonymous_and_conflict_removes_label():
    data = compiler_inputs()
    binding = data["identity_evidence"]["bindings"][0]
    binding.update({"identity_state": "unknown", "display_name": None, "jersey_number": None})
    spec = compile_case(data)
    label = next(layer for layer in spec["layers"] if layer["kind"] == "follow_label")
    assert label["resolved_geometry"]["text"] == "接应点"
    assert "Known Player" not in str(spec) and "#7" not in str(spec)

    data = compiler_inputs()
    binding = data["identity_evidence"]["bindings"][0]
    binding.update({"identity_state": "conflict", "display_name": None, "jersey_number": None})
    spec = compile_case(data)
    assert not any(layer["kind"] == "follow_label" for layer in spec["layers"])
    assert any(row["reason_code"] == "IDENTITY_CONFLICT_LABEL_WITHDRAWN" for row in spec["skipped"])


@pytest.mark.parametrize(
    ("path", "value", "code"),
    [
        (("source_ref", "revision"), "rev-stale", "BINDING_MISMATCH"),
        (("mask_refs", 0, "source_frame_index"), 46, "BINDING_MISMATCH"),
        (("mask_refs", 0, "source_pts_seconds"), 1.6, "MASK_PTS_MISMATCH"),
        (("mask_refs", 0, "width_px"), 201, "BINDING_MISMATCH"),
        (("mask_refs", 0, "source_pts_seconds"), math.nan, "FINITE_NUMBER"),
    ],
)
def test_stale_revision_and_mask_bindings_fail_deterministically(path, value, code):
    data = compiler_inputs()
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == code


def test_mask_file_hash_mismatch_is_rejected(tmp_path):
    mask_file = tmp_path / "mask.bin"
    mask_file.write_bytes(b"actual-mask")
    data = compiler_inputs()
    data["mask_refs"][0]["path"] = str(mask_file)
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "MASK_HASH_MISMATCH"


def test_model_coordinates_caption_injection_and_unapproved_style_are_rejected():
    data = compiler_inputs()
    data["visual_spec"]["layers"][0]["model_coordinates"] = [[0, 0]]
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "UNTRUSTED_PRESENTATION_INPUT"

    data = compiler_inputs()
    data["visual_spec"]["layers"][-1]["text"] = "模型自由写入的结论"
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "CAPTION_NOT_APPROVED"

    data = compiler_inputs()
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_graphics_spec(**data, style_preset="../../custom.js")
    assert caught.value.code == "STYLE_PRESET"


def test_local_validation_does_not_turn_unknown_or_no_h_into_floor_geometry():
    data = compiler_inputs(local=True)
    data["camera_mapping"]["status"] = "invalid"
    data["camera_mapping"]["H_court_to_image"] = None
    for mask in data["mask_refs"]:
        mask["ground_contact_state"] = "unknown"
        mask["ground_contact_point_px"] = None
    spec = compile_case(data)
    assert spec["publication_status"] == "LOCAL_VALIDATION"
    assert not ({"halo", "spotlight", "zone_stripes", "connector"} & {layer["kind"] for layer in spec["layers"]})
    assert any(layer["kind"] == "follow_label" for layer in spec["layers"])


def test_transitive_dependency_with_future_evidence_withdraws_leaf_layer():
    data = compiler_inputs()
    base = data["claim_graph"]["claims"][0]
    parent = copy.deepcopy(base)
    parent["claim_id"] = "claim-parent"
    parent["evidence_refs"] = [{"type": "outcome", "post_t0": True}]
    base["dependency_claim_ids"] = ["claim-parent"]
    data["claim_graph"]["claims"].append(parent)
    spec = compile_case(data)
    assert spec["layers"] == []
    assert all(row["reason_code"] == "DEPENDENCY_FUTURE_EVIDENCE_FORBIDDEN" for row in spec["skipped"])


def test_dependency_cycle_fails_closed_without_recursion_error():
    data = compiler_inputs()
    first = data["claim_graph"]["claims"][0]
    second = copy.deepcopy(first)
    second["claim_id"] = "claim-second"
    first["dependency_claim_ids"] = ["claim-second"]
    second["dependency_claim_ids"] = ["claim-main"]
    data["claim_graph"]["claims"].append(second)
    spec = compile_case(data)
    assert spec["layers"] == []
    assert all("DEPENDENCY_CYCLE" in row["reason_code"] for row in spec["skipped"])


def test_native_state_aliases_bind_external_release_revision_without_mutation():
    data = compiler_inputs()
    state = data["frame_state"]
    state["state_ref"].pop("revision")
    state["state_ref"].pop("source_pts_seconds")
    before = copy.deepcopy(state)
    spec = compile_case(data)
    assert spec["state_ref"]["revision"] == "rev-1"
    assert spec["state_ref"]["source_pts_seconds"] == 1.5
    assert state == before


def _millisecond_state_inputs(*, local=True):
    data = compiler_inputs(local=local)
    data["frame_state"]["state_ref"].pop("source_pts_seconds", None)
    data["frame_state"]["state_ref"]["source_t_s"] = 1.533
    exact = 46 / 30
    data["source_ref"]["source_pts_seconds"] = exact
    data["source_ref"]["timestamp_bridge"] = {
        "method": "ffprobe_exact_frame", "source_frame_index": 45,
        "original_source_t_s": 1.533, "exact_source_pts_seconds": exact,
        "error_seconds": exact - 1.533, "source_media_sha256": "a" * 64,
        "evidence_ref": "media_probe.json#/frames/source_frame_index=45", "evidence_sha256": "f" * 64,
    }
    data["camera_mapping"]["source_pts_seconds"] = exact
    data["camera_mapping"]["state_ref"]["source_pts_seconds"] = exact
    data["claim_graph"]["claims"][0]["as_of"]["source_pts_seconds"] = exact
    data["identity_evidence"]["state_ref"]["source_pts_seconds"] = exact
    for mask in data["mask_refs"]:
        mask["source_pts_seconds"] = exact
    return data


def test_local_native_millisecond_state_binds_exact_external_pts_without_rewriting():
    data = _millisecond_state_inputs()
    original = copy.deepcopy(data["frame_state"])
    spec = compile_case(data)
    assert spec["frame"]["source_pts_seconds"] == 46 / 30
    assert spec["source_ref"]["source_pts_seconds"] == 46 / 30
    assert spec["hashes"]["frame_state_sha256"] == canonical_sha256(original)
    assert data["frame_state"] == original
    assert spec["layers"]


@pytest.mark.parametrize("mutation", ["production", "explicit_pts", "outside_rounding", "other_frame"])
def test_millisecond_pts_binding_is_bounded_to_local_native_missing_pts(mutation):
    data = _millisecond_state_inputs(local=mutation != "production")
    if mutation == "explicit_pts":
        data["frame_state"]["state_ref"]["pts"] = 1.533
    elif mutation == "outside_rounding":
        data["frame_state"]["state_ref"]["source_t_s"] = 1.534
    elif mutation == "other_frame":
        data["source_ref"]["source_frame_index"] = 46
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "BINDING_MISMATCH"


@pytest.mark.parametrize("field,value,code", [
    ("method", "model_estimate", "BINDING_MISMATCH"),
    ("source_frame_index", 46, "BINDING_MISMATCH"),
    ("original_source_t_s", 1.534, "BINDING_MISMATCH"),
    ("exact_source_pts_seconds", 1.534, "BINDING_MISMATCH"),
    ("error_seconds", 0.0, "TIMESTAMP_BRIDGE_ERROR"),
    ("source_media_sha256", "b" * 64, "BINDING_MISMATCH"),
    ("evidence_sha256", "bad", "SHA256"),
    ("evidence_ref", "media_probe.json#/frames/source_frame_index=46", "TIMESTAMP_BRIDGE_EVIDENCE"),
])
def test_local_rounding_bridge_requires_exact_source_proof_metadata(field, value, code):
    data = _millisecond_state_inputs()
    data["source_ref"]["timestamp_bridge"][field] = value
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == code


def test_occurrence_only_preview_retains_released_reveal_and_presentation():
    data = compiler_inputs()
    data["visual_spec"]["timeline"].update({"presentation_mode": "freeze", "reveal_stage": 1, "presentation_pts_seconds": 2.0})
    spec = compile_graphics_spec(**data, timeline={"occurrence_id": "occ-1"})
    assert spec["timeline"]["presentation_mode"] == "freeze"
    assert spec["timeline"]["reveal_stage"] == 1
    assert spec["timeline"]["presentation_pts_seconds"] == 2.0


@pytest.mark.parametrize("evidence", [
    {"source_kind": "outcome"},
    {"type": "worldstate", "source_kind": "outcome"},
    {"type": "worldstate", "state_ref": {"source_pts_seconds": 1.6}},
    {"type": "worldstate", "max_source": {"source_frame_index": 46}},
    {"type": "worldstate", "source_ref": {"run_id": "run-other"}},
])
def test_future_or_other_view_evidence_withdraws_without_a_post_t0_flag(evidence):
    data = compiler_inputs()
    data["claim_graph"]["claims"][0]["evidence_refs"] = [evidence]
    spec = compile_case(data)
    assert not spec["layers"]
    assert all(row["reason_code"] == "FUTURE_EVIDENCE_FORBIDDEN" for row in spec["skipped"])


def test_noncanonical_state_schema_is_rejected():
    data = compiler_inputs()
    data["frame_state"]["schema_version"] = "frame_state/local-validation-v1"
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "BINDING_MISMATCH"


def test_approved_numeric_caption_still_requires_exact_source_evidence():
    data = compiler_inputs()
    data["visual_spec"]["layers"] = [data["visual_spec"]["layers"][-1]]
    text = "官方 xFG 42%"
    data["visual_spec"]["layers"][0]["text"] = text
    claim = data["claim_graph"]["claims"][0]
    claim["allowed_phrases"] = [text]
    claim["forbidden_phrases"] = []
    claim["kind"] = "official"
    claim["evidence_refs"] = [{"type": "official", "join_status": "matched"}]
    with pytest.raises(GraphicsSpecValidationError) as caught:
        compile_case(data)
    assert caught.value.code == "UNSOURCED_METRIC_TEXT"
    claim["evidence_refs"] = [{"type": "official", "join_status": "matched", "method": "exact_unique", "sha256": "1" * 64}]
    assert compile_case(data)["layers"][0]["resolved_geometry"]["text"] == text


def _local_direction_inputs():
    data = compiler_inputs(local=True)
    data["visual_spec"]["layers"] = [data["visual_spec"]["layers"][1]]
    claim = data["claim_graph"]["claims"][0]
    claim["kind"] = "observed"
    geometry = data["visual_spec"]["layers"][0]["geometry"]
    geometry.update({"relation_kind": "directed_relationship", "approved_direction": True})
    evidence = {
        "type": "directed_relationship", "approved_direction": True,
        "state_ref": copy.deepcopy(data["camera_mapping"]["state_ref"]),
        "source_subject_ref": "p1", "target_subject_ref": "p2",
        "points_court_ft": copy.deepcopy(geometry["points_court_ft"]),
        "review_status": "agent_reviewed_approved", "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed", "limitations": ["LOCAL_VALIDATION synthetic source-direction fixture; no GOLD or game inference"],
    }
    evidence["sha256"] = canonical_sha256(evidence)
    claim["evidence_refs"].append(evidence)
    geometry["direction_evidence_refs"] = [copy.deepcopy(evidence)]
    return data


def test_local_direction_compiles_and_renders_real_arrow_pixels(tmp_path):
    import cv2
    import numpy as np
    from tools.broadcast_graphics.compositor import render_frame
    from tools.broadcast_graphics.ledger import validate_render_ledger

    data = _local_direction_inputs()
    source = np.full((120, 200, 3), 44, dtype=np.uint8)
    masks = {}
    for index, (subject, x) in enumerate((("p1", 40), ("p2", 80))):
        source[18:58, x - 4:x + 5] = (80, 155, 210)
        alpha = np.zeros((120, 200), dtype=np.uint8)
        alpha[18:58, x - 4:x + 5] = 255
        mask_path = tmp_path / f"{subject}-alpha.png"
        assert cv2.imwrite(str(mask_path), alpha)
        digest = hashlib.sha256(mask_path.read_bytes()).hexdigest()
        data["mask_refs"][index].update({"sha256": digest, "path": str(mask_path)})
        masks[subject] = {"alpha": alpha, "review": {"status": "approved"}, "sha256": digest,
            "source_frame_index": 45, "source_pts_seconds": 1.5, "width_px": 200, "height_px": 120}
    original = copy.deepcopy(data)
    approved = compile_case(data)
    arrow = next(layer for layer in approved["layers"] if layer["kind"] == "connector")
    assert arrow["resolved_geometry"]["approved_direction"] is True
    assert arrow["resolved_geometry"]["points_px"] == [[40.0, 60.0], [60.0, 60.0], [80.0, 60.0]]
    assert arrow["resolved_geometry"]["direction_evidence_ref_ids"] == [arrow["evidence_refs"][-1]["ref_id"]]
    assert data == original
    rendered, ledger = render_frame(source, approved, masks)
    validate_render_ledger(ledger, approved)
    assert ledger["status"] == "READY"
    undirected_data = copy.deepcopy(data)
    undirected_data["visual_spec"]["layers"][0]["geometry"].pop("approved_direction")
    undirected = compile_case(undirected_data)
    plain, plain_ledger = render_frame(source, undirected, masks)
    validate_render_ledger(plain_ledger, undirected)
    assert not np.array_equal(rendered, plain)
    assert np.array_equal(rendered[25:50, 37:44], source[25:50, 37:44])
    for name, image in (("source.png", source), ("approved-arrow.png", rendered), ("undirected.png", plain)):
        assert cv2.imwrite(str(tmp_path / name), image)
    for name, value in (("local-direction-inputs.json", data), ("approved-arrow-spec.json", approved),
                        ("undirected-spec.json", undirected), ("approved-arrow-ledger.json", ledger)):
        (tmp_path / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")


@pytest.mark.parametrize("mutation,reason", [
    ("no_approval", "DIRECTION_NOT_APPROVED"),
    ("no_refs", "DIRECTION_EVIDENCE_REQUIRED"),
    ("not_in_claim", "DIRECTION_EVIDENCE_NOT_IN_CLAIM"),
    ("reverse_points", "DIRECTION_POINT_ORDER_MISMATCH"),
    ("reverse_both", "DIRECTION_ENDPOINT_GEOMETRY_MISMATCH"),
    ("production", "DIRECTION_LOCAL_VALIDATION_ONLY"),
])
def test_direction_without_same_reviewed_order_remains_undirected(mutation, reason):
    data = _local_direction_inputs()
    geometry = data["visual_spec"]["layers"][0]["geometry"]
    if mutation == "no_approval":
        geometry.pop("approved_direction")
    elif mutation == "no_refs":
        geometry.pop("direction_evidence_refs")
    elif mutation == "not_in_claim":
        data["claim_graph"]["claims"][0]["evidence_refs"].pop()
    elif mutation == "reverse_points":
        geometry["points_court_ft"].reverse()
    elif mutation == "reverse_both":
        geometry["points_court_ft"].reverse()
        geometry["direction_evidence_refs"][0]["points_court_ft"].reverse()
        data["claim_graph"]["claims"][0]["evidence_refs"][-1]["points_court_ft"].reverse()
    else:
        data["source_ref"].pop("publication_status")
        for mask in data["mask_refs"]:
            mask["review_status"] = "human_approved"
    spec = compile_case(data)
    connector = next(layer for layer in spec["layers"] if layer["kind"] == "connector")
    assert "approved_direction" not in connector["resolved_geometry"]
    assert connector["resolved_geometry"]["relation_kind"] == "claim_corridor"
    assert any(row["reason_code"] == reason for row in spec["skipped"])


@pytest.mark.parametrize("mutation,reason", [("withdrawn", "CLAIM_WITHDRAWN"), ("future", "FUTURE_EVIDENCE_FORBIDDEN")])
def test_withdrawn_or_future_direction_claim_emits_no_corridor(mutation, reason):
    data = _local_direction_inputs()
    claim = data["claim_graph"]["claims"][0]
    if mutation == "withdrawn":
        claim.update({"status": "withdrawn", "display_policy": "hide", "withdrawal_reason": "direction evidence withdrawn"})
    else:
        claim["evidence_refs"][-1]["state_ref"]["source_pts_seconds"] = 1.6
    spec = compile_case(data)
    assert not spec["layers"]
    assert any(row["reason_code"] == reason for row in spec["skipped"])
