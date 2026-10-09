"""Validation gate for court-plane to source-image homographies."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Mapping, Sequence

import numpy as np


MappingStatus = Literal["valid", "invalid", "stale"]


@dataclass(frozen=True)
class FrameRef:
    run_id: str
    revision: str
    seg_id: str
    source_frame_index: int
    source_pts_seconds: float
    cut_id: str | None = None

    def __post_init__(self) -> None:
        if not all(isinstance(value, str) and value for value in (self.run_id, self.revision, self.seg_id)):
            raise ValueError("run_id, revision, and seg_id must be non-empty strings")
        if isinstance(self.source_frame_index, bool) or not isinstance(self.source_frame_index, int) or self.source_frame_index < 0:
            raise ValueError("source_frame_index must be a nonnegative integer")
        if _float_or_none(self.source_pts_seconds) is None:
            raise ValueError("source_pts_seconds must be a finite JSON number")
        if self.cut_id is not None and (not isinstance(self.cut_id, str) or not self.cut_id):
            raise ValueError("cut_id must be a non-empty string when provided")


@dataclass(frozen=True)
class HomographyGateConfig:
    max_condition_number: float = 1.0e10
    inverse_tolerance: float = 1.0e-6
    max_mapping_age_frames: int = 15
    max_reprojection_error_px: float = 15.0
    max_holdout_p95_px: float = 30.0
    minimum_holdout_points: int = 4
    require_independent_holdout: bool = True
    denominator_epsilon: float = 1.0e-9

    def __post_init__(self) -> None:
        for name in ("max_condition_number", "inverse_tolerance", "max_reprojection_error_px", "max_holdout_p95_px", "denominator_epsilon"):
            value = getattr(self, name)
            if _float_or_none(value) is None or value <= 0:
                raise ValueError(f"{name} must be a positive finite JSON number")
        for name in ("max_mapping_age_frames", "minimum_holdout_points"):
            if _nonnegative_int(getattr(self, name)) is None:
                raise ValueError(f"{name} must be a nonnegative integer")
        if not isinstance(self.require_independent_holdout, bool):
            raise ValueError("require_independent_holdout must be boolean")


@dataclass(frozen=True)
class HomographyDecision:
    status: MappingStatus
    reason_codes: tuple[str, ...]
    H_court_to_image: tuple[tuple[float, float, float], ...] | None
    H_image_to_court: tuple[tuple[float, float, float], ...] | None
    condition_number: float | None
    mapping_age_frames: int | None

    @property
    def valid(self) -> bool:
        return self.status == "valid"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _matrix3(value: Any) -> np.ndarray | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3 or any(not isinstance(row, (list, tuple)) or len(row) != 3 or any(_float_or_none(item) is None for item in row) for row in value):
        return None
    try:
        matrix = np.asarray(value, dtype=np.float64)
    except (TypeError, ValueError):
        return None
    if matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
        return None
    norm = float(np.linalg.norm(matrix))
    if norm <= 0.0 or not np.isfinite(norm):
        return None
    return matrix / norm


def _tuple_matrix(matrix: np.ndarray) -> tuple[tuple[float, float, float], ...]:
    return tuple(tuple(float(value) for value in row) for row in matrix)


def _float_or_none(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if np.isfinite(result) else None


def _nonnegative_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def evaluate_homography(
    mapping: Mapping[str, Any],
    requested: FrameRef,
    *,
    config: HomographyGateConfig | None = None,
) -> HomographyDecision:
    """Validate identity, direction, freshness, holdout, and invertibility."""

    cfg = config or HomographyGateConfig()
    reasons: list[str] = []
    declared_status = mapping.get("status")
    if declared_status not in {"valid", "invalid", "stale"}:
        reasons.append("INVALID_DECLARED_STATUS")
    elif declared_status != "valid":
        reasons.append(f"UPSTREAM_{str(declared_status).upper()}")

    state_ref = mapping.get("state_ref") or {}
    if not isinstance(state_ref, Mapping):
        state_ref = {}
        reasons.append("INVALID_STATE_REF")
    for field, expected in (
        ("run_id", requested.run_id),
        ("revision", requested.revision),
        ("seg_id", requested.seg_id),
    ):
        actual = state_ref.get(field, mapping.get(field))
        if actual != expected:
            reasons.append(f"{field.upper()}_MISMATCH")
        if field in state_ref and field in mapping and state_ref[field] != mapping[field]:
            reasons.append(f"{field.upper()}_ALIAS_CONFLICT")

    if requested.cut_id is not None:
        actual_cut = state_ref.get("cut_id", mapping.get("cut_id"))
        if actual_cut != requested.cut_id:
            reasons.append("CUT_ID_MISMATCH")
    if "cut_id" in state_ref and "cut_id" in mapping and state_ref["cut_id"] != mapping["cut_id"]:
        reasons.append("CUT_ID_ALIAS_CONFLICT")

    map_frame_raw = mapping.get("source_frame_index", state_ref.get("source_frame_index"))
    map_frame = _nonnegative_int(map_frame_raw)
    if map_frame is None:
        reasons.append("SOURCE_FRAME_INDEX_MISSING")
    state_frame = state_ref.get("source_frame_index")
    if "source_frame_index" in mapping and state_frame is not None and mapping["source_frame_index"] != state_frame:
        reasons.append("SOURCE_FRAME_INDEX_ALIAS_CONFLICT")
    age = None if map_frame is None else requested.source_frame_index - map_frame
    if age is not None:
        if age < 0:
            reasons.append("FUTURE_MAPPING_NOT_CAUSAL")
        elif age > cfg.max_mapping_age_frames:
            reasons.append("MAPPING_TOO_OLD")

    source_pts_raw = mapping.get("source_pts_seconds", state_ref.get("source_pts_seconds"))
    source_pts = _float_or_none(source_pts_raw)
    if source_pts is None:
        reasons.append("SOURCE_PTS_MISSING")
    elif source_pts > requested.source_pts_seconds + 1e-6:
        reasons.append("FUTURE_MAPPING_NOT_CAUSAL")
    elif map_frame == requested.source_frame_index and abs(source_pts - requested.source_pts_seconds) > 1e-6:
        reasons.append("SOURCE_PTS_MISMATCH")
    state_pts = _float_or_none(state_ref.get("source_pts_seconds"))
    top_pts = _float_or_none(mapping.get("source_pts_seconds"))
    if "source_pts_seconds" in mapping and "source_pts_seconds" in state_ref:
        if top_pts is None or state_pts is None or abs(top_pts - state_pts) > 1e-9:
            reasons.append("SOURCE_PTS_ALIAS_CONFLICT")

    valid_from = _float_or_none(mapping.get("valid_from_source_pts_seconds"))
    valid_until = _float_or_none(mapping.get("valid_until_source_pts_seconds"))
    if valid_from is None or valid_until is None or valid_until < valid_from:
        reasons.append("INVALID_VALIDITY_INTERVAL")
    elif not (valid_from - 1e-9 <= requested.source_pts_seconds <= valid_until + 1e-9):
        reasons.append("OUTSIDE_VALIDITY_INTERVAL")

    if mapping.get("source_unit") not in {"court_ft", "court_m"}:
        reasons.append("SOURCE_UNIT_NOT_COURT_PLANE")
    if mapping.get("target_unit") != "image_px":
        reasons.append("TARGET_UNIT_NOT_IMAGE_PX")

    matrix = _matrix3(mapping.get("H_court_to_image"))
    inverse: np.ndarray | None = None
    condition: float | None = None
    if matrix is None:
        reasons.append("H_MISSING_OR_NONFINITE")
    else:
        rank = int(np.linalg.matrix_rank(matrix))
        if rank < 3:
            reasons.append("H_DEGENERATE_RANK")
        else:
            condition = float(np.linalg.cond(matrix))
            if not np.isfinite(condition) or condition > cfg.max_condition_number:
                reasons.append("H_ILL_CONDITIONED")
            try:
                inverse = np.linalg.inv(matrix)
            except np.linalg.LinAlgError:
                inverse = None
                reasons.append("H_NOT_INVERTIBLE")
            if inverse is not None:
                identity = matrix @ inverse
                identity /= identity[2, 2]
                if not np.allclose(identity, np.eye(3), atol=cfg.inverse_tolerance, rtol=0.0):
                    reasons.append("H_INVERSE_CHECK_FAILED")
                declared_inverse_raw = mapping.get("H_image_to_court")
                if declared_inverse_raw is None:
                    reasons.append("H_INVERSE_MISSING_OR_NONFINITE")
                else:
                    declared_inverse = _matrix3(declared_inverse_raw)
                    if declared_inverse is None:
                        reasons.append("H_INVERSE_MISSING_OR_NONFINITE")
                    else:
                        declared_identity = matrix @ declared_inverse
                        denominator = float(declared_identity[2, 2])
                        if (
                            not np.isfinite(denominator)
                            or abs(denominator) <= cfg.denominator_epsilon
                            or not np.allclose(
                                declared_identity / denominator,
                                np.eye(3),
                                atol=cfg.inverse_tolerance,
                                rtol=0.0,
                            )
                        ):
                            reasons.append("DECLARED_H_INVERSE_MISMATCH")

    reprojection = _float_or_none(mapping.get("reproj_err_px"))
    if reprojection is None:
        reasons.append("REPROJECTION_ERROR_MISSING")
    elif reprojection < 0.0 or reprojection > cfg.max_reprojection_error_px:
        reasons.append("REPROJECTION_ERROR_TOO_HIGH")

    holdout = mapping.get("holdout") or {}
    if not isinstance(holdout, Mapping):
        holdout = {}
        reasons.append("INVALID_HOLDOUT_OBJECT")
    holdout_count = _nonnegative_int(holdout.get("count", 0))
    if holdout_count is None:
        holdout_count = 0
        reasons.append("INVALID_HOLDOUT_COUNT")
    holdout_p95 = _float_or_none(holdout.get("p95_px"))
    if holdout_count < cfg.minimum_holdout_points:
        reasons.append("HOLDOUT_COVERAGE_TOO_LOW")
    if holdout_p95 is None:
        reasons.append("HOLDOUT_ERROR_MISSING")
    elif holdout_p95 < 0.0 or holdout_p95 > cfg.max_holdout_p95_px:
        reasons.append("HOLDOUT_ERROR_TOO_HIGH")
    if cfg.require_independent_holdout and holdout.get("independent_of_fit_points") is not True:
        reasons.append("HOLDOUT_NOT_INDEPENDENT")

    if reasons:
        stale_reasons = {"MAPPING_TOO_OLD", "OUTSIDE_VALIDITY_INTERVAL"}
        status: MappingStatus = "stale" if set(reasons).issubset(stale_reasons) else "invalid"
        return HomographyDecision(status, tuple(reasons), None, None, condition, age)
    assert matrix is not None and inverse is not None
    return HomographyDecision(
        "valid",
        (),
        _tuple_matrix(matrix),
        _tuple_matrix(inverse),
        condition,
        age,
    )


def project_court_point(
    decision: HomographyDecision,
    court_xy: Sequence[float],
    *,
    ground_contact: Literal["confirmed", "unknown", "airborne", "not_visible"],
    config: HomographyGateConfig | None = None,
) -> tuple[float, float] | None:
    """Project a verified floor point; ankle or airborne proxies are rejected."""

    if not decision.valid or decision.H_court_to_image is None:
        return None
    if ground_contact != "confirmed":
        return None
    if len(court_xy) != 2 or any(_float_or_none(value) is None for value in court_xy):
        return None
    cfg = config or HomographyGateConfig()
    matrix = np.asarray(decision.H_court_to_image, dtype=np.float64)
    point = matrix @ np.asarray([float(court_xy[0]), float(court_xy[1]), 1.0])
    if not np.all(np.isfinite(point)) or abs(float(point[2])) <= cfg.denominator_epsilon:
        return None
    x, y = float(point[0] / point[2]), float(point[1] / point[2])
    return (x, y) if np.isfinite(x) and np.isfinite(y) else None
