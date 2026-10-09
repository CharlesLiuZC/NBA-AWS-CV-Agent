from copy import deepcopy
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
import pytest

from tools.broadcast_graphics.mask.sidecar import MaskSidecarError, load_approved_masks, sha256_file, subject_ref_sha256, validate_mask_sidecar


ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts/broadcast_graphics_inputs_20261009"


@pytest.fixture
def mask(tmp_path):
    alpha = np.zeros((240, 320), dtype=np.uint8)
    alpha[50:100, 90:140] = 255; alpha[50, 90:140] = 128
    path = tmp_path / "alpha.png"; Image.fromarray(alpha).save(path)
    ref = {"run_id": "r", "revision": "v1", "seg_id": "s1", "cut_id": "c1", "source_frame_index": 435, "source_pts_seconds": 14.5}
    item = {"schema_version": "nba_mask_sidecar/v1", "mode": "manual_corrected", **ref, "state_ref": dict(ref), "source_media_sha256": "a" * 64, "source_frame_sha256": "b" * 64, "frame_size": {"width": 320, "height": 240}, "subjects": [{"subject_ref": "hero", "identity_state": "confirmed", "display_label": "#21", "ground_contact_state": "grounded", "airborne": False, "footpoint_px": [100.0, 99.0]}], "masks": [{"subject_ref": "hero", "subject_ref_sha256": subject_ref_sha256("hero"), "role": "foreground_subject", "alpha_path": "alpha.png", "sha256": sha256_file(path), "bbox_xyxy": [90, 50, 140, 100], "source_frame_index": 435, "source_pts_seconds": 14.5, "source_frame_sha256": "b" * 64, "coverage_ratio": 2500 / (320 * 240), "review": {"status": "approved", "reviewer": "agent/root", "reviewed_at": "2026-10-09T04:05:42+08:00"}}]}
    return item, tmp_path, alpha


def test_reader_loads_same_pixels_only_after_all_binding_checks(mask):
    item, root, alpha = mask
    path = root / "sidecar.json"; path.write_text(json.dumps(item))
    data, arrays = load_approved_masks(path, root, expected_source_frame_index=435, expected_source_pts_seconds=14.5, expected_source_media_sha256="a" * 64, expected_source_frame_sha256="b" * 64, expected_frame_size=(320, 240), expected_run_id="r", expected_revision="v1", expected_seg_id="s1", expected_cut_id="c1", expected_subject_refs=["hero"])
    assert np.array_equal(arrays[0], alpha) and data["subjects"][0]["subject_ref"] == "hero"


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "14.5", True])
def test_numeric_nan_inf_string_and_bool_cannot_bypass_comparisons(mask, bad):
    item, root, _ = mask
    for field in ("source_pts_seconds", "source_frame_index"):
        changed = deepcopy(item); changed[field] = bad
        assert validate_mask_sidecar(changed, root)
        changed = deepcopy(item); changed["masks"][0][field] = bad
        assert validate_mask_sidecar(changed, root)
    changed = deepcopy(item); changed["masks"][0]["coverage_ratio"] = bad
    assert "INVALID_ALPHA_COVERAGE" in validate_mask_sidecar(changed, root)
    changed = deepcopy(item); changed["subjects"][0]["footpoint_px"][0] = bad
    assert "INVALID_SUBJECT_FOOTPOINT" in validate_mask_sidecar(changed, root)


@pytest.mark.parametrize("field,bad,issue", [("source_media_sha256", "c" * 64, "SOURCE_MEDIA_SHA256_MISMATCH"), ("source_frame_sha256", "c" * 64, "SOURCE_FRAME_SHA256_MISMATCH"), ("source_frame_index", 436, "SOURCE_FRAME_INDEX_MISMATCH"), ("source_pts_seconds", 14.6, "SOURCE_PTS_MISMATCH")])
def test_wrong_source_frame_and_media_fail_closed(mask, field, bad, issue):
    item, root, _ = mask; item[field] = bad
    assert issue in validate_mask_sidecar(item, root, expected_source_media_sha256="a" * 64, expected_source_frame_sha256="b" * 64, expected_source_frame_index=435, expected_source_pts_seconds=14.5)


@pytest.mark.parametrize("bad", [
    "../alpha.png", "../../alpha.png", "C:/untrusted/alpha.png", "/untrusted/alpha.png",
    r"C:\untrusted\alpha.png", "C:alpha.png", r"\untrusted\alpha.png",
    r"\\server\share\alpha.png", r"..\alpha.png", r"folder\..\alpha.png",
])
def test_mask_path_cannot_escape_artifact_root(mask, bad):
    item, root, _ = mask; item["masks"][0]["alpha_path"] = bad
    assert "ALPHA_PATH_INVALID" in validate_mask_sidecar(item, root)


def test_changed_subject_review_or_alpha_bytes_are_rejected(mask):
    item, root, _ = mask
    changed = deepcopy(item); changed["masks"][0]["subject_ref_sha256"] = "d" * 64
    assert "SUBJECT_REF_HASH_MISMATCH" in validate_mask_sidecar(changed, root)
    changed = deepcopy(item); changed["masks"][0]["review"]["status"] = "unreviewed"
    assert "MASK_NOT_APPROVED" in validate_mask_sidecar(changed, root)
    changed = deepcopy(item); changed["state_ref"]["seg_id"] = "another"
    assert "SEG_ID_ALIAS_CONFLICT" in validate_mask_sidecar(changed, root)
    Image.new("L", (20, 20), 128).save(root / "alpha.png")
    issues = validate_mask_sidecar(item, root)
    assert "ALPHA_SIZE_MISMATCH" in issues and "ALPHA_SHA256_MISMATCH" in issues


def test_airborne_alpha_approval_does_not_establish_a_floor_point(mask):
    item, root, _ = mask
    item["subjects"][0]["ground_contact_state"] = "airborne"
    item["subjects"][0]["airborne"] = True
    assert "AIRBORNE_SUBJECT_HAS_FLOOR_FOOTPOINT" in validate_mask_sidecar(item, root)
    item["subjects"][0]["footpoint_px"] = None
    assert validate_mask_sidecar(item, root) == []


def test_sidecar_path_itself_is_root_bound_before_json_is_read(mask, tmp_path):
    item, root, _ = mask
    outside = root.parent / (root.name + "_untrusted_sidecar.json")
    outside.write_text(json.dumps(item))
    with pytest.raises(MaskSidecarError, match="SIDECAR_PATH_OUTSIDE_ARTIFACT_ROOT"):
        load_approved_masks(outside, root)


def test_actual_root_reviewed_mask_is_exact_frame_only_and_readable():
    path = ARTIFACTS / "manual_corrected/mask_sidecar_frame435.json"
    if not path.exists():
        pytest.skip("local golden mask artifact unavailable")
    item = json.loads(path.read_text(encoding="utf-8"))
    _, arrays = load_approved_masks(path, ARTIFACTS, expected_source_media_sha256=item["source_media_sha256"], expected_source_frame_sha256=item["source_frame_sha256"], expected_source_frame_index=435, expected_source_pts_seconds=14.5, expected_frame_size=(2560, 1440), expected_run_id=item["run_id"], expected_revision=item["revision"], expected_seg_id="3", expected_cut_id="clip3-main-camera-cut0")
    assert len(arrays) == 4 and all(a.shape == (1440, 2560) for a in arrays)
    assert item["review_scope"]["reviewer_type"] == "coordinator_agent_visual_review"
    with pytest.raises(MaskSidecarError, match="SOURCE_FRAME_INDEX_MISMATCH"):
        load_approved_masks(path, ARTIFACTS, expected_source_frame_index=438)


def test_dual_inputs_share_no_manual_facts_or_evidence_into_automatic_suite():
    if not (ARTIFACTS / "fully_automatic/sole_writer_worldstate.jsonl").exists():
        pytest.skip("local producer integration artifacts unavailable")
    manual = json.loads((ARTIFACTS / "manual_corrected/graphics_inputs.json").read_text(encoding="utf-8"))
    automatic_path = ARTIFACTS / "fully_automatic/graphics_inputs.json"
    automatic = json.loads(automatic_path.read_text(encoding="utf-8"))
    assert "manual_annotations" not in automatic_path.read_text(encoding="utf-8")
    auto_frame = automatic["frames"][0]
    assert auto_frame["camera_mapping"]["status"] == "invalid" and auto_frame["identity_evidence"]["status"] == "invalid" and auto_frame["mask_refs"] == []
    state = auto_frame["frame_state"]
    assert state["state_ref"]["seg_id"] == 3
    assert state["events"] == [] and state["ball"]["possessor"] is None
    assert all(p["team"] == "unknown" and p["court_xy"] is None and p["possession_state"] == "unknown" for p in state["players"])
    original = [json.loads(line) for line in (ARTIFACTS / "fully_automatic/sole_writer_worldstate.jsonl").read_text(encoding="utf-8").splitlines()]
    assert state == next(row for row in original if row["state_ref"]["source_frame_index"] == 435)
    assert state != manual["frames"][0]["frame_state"]
    legacy = [json.loads(line) for line in (ROOT / "artifacts/golden_overlay_validation_20261008/run/worldstate.jsonl").read_text(encoding="utf-8").splitlines()]
    assert manual["frames"][0]["frame_state"] == next(row for row in legacy if row["state_ref"]["source_frame_index"] == 435)
    release = json.loads((ARTIFACTS / "fully_automatic/input_manifest.json").read_text(encoding="utf-8"))
    assert release["release_status"] == "WITHHELD" and release["render_policy"] == "clean_plate_only" and release["manual_evidence_refs"] == []


def test_dense_manual_labels_consume_exact_native_states_and_same_frame_observations():
    path = ARTIFACTS / "manual_corrected/graphics_inputs.json"
    if not path.exists():
        pytest.skip("local producer integration artifacts unavailable")
    frames = json.loads(path.read_text(encoding="utf-8"))["frames"]
    assert [f["source_frame_index"] for f in frames] == list(range(435, 451))
    legacy = {r["state_ref"]["source_frame_index"]: r for r in map(json.loads, (ROOT / "artifacts/golden_overlay_validation_20261008/run/worldstate.jsonl").read_text(encoding="utf-8").splitlines())}
    observations = {r["frame"]: r for r in map(json.loads, (ROOT / "artifacts/golden_overlay_validation_20261008/run/tracks.jsonl").read_text(encoding="utf-8").splitlines())}
    proof_path = ARTIFACTS / "media/media_probe.json"
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    proof_rows = {r["source_frame_index"]: r for r in proof["frames"]}
    for frame in frames:
        index = frame["source_frame_index"]
        assert frame["frame_state"] == legacy[index]
        assert frame["source_pts_seconds"] == frame["source_ref"]["source_pts_seconds"] == proof_rows[index]["pts_seconds"]
        assert frame["camera_mapping"]["source_pts_seconds"] == proof_rows[index]["pts_seconds"]
        assert frame["identity_evidence"]["source_pts_seconds"] == proof_rows[index]["pts_seconds"]
        for binding in frame["identity_evidence"]["bindings"]:
            track_id = int(binding["subject_ref"].removeprefix("track_"))
            row = next(p for p in observations[index]["players"] if p["id"] == track_id)
            assert binding["bbox_xyxy_px"] == row["bbox"]
            assert binding["valid_frame_range"] == [index, index]
        subjects = {b["subject_ref"] for b in frame["identity_evidence"]["bindings"]}
        assert subjects == ({"track_21", "track_31"} if index <= 447 else {"track_31"})
        if index != 435:
            assert frame["mask_refs"] == [] and frame["camera_mapping"]["status"] == "invalid"
        original = legacy[index]["state_ref"]["source_t_s"]
        if original != proof_rows[index]["pts_seconds"]:
            bridge = frame["source_ref"]["timestamp_bridge"]
            assert bridge["original_source_t_s"] == original
            assert bridge["source_frame_index"] == index
            assert bridge["exact_source_pts_seconds"] == proof_rows[index]["pts_seconds"]
            assert bridge["source_media_sha256"] == proof["source_media_sha256"]
            assert bridge["error_seconds"] == proof_rows[index]["pts_seconds"] - original
            assert bridge["evidence_sha256"] == sha256_file(proof_path)
            assert bridge["evidence_ref"] == proof_path.resolve().as_posix() + f"#/frames/source_frame_index={index}"
    release = json.loads((ARTIFACTS / "manual_corrected/release.json").read_text(encoding="utf-8"))
    assert any(r["sha256"] == sha256_file(proof_path) for r in release["artifacts"])
