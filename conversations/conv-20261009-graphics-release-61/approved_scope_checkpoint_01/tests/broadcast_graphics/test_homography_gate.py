from copy import deepcopy
import numpy as np
import pytest

from tools.broadcast_graphics.homography_gate import FrameRef, HomographyGateConfig, evaluate_homography, project_court_point


REF = FrameRef("run", "r1", "s1", 435, 14.5, "cut0")


def mapping():
    matrix = [[20.0, 0.0, 50.0], [0.0, 20.0, 20.0], [0.0, 0.0, 1.0]]
    return {"status": "valid", "state_ref": {"run_id": "run", "revision": "r1", "seg_id": "s1", "cut_id": "cut0", "source_frame_index": 435, "source_pts_seconds": 14.5}, "source_frame_index": 435, "source_pts_seconds": 14.5, "valid_from_source_pts_seconds": 14.5, "valid_until_source_pts_seconds": 14.5, "source_unit": "court_ft", "target_unit": "image_px", "H_court_to_image": matrix, "H_image_to_court": np.linalg.inv(matrix).tolist(), "reproj_err_px": 2.0, "holdout": {"count": 4, "p95_px": 3.0, "independent_of_fit_points": True}}


def test_h_inverse_and_projection_require_confirmed_floor_contact():
    decision = evaluate_homography(mapping(), REF)
    assert decision.valid
    assert project_court_point(decision, [4.0, 5.0], ground_contact="confirmed") == pytest.approx((130, 120))
    for status in ("unknown", "airborne", "not_visible"):
        assert project_court_point(decision, [4.0, 5.0], ground_contact=status) is None


@pytest.mark.parametrize("field,bad", [("H_court_to_image", [[1, 1, 1]] * 3), ("H_image_to_court", [[1, 0, 0], [0, 1, 0], [0, 0, 1]]), ("H_image_to_court", None), ("source_unit", "image_px"), ("target_unit", "court_m")])
def test_invalid_geometry_never_exposes_a_usable_matrix(field, bad):
    item = mapping(); item[field] = bad
    decision = evaluate_homography(item, REF)
    assert not decision.valid and decision.H_court_to_image is None


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "14.5", True])
def test_scalar_and_matrix_numeric_values_fail_closed(bad):
    for field in ("source_pts_seconds", "valid_until_source_pts_seconds", "reproj_err_px"):
        item = mapping(); item[field] = bad
        assert not evaluate_homography(item, REF).valid
    item = mapping(); item["holdout"]["p95_px"] = bad
    assert not evaluate_homography(item, REF).valid
    item = mapping(); item["H_court_to_image"][0][0] = bad
    assert not evaluate_homography(item, REF).valid


def test_stale_future_cut_and_aliases_revoke_ground_geometry():
    item = mapping(); item["source_frame_index"] = 400; item["state_ref"]["source_frame_index"] = 400
    assert evaluate_homography(item, REF).status == "stale"
    item = mapping(); item["source_frame_index"] = 436; item["state_ref"]["source_frame_index"] = 436
    assert "FUTURE_MAPPING_NOT_CAUSAL" in evaluate_homography(item, REF).reason_codes
    item = mapping(); item["state_ref"]["cut_id"] = "cut1"
    assert "CUT_ID_MISMATCH" in evaluate_homography(item, REF).reason_codes
    item = mapping(); item["seg_id"] = "s2"
    assert "SEG_ID_ALIAS_CONFLICT" in evaluate_homography(item, REF).reason_codes


def test_holdout_is_independent_and_coverage_is_not_assumed():
    item = mapping(); item["holdout"]["independent_of_fit_points"] = False
    assert "HOLDOUT_NOT_INDEPENDENT" in evaluate_homography(item, REF).reason_codes
    item = mapping(); item["holdout"]["count"] = 2
    assert not evaluate_homography(item, REF).valid
    assert evaluate_homography(item, REF, config=HomographyGateConfig(minimum_holdout_points=2)).valid


@pytest.mark.parametrize("bad", [True, "435", -1])
def test_frame_ref_requires_integer_decoder_index(bad):
    with pytest.raises(ValueError):
        FrameRef("run", "r1", "s1", bad, 14.5)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "30", True])
def test_config_cannot_disable_geometry_checks_with_nonfinite_thresholds(bad):
    with pytest.raises(ValueError):
        HomographyGateConfig(max_holdout_p95_px=bad)
