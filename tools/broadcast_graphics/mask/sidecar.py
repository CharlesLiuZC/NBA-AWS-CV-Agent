"""Strict reader for frame-bound person-alpha sidecars.

The reader requires an explicit artifact root and rejects absolute/traversing
paths.  A mask is usable for foreground restoration only after byte hash,
source identity, dimensions, coverage, and explicit reviewer status all match.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
from typing import Any, Mapping

import numpy as np
from PIL import Image


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class MaskSidecarError(ValueError):
    pass


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def subject_ref_sha256(subject_ref: str) -> str:
    return hashlib.sha256(subject_ref.encode("utf-8")).hexdigest()


def _finite_number(value: Any) -> float | None:
    """Parse only JSON numeric values; booleans and numeric strings fail closed."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _nonnegative_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _bbox(value: Any, size: tuple[int, int]) -> tuple[int, int, int, int] | None:
    if not isinstance(value, list) or len(value) != 4:
        return None
    coords = [_nonnegative_int(item) for item in value]
    if any(item is None for item in coords):
        return None
    x1, y1, x2, y2 = (int(item) for item in coords)
    width, height = size
    if not (x1 < x2 <= width and y1 < y2 <= height):
        return None
    return x1, y1, x2, y2


def _safe_path(artifact_root: Path, value: Any) -> Path:
    if not isinstance(value, str) or not value:
        raise MaskSidecarError("alpha_path must be a non-empty relative path")
    relative = Path(value)
    # Sidecars must reject Windows escapes even when read by a Linux worker.
    windows = PureWindowsPath(value)
    if (relative.is_absolute() or relative.drive or ".." in relative.parts
            or windows.drive or windows.root or ".." in windows.parts):
        raise MaskSidecarError(f"alpha_path escapes artifact root: {value!r}")
    root = artifact_root.resolve()
    target = (root / relative).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise MaskSidecarError(f"alpha_path escapes artifact root: {value!r}") from exc
    return target


def _validate_review(review: Mapping[str, Any], *, require_approved: bool) -> list[str]:
    issues: list[str] = []
    if not isinstance(review, Mapping):
        return ["INVALID_REVIEW_OBJECT"]
    status = review.get("status")
    if status not in {"approved", "unreviewed", "rejected"}:
        issues.append("INVALID_REVIEW_STATUS")
    if require_approved and status != "approved":
        issues.append("MASK_NOT_APPROVED")
    if status == "approved" and any(not isinstance(review.get(key), str) or not review[key].strip() for key in ("reviewer", "reviewed_at")):
        issues.append("APPROVAL_MISSING_REVIEWER_OR_TIME")
    return issues


def validate_mask_sidecar(
    sidecar: Mapping[str, Any],
    artifact_root: str | Path,
    *,
    expected_source_media_sha256: str | None = None,
    expected_source_frame_sha256: str | None = None,
    expected_source_frame_index: int | None = None,
    expected_source_pts_seconds: float | None = None,
    expected_frame_size: tuple[int, int] | None = None,
    expected_run_id: str | None = None,
    expected_revision: str | None = None,
    expected_seg_id: str | None = None,
    expected_cut_id: str | None = None,
    expected_subject_refs: tuple[str, ...] | list[str] | None = None,
    require_approved: bool = True,
) -> list[str]:
    """Return stable issue codes.  An empty list means the sidecar is usable."""

    issues: list[str] = []
    if not isinstance(sidecar, Mapping):
        return ["SIDECAR_NOT_OBJECT"]
    state_ref = sidecar.get("state_ref")
    if not isinstance(state_ref, Mapping):
        issues.append("INVALID_STATE_REF")
        state_ref = {}
    for key, expected in (("run_id", expected_run_id), ("revision", expected_revision), ("seg_id", expected_seg_id), ("cut_id", expected_cut_id)):
        actual = sidecar.get(key)
        if not isinstance(actual, str) or not actual:
            issues.append(f"INVALID_{key.upper()}")
        if key in state_ref and state_ref[key] != actual:
            issues.append(f"{key.upper()}_ALIAS_CONFLICT")
        if expected is not None and actual != expected:
            issues.append(f"{key.upper()}_MISMATCH")
    if sidecar.get("schema_version") != "nba_mask_sidecar/v1":
        issues.append("SCHEMA_VERSION_MISMATCH")
    if sidecar.get("mode") not in {"manual_corrected", "fully_automatic"}:
        issues.append("INVALID_MODE")
    media_sha = sidecar.get("source_media_sha256")
    frame_sha = sidecar.get("source_frame_sha256")
    if not isinstance(media_sha, str) or not _SHA256.match(media_sha):
        issues.append("INVALID_SOURCE_MEDIA_SHA256")
    if not isinstance(frame_sha, str) or not _SHA256.match(frame_sha):
        issues.append("INVALID_SOURCE_FRAME_SHA256")
    if expected_source_media_sha256 is not None and media_sha != expected_source_media_sha256:
        issues.append("SOURCE_MEDIA_SHA256_MISMATCH")
    if expected_source_frame_sha256 is not None and frame_sha != expected_source_frame_sha256:
        issues.append("SOURCE_FRAME_SHA256_MISMATCH")
    source_frame_index = _nonnegative_int(sidecar.get("source_frame_index"))
    if source_frame_index is None:
        issues.append("INVALID_SOURCE_FRAME_INDEX")
    if expected_source_frame_index is not None and (_nonnegative_int(expected_source_frame_index) is None or source_frame_index != expected_source_frame_index):
        issues.append("SOURCE_FRAME_INDEX_MISMATCH")
    if state_ref.get("source_frame_index") != source_frame_index or _nonnegative_int(state_ref.get("source_frame_index")) is None:
        issues.append("SOURCE_FRAME_INDEX_ALIAS_CONFLICT")
    source_pts_seconds = _finite_number(sidecar.get("source_pts_seconds"))
    if source_pts_seconds is None:
        issues.append("INVALID_SOURCE_PTS")
    if expected_source_pts_seconds is not None:
        expected_pts = _finite_number(expected_source_pts_seconds)
        if expected_pts is None or source_pts_seconds is None or abs(source_pts_seconds - expected_pts) > 1e-6:
            issues.append("SOURCE_PTS_MISMATCH")
    state_pts = _finite_number(state_ref.get("source_pts_seconds"))
    if source_pts_seconds is None or state_pts is None or abs(source_pts_seconds - state_pts) > 1e-6:
        issues.append("SOURCE_PTS_ALIAS_CONFLICT")
    frame_size = sidecar.get("frame_size") or {}
    if not isinstance(frame_size, Mapping):
        frame_size = {}
    width = _nonnegative_int(frame_size.get("width"))
    height = _nonnegative_int(frame_size.get("height"))
    if width is None or height is None or width == 0 or height == 0:
        size = (0, 0)
        issues.append("INVALID_FRAME_SIZE")
    else:
        size = (width, height)
    if expected_frame_size is not None and size != expected_frame_size:
        issues.append("FRAME_SIZE_MISMATCH")

    subjects = sidecar.get("subjects")
    if not isinstance(subjects, list):
        issues.append("SUBJECTS_NOT_LIST")
        subjects = []
    subject_refs: set[str] = set()
    subjects_by_ref: dict[str, Mapping[str, Any]] = {}
    for subject in subjects:
        if not isinstance(subject, Mapping) or not isinstance(subject.get("subject_ref"), str) or not subject["subject_ref"]:
            issues.append("INVALID_SUBJECT")
            continue
        subject_ref = str(subject["subject_ref"])
        if subject_ref in subject_refs:
            issues.append("DUPLICATE_SUBJECT_REF")
        subject_refs.add(subject_ref)
        subjects_by_ref[subject_ref] = subject
        state = subject.get("identity_state")
        if state not in {"confirmed", "unknown", "conflict", "unconfirmed"}:
            issues.append("INVALID_SUBJECT_IDENTITY_STATE")
        if state != "confirmed" and subject.get("display_label") is not None:
            issues.append("UNCONFIRMED_SUBJECT_HAS_DISPLAY_LABEL")
        if subject.get("airborne") is True and subject.get("footpoint_px") is not None:
            issues.append("AIRBORNE_SUBJECT_HAS_FLOOR_FOOTPOINT")
        if subject.get("airborne") not in (True, False, None) or (subject.get("airborne") is not None and not isinstance(subject["airborne"], bool)):
            issues.append("INVALID_AIRBORNE_FLAG")
        ground = subject.get("ground_contact_state", "unknown")
        if ground not in {"grounded", "airborne", "unknown", "not_visible"}:
            issues.append("INVALID_GROUND_CONTACT_STATE")
        if "continuity_ok" in subject and not isinstance(subject["continuity_ok"], bool):
            issues.append("INVALID_CONTINUITY_FLAG")
        if ground == "grounded" and subject.get("footpoint_px") is None:
            issues.append("GROUNDED_SUBJECT_MISSING_FOOTPOINT")
        if subject.get("airborne") is True and ground == "grounded":
            issues.append("CONTRADICTORY_GROUND_CONTACT")
        footpoint = subject.get("footpoint_px")
        if footpoint is not None:
            if (
                not isinstance(footpoint, list)
                or len(footpoint) != 2
                or any(_finite_number(value) is None for value in footpoint)
            ):
                issues.append("INVALID_SUBJECT_FOOTPOINT")
            elif not (0 <= footpoint[0] < size[0] and 0 <= footpoint[1] < size[1]):
                issues.append("SUBJECT_FOOTPOINT_OUT_OF_FRAME")
        if ground == "airborne" and footpoint is not None:
            issues.append("AIRBORNE_SUBJECT_HAS_FLOOR_FOOTPOINT")
    if expected_subject_refs is not None and subject_refs != set(expected_subject_refs):
        issues.append("SUBJECT_SET_MISMATCH")

    masks = sidecar.get("masks")
    if not isinstance(masks, list):
        issues.append("MASKS_NOT_LIST")
        masks = []
    seen_mask_subjects: set[str] = set()
    root = Path(artifact_root)
    for entry in masks:
        if not isinstance(entry, Mapping):
            issues.append("INVALID_MASK_ENTRY")
            continue
        subject_ref = entry.get("subject_ref")
        if not isinstance(subject_ref, str) or subject_ref not in subject_refs:
            issues.append("MASK_SUBJECT_NOT_DECLARED")
        elif subject_ref in seen_mask_subjects:
            issues.append("DUPLICATE_MASK_SUBJECT")
        else:
            seen_mask_subjects.add(subject_ref)
        if entry.get("subject_ref_sha256") != subject_ref_sha256(str(subject_ref)):
            issues.append("SUBJECT_REF_HASH_MISMATCH")
        subject = subjects_by_ref.get(str(subject_ref))
        if subject is not None:
            for key in ("ground_contact_state", "continuity_ok"):
                if key in entry and key in subject and entry[key] != subject[key]:
                    issues.append(f"MASK_{key.upper()}_ALIAS_CONFLICT")
        if entry.get("source_frame_sha256") != frame_sha:
            issues.append("MASK_SOURCE_FRAME_HASH_MISMATCH")
        entry_frame_index = _nonnegative_int(entry.get("source_frame_index"))
        if entry_frame_index is None:
            issues.append("INVALID_MASK_SOURCE_FRAME_INDEX")
        if entry_frame_index != source_frame_index:
            issues.append("MASK_SOURCE_FRAME_INDEX_MISMATCH")
        entry_pts = _finite_number(entry.get("source_pts_seconds"))
        if entry_pts is None:
            issues.append("INVALID_MASK_SOURCE_PTS")
        if entry_pts is None or source_pts_seconds is None or abs(entry_pts - source_pts_seconds) > 1e-6:
            issues.append("MASK_SOURCE_PTS_MISMATCH")
        if entry.get("role") not in {"foreground_subject", "occluder"}:
            issues.append("INVALID_MASK_ROLE")
        if "edge_antialias_required" in entry and not isinstance(entry["edge_antialias_required"], bool):
            issues.append("INVALID_ANTIALIAS_FLAG")
        declared_bbox = _bbox(entry.get("bbox_xyxy"), size)
        if declared_bbox is None:
            issues.append("INVALID_ALPHA_BBOX")
        issues.extend(_validate_review(entry.get("review") or {}, require_approved=require_approved))
        try:
            path = _safe_path(root, entry.get("alpha_path"))
        except MaskSidecarError:
            issues.append("ALPHA_PATH_INVALID")
            continue
        if not path.is_file():
            issues.append("ALPHA_FILE_MISSING")
            continue
        expected_sha = entry.get("sha256")
        if not isinstance(expected_sha, str) or not _SHA256.match(expected_sha):
            issues.append("INVALID_ALPHA_SHA256")
        elif sha256_file(path) != expected_sha:
            issues.append("ALPHA_SHA256_MISMATCH")
        try:
            with Image.open(path) as image:
                if image.mode != "L":
                    issues.append("ALPHA_NOT_8BIT_SINGLE_CHANNEL")
                if image.size != size:
                    issues.append("ALPHA_SIZE_MISMATCH")
                alpha = np.asarray(image.convert("L"), dtype=np.uint8)
        except (OSError, ValueError):
            issues.append("ALPHA_DECODE_FAILED")
            continue
        coverage = float(np.count_nonzero(alpha)) / float(alpha.size)
        declared_coverage = _finite_number(entry.get("coverage_ratio"))
        if declared_coverage is None:
            issues.append("INVALID_ALPHA_COVERAGE")
        elif abs(coverage - declared_coverage) > 1e-6:
            issues.append("ALPHA_COVERAGE_MISMATCH")
        if coverage <= 0.0 or coverage >= 0.25:
            issues.append("ALPHA_COVERAGE_OUT_OF_RANGE")
        nonzero_y, nonzero_x = np.nonzero(alpha)
        actual_bbox = (
            int(nonzero_x.min()),
            int(nonzero_y.min()),
            int(nonzero_x.max()) + 1,
            int(nonzero_y.max()) + 1,
        ) if nonzero_x.size else None
        if declared_bbox is not None and actual_bbox != declared_bbox:
            issues.append("ALPHA_BBOX_MISMATCH")
        if bool(entry.get("edge_antialias_required", True)) and not np.any((alpha > 0) & (alpha < 255)):
            issues.append("ALPHA_EDGE_NOT_ANTIALIASED")
    return issues


def load_approved_masks(
    sidecar_path: str | Path,
    artifact_root: str | Path,
    **expected: Any,
) -> tuple[dict[str, Any], list[np.ndarray]]:
    """Load masks in manifest order after all fail-closed checks pass."""

    path = Path(sidecar_path).resolve()
    try:
        path.relative_to(Path(artifact_root).resolve())
    except ValueError as exc:
        raise MaskSidecarError("SIDECAR_PATH_OUTSIDE_ARTIFACT_ROOT") from exc
    sidecar = json.loads(path.read_text(encoding="utf-8"))
    issues = validate_mask_sidecar(
        sidecar,
        artifact_root,
        require_approved=True,
        **expected,
    )
    if issues:
        raise MaskSidecarError(",".join(sorted(set(issues))))
    arrays: list[np.ndarray] = []
    root = Path(artifact_root)
    for entry in sidecar["masks"]:
        with Image.open(_safe_path(root, entry["alpha_path"])) as image:
            arrays.append(np.asarray(image.convert("L"), dtype=np.uint8).copy())
    return sidecar, arrays
