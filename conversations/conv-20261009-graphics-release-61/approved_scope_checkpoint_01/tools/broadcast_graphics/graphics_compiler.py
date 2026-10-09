"""Compile frozen VisualSpec semantics into renderer-ready GraphicsSpec v2.

This module is a consumer.  It never invents a claim, identity, coordinate, or
caption and it never reads raw tracks/events.  Suppressed content is recorded in
``skipped`` rather than emitted as an approximately-correct visible layer.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .contracts import (
    ALLOWED_STYLE_PRESETS,
    ALLOWED_DIRECTED_RELATIONS,
    CAMERA_SCHEMA,
    GRAPHICS_SCHEMA,
    IDENTITY_SCHEMA,
    GraphicsSpecValidationError,
    canonical_sha256,
    graphics_spec_sha256,
    validate_graphics_spec,
)


_EPS = 1e-6
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_GENERIC_LABELS = frozenset(
    {"持球人", "接应点", "防守人", "弱侧球员", "进攻球员", "防守球员", "球员", "handler", "receiver", "defender", "player"}
)
_METRIC_TEXT = re.compile(r"(?:xfg|gravity|leverage|概率|命中率|\d)", re.I)
_UNTRUSTED_KEYS = frozenset(
    {"agent_coordinates", "model_coordinates", "free_coordinates", "javascript", "script", "css", "font_path", "asset_path"}
)


def _error(code: str, path: str, message: str) -> None:
    raise GraphicsSpecValidationError(code, path, message)


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _error("TYPE", path, "must be an object")
    return value


def _finite(value: Any, path: str, *, non_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        _error("FINITE_NUMBER", path, "must be a finite number")
    number = float(value)
    if non_negative and number < 0:
        _error("RANGE", path, "must be >= 0")
    return number


def _integer(value: Any, path: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _error("INTEGER", path, "must be an integer")
    if (positive and value <= 0) or (not positive and value < 0):
        _error("RANGE", path, "is outside the allowed range")
    return value


def _identifier(value: Any, path: str) -> str:
    if not isinstance(value, (str, int)) or isinstance(value, bool) or not str(value).strip():
        _error("IDENTIFIER", path, "must be a non-empty identifier")
    text = str(value).strip()
    if len(text) > 180 or any(ch in text for ch in "\\\n\r\t\x00") or text in {".", ".."}:
        _error("UNSAFE_IDENTIFIER", path, "contains unsupported characters")
    return text


def _sha(value: Any, path: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        _error("SHA256", path, "must be a lowercase 64-character SHA-256")
    return value


def _point(value: Any, path: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        _error("POINT", path, "must contain exactly two coordinates")
    return [round(_finite(value[0], f"{path}[0]"), 4), round(_finite(value[1], f"{path}[1]"), 4)]


def _points(value: Any, path: str, minimum: int = 2) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < minimum:
        _error("POINT_COUNT", path, f"must contain at least {minimum} points")
    return [_point(point, f"{path}[{index}]") for index, point in enumerate(value)]


def _same(actual: Any, expected: Any, path: str) -> None:
    if actual != expected:
        _error("BINDING_MISMATCH", path, f"must equal {expected!r}, got {actual!r}")


def _pts(mapping: Mapping[str, Any], path: str, *, allow_source_t: bool) -> float:
    primary = mapping.get("source_pts_seconds")
    alias = mapping.get("source_pts")
    pts_alias = mapping.get("pts")
    source_t = mapping.get("source_t_s") if allow_source_t else None
    present = [("source_pts_seconds", primary), ("source_pts", alias), ("pts", pts_alias)]
    if allow_source_t:
        present.append(("source_t_s", source_t))
    values = [(name, _finite(value, f"{path}.{name}", non_negative=True)) for name, value in present if value is not None]
    if not values:
        _error("PTS_REQUIRED", path, "source PTS seconds are required")
    first = values[0][1]
    for name, value in values[1:]:
        if abs(value - first) > _EPS:
            _error("PTS_ALIAS_CONFLICT", f"{path}.{name}", "PTS aliases disagree")
    return first


def _state_binding(
    frame_state: Mapping[str, Any], source_ref: Mapping[str, Any] | None
) -> tuple[dict[str, Any], bool]:
    ref = _mapping(frame_state.get("state_ref"), "frame_state.state_ref")
    local = bool(source_ref and source_ref.get("publication_status") == "LOCAL_VALIDATION")
    run_id = ref.get("run_id") or frame_state.get("run_id") or (source_ref or {}).get("run_id")
    revision = ref.get("revision") or frame_state.get("revision") or (source_ref or {}).get("revision")
    if not run_id or not revision:
        _error("STATE_BINDING_REQUIRED", "frame_state.state_ref", "run_id and revision are required")
    seg_id = ref.get("seg_id")
    if seg_id is None and source_ref:
        seg_id = source_ref.get("seg_id")
    frame_index = ref.get("source_frame_index")
    if frame_index is None and source_ref:
        frame_index = source_ref.get("source_frame_index")
    state_pts = _pts(ref, "frame_state.state_ref", allow_source_t=True)
    # Legacy native states store source_t_s rounded to milliseconds and pts=None.
    # A local exact-frame media binding supplies decoder PTS without rewriting
    # the sole-writer state. Explicit native PTS and production remain strict.
    if local and all(ref.get(key) is None for key in ("source_pts_seconds", "source_pts", "pts")):
        exact_source = source_ref or {}
        if any(exact_source.get(key) is not None for key in ("source_pts_seconds", "source_pts", "pts")):
            exact_pts = _pts(exact_source, "source_ref", allow_source_t=False)
            if (
                exact_source.get("source_frame_index") == frame_index
                and round(exact_pts, 3) == state_pts
                and abs(exact_pts - state_pts) <= 0.0005
            ):
                if abs(exact_pts - state_pts) > _EPS:
                    bridge = _mapping(exact_source.get("timestamp_bridge"), "source_ref.timestamp_bridge")
                    _same(bridge.get("method"), "ffprobe_exact_frame", "source_ref.timestamp_bridge.method")
                    _same(bridge.get("source_frame_index"), frame_index, "source_ref.timestamp_bridge.source_frame_index")
                    _same(_finite(bridge.get("original_source_t_s"), "source_ref.timestamp_bridge.original_source_t_s"), state_pts, "source_ref.timestamp_bridge.original_source_t_s")
                    _same(_finite(bridge.get("exact_source_pts_seconds"), "source_ref.timestamp_bridge.exact_source_pts_seconds"), exact_pts, "source_ref.timestamp_bridge.exact_source_pts_seconds")
                    error = _finite(bridge.get("error_seconds"), "source_ref.timestamp_bridge.error_seconds")
                    if abs(error - (exact_pts - state_pts)) > 1e-12:
                        _error("TIMESTAMP_BRIDGE_ERROR", "source_ref.timestamp_bridge.error_seconds", "must equal exact PTS minus original source time")
                    media_sha = exact_source.get("source_sha256") or exact_source.get("video_sha256")
                    _same(_sha(bridge.get("source_media_sha256"), "source_ref.timestamp_bridge.source_media_sha256"), media_sha, "source_ref.timestamp_bridge.source_media_sha256")
                    _sha(bridge.get("evidence_sha256"), "source_ref.timestamp_bridge.evidence_sha256")
                    evidence = bridge.get("evidence_ref")
                    if not isinstance(evidence, str) or not evidence or len(evidence) > 2048 or any(char in evidence for char in "\n\r\t\x00") or not evidence.endswith(f"#/frames/source_frame_index={frame_index}"):
                        _error("TIMESTAMP_BRIDGE_EVIDENCE", "source_ref.timestamp_bridge.evidence_ref", "must point to the exact ffprobe frame")
                state_pts = exact_pts
    binding = {
        "run_id": _identifier(run_id, "frame_state.state_ref.run_id"),
        "revision": _identifier(revision, "frame_state.state_ref.revision"),
        "seg_id": _identifier(seg_id, "frame_state.state_ref.seg_id"),
        "source_frame_index": _integer(frame_index, "frame_state.state_ref.source_frame_index"),
        "source_pts_seconds": state_pts,
        "builder_version": _identifier(ref.get("builder_version"), "frame_state.state_ref.builder_version"),
    }
    cut_id = ref.get("cut_id") or frame_state.get("cut_id") or (source_ref or {}).get("cut_id")
    if cut_id is not None:
        binding["cut_id"] = _identifier(cut_id, "frame_state.state_ref.cut_id")
    return binding, local


def _validate_source_ref(source_ref: Any, state_ref: Mapping[str, Any]) -> dict[str, Any]:
    source = _mapping(source_ref, "source_ref")
    run_id = _identifier(source.get("run_id"), "source_ref.run_id")
    revision = _identifier(source.get("revision"), "source_ref.revision")
    seg_id = _identifier(source.get("seg_id"), "source_ref.seg_id")
    frame_index = _integer(source.get("source_frame_index"), "source_ref.source_frame_index")
    pts = _pts(source, "source_ref", allow_source_t=True)
    _same(run_id, state_ref["run_id"], "source_ref.run_id")
    _same(revision, state_ref["revision"], "source_ref.revision")
    _same(seg_id, state_ref["seg_id"], "source_ref.seg_id")
    _same(frame_index, state_ref["source_frame_index"], "source_ref.source_frame_index")
    if abs(pts - state_ref["source_pts_seconds"]) > _EPS:
        _error("BINDING_MISMATCH", "source_ref.source_pts_seconds", "must equal FrameState PTS")
    media_id = _identifier(source.get("media_id") or source.get("source_media_id"), "source_ref.media_id")
    source_sha = _sha(source.get("source_sha256") or source.get("video_sha256"), "source_ref.source_sha256")
    result = {
        "media_id": media_id,
        "source_sha256": source_sha,
        "seg_id": seg_id,
        "source_frame_index": frame_index,
        "source_pts_seconds": pts,
    }
    if source.get("timebase") is not None:
        result["timebase"] = _identifier(source.get("timebase"), "source_ref.timebase")
    return result


def _frame_dimensions(
    frame_state: Mapping[str, Any], camera: Mapping[str, Any], source_ref: Mapping[str, Any]
) -> tuple[int, int]:
    choices = []
    for owner, value in (
        ("frame_state.frame", frame_state.get("frame")),
        ("camera_mapping.frame", camera.get("frame")),
        ("source_ref.frame", source_ref.get("frame")),
    ):
        if isinstance(value, Mapping):
            width = value.get("width_px", value.get("width"))
            height = value.get("height_px", value.get("height"))
            if width is not None or height is not None:
                choices.append((owner, _integer(width, f"{owner}.width_px", positive=True), _integer(height, f"{owner}.height_px", positive=True)))
    if not choices:
        _error("FRAME_SIZE_REQUIRED", "frame", "width_px and height_px are required")
    width, height = choices[0][1], choices[0][2]
    for owner, other_width, other_height in choices[1:]:
        if (other_width, other_height) != (width, height):
            _error("FRAME_SIZE_MISMATCH", owner, f"must equal {width}x{height}")
    return width, height


def _matrix3(value: Any, path: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) != 3 or any(not isinstance(row, list) or len(row) != 3 for row in value):
        _error("HOMOGRAPHY", path, "must be a finite 3x3 matrix")
    return [[_finite(cell, f"{path}[{r}][{c}]") for c, cell in enumerate(row)] for r, row in enumerate(value)]


def _validate_camera(
    camera_mapping: Any,
    state_ref: Mapping[str, Any],
    frame_size: tuple[int, int] | None = None,
) -> tuple[dict[str, Any], list[list[float]] | None, str]:
    camera = _mapping(camera_mapping, "camera_mapping")
    _same(camera.get("schema_version"), CAMERA_SCHEMA, "camera_mapping.schema_version")
    for key in ("run_id", "revision"):
        _same(camera.get(key), state_ref[key], f"camera_mapping.{key}")
    camera_ref = _mapping(camera.get("state_ref"), "camera_mapping.state_ref")
    for key in ("run_id", "revision"):
        _same(camera_ref.get(key), state_ref[key], f"camera_mapping.state_ref.{key}")
    _same(_identifier(camera_ref.get("seg_id"), "camera_mapping.state_ref.seg_id"), state_ref["seg_id"], "camera_mapping.state_ref.seg_id")
    _same(_integer(camera_ref.get("source_frame_index"), "camera_mapping.state_ref.source_frame_index"), state_ref["source_frame_index"], "camera_mapping.state_ref.source_frame_index")
    camera_pts = _pts(camera_ref, "camera_mapping.state_ref", allow_source_t=False)
    if abs(camera_pts - state_ref["source_pts_seconds"]) > _EPS:
        _error("BINDING_MISMATCH", "camera_mapping.state_ref.source_pts_seconds", "must equal FrameState PTS")
    _same(_integer(camera.get("source_frame_index"), "camera_mapping.source_frame_index"), state_ref["source_frame_index"], "camera_mapping.source_frame_index")
    direct_pts = _pts(camera, "camera_mapping", allow_source_t=False)
    if abs(direct_pts - state_ref["source_pts_seconds"]) > _EPS:
        _error("BINDING_MISMATCH", "camera_mapping.source_pts_seconds", "must equal FrameState PTS")
    if state_ref.get("cut_id") is not None:
        _same(camera.get("cut_id"), state_ref.get("cut_id"), "camera_mapping.cut_id")
    status = camera.get("status")
    if status not in {"valid", "invalid", "stale"}:
        _error("CAMERA_STATUS", "camera_mapping.status", "must be valid, invalid, or stale")
    start = _finite(camera.get("valid_from_source_pts_seconds"), "camera_mapping.valid_from_source_pts_seconds", non_negative=True)
    end = _finite(camera.get("valid_until_source_pts_seconds"), "camera_mapping.valid_until_source_pts_seconds", non_negative=True)
    if start > end:
        _error("CAMERA_INTERVAL", "camera_mapping", "valid interval is reversed")
    if not start - _EPS <= state_ref["source_pts_seconds"] <= end + _EPS:
        status = "stale"
    source_unit = camera.get("source_unit")
    if source_unit not in {"court_ft", "court_m"}:
        _error("CAMERA_UNIT", "camera_mapping.source_unit", "must be court_ft or court_m")
    _same(camera.get("target_unit"), "image_px", "camera_mapping.target_unit")
    _identifier(camera.get("provenance_mode"), "camera_mapping.provenance_mode")
    _identifier(camera.get("temporal_mode"), "camera_mapping.temporal_mode")
    matrix = camera.get("H_court_to_image")
    if status == "valid":
        matrix = _matrix3(matrix, "camera_mapping.H_court_to_image")
    elif matrix is not None:
        _error("CAMERA_INVALID_HAS_H", "camera_mapping.H_court_to_image", "invalid/stale camera must carry H=null")
    sanitized = {
        "schema_version": CAMERA_SCHEMA,
        "run_id": state_ref["run_id"],
        "revision": state_ref["revision"],
        "state_ref": dict(state_ref),
        "status": status,
        "cut_id": camera.get("cut_id"),
        "source_frame_index": state_ref["source_frame_index"],
        "source_pts_seconds": state_ref["source_pts_seconds"],
        "frame": {"width_px": frame_size[0], "height_px": frame_size[1]} if frame_size else None,
        "valid_from_source_pts_seconds": start,
        "valid_until_source_pts_seconds": end,
        "source_unit": source_unit,
        "target_unit": "image_px",
        "provenance_mode": camera.get("provenance_mode"),
        "temporal_mode": camera.get("temporal_mode"),
        "content_sha256": canonical_sha256(camera),
    }
    return sanitized, matrix, source_unit


def _project(point: Sequence[float], matrix: Sequence[Sequence[float]], path: str) -> list[float]:
    x, y = _point(point, path)
    qx = matrix[0][0] * x + matrix[0][1] * y + matrix[0][2]
    qy = matrix[1][0] * x + matrix[1][1] * y + matrix[1][2]
    qw = matrix[2][0] * x + matrix[2][1] * y + matrix[2][2]
    if not math.isfinite(qw) or abs(qw) < 1e-9:
        _error("PROJECTION", path, "projects to infinity")
    result = [qx / qw, qy / qw]
    if not all(math.isfinite(value) for value in result):
        _error("PROJECTION", path, "produced a non-finite point")
    return [round(result[0], 4), round(result[1], 4)]


def _inverse3(matrix: Sequence[Sequence[float]], path: str) -> list[list[float]]:
    a, b, c = matrix[0]
    d, e, f = matrix[1]
    g, h, i = matrix[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if not math.isfinite(det) or abs(det) < 1e-12:
        _error("HOMOGRAPHY_SINGULAR", path, "cannot resolve an image point onto the court")
    return [
        [(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
        [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
        [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det],
    ]


def _circle(center: Sequence[float], radius: float, matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    points = []
    # Preserve the projected conic rather than handing the renderer a coarse
    # polygon.  Ninety-six samples is deterministic and comfortably above the
    # broadcast baseline of 64 samples.
    for index in range(96):
        angle = (2.0 * math.pi * index) / 96.0
        court = [center[0] + radius * math.cos(angle), center[1] + radius * math.sin(angle)]
        points.append(_project(court, matrix, "ground_circle"))
    return points


def _ribbon(points: list[list[float]], half_width: float) -> list[list[float]]:
    if len(points) < 2:
        _error("CORRIDOR_POINTS", "visual_layer.geometry", "corridor requires at least two points")
    normals = []
    for first, second in zip(points, points[1:]):
        dx, dy = second[0] - first[0], second[1] - first[1]
        length = math.hypot(dx, dy)
        if length <= 1e-6:
            normals.append((0.0, 0.0))
        else:
            normals.append((-dy / length, dx / length))
    per_point = []
    for index in range(len(points)):
        candidates = []
        if index:
            candidates.append(normals[index - 1])
        if index < len(normals):
            candidates.append(normals[index])
        nx = sum(v[0] for v in candidates)
        ny = sum(v[1] for v in candidates)
        length = math.hypot(nx, ny) or 1.0
        per_point.append((nx / length, ny / length))
    left = [[round(p[0] + n[0] * half_width, 4), round(p[1] + n[1] * half_width, 4)] for p, n in zip(points, per_point)]
    right = [[round(p[0] - n[0] * half_width, 4), round(p[1] - n[1] * half_width, 4)] for p, n in zip(points, per_point)]
    return left + list(reversed(right))


def _check_untrusted_keys(value: Any, path: str = "visual_spec") -> None:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if str(key).lower() in _UNTRUSTED_KEYS:
                _error("UNTRUSTED_PRESENTATION_INPUT", f"{path}.{key}", "free coordinates, paths, scripts, and styles are forbidden")
            _check_untrusted_keys(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _check_untrusted_keys(child, f"{path}[{index}]")


def _select_layers(visual_spec: Mapping[str, Any], timeline: Mapping[str, Any] | None, pts: float) -> tuple[list[Mapping[str, Any]], dict[str, Any]]:
    schema = visual_spec.get("schema_version") or visual_spec.get("schema")
    _same(schema, "visual_spec/v1", "visual_spec.schema")
    occurrences = visual_spec.get("occurrences")
    if isinstance(occurrences, list):
        requested = (timeline or {}).get("occurrence_id")
        candidates = [row for row in occurrences if isinstance(row, Mapping)]
        if requested:
            candidates = [row for row in candidates if row.get("occurrence_id") == requested]
        else:
            freeze = [row for row in candidates if row.get("presentation") == "freeze"]
            candidates = freeze or candidates[:1]
        if len(candidates) != 1:
            _error("OCCURRENCE_SELECTION", "timeline.occurrence_id", "must identify exactly one occurrence")
        occurrence = candidates[0]
        source_range = occurrence.get("source_t_range") or occurrence.get("source_pts_range")
        if not isinstance(source_range, list) or len(source_range) != 2:
            _error("OCCURRENCE_RANGE", "visual_spec.occurrences", "selected occurrence needs a source range")
        start = _finite(source_range[0], "occurrence.source_range[0]", non_negative=True)
        end = _finite(source_range[1], "occurrence.source_range[1]", non_negative=True)
        if start > end or not start - _EPS <= pts <= end + _EPS:
            _error("PTS_OUTSIDE_OCCURRENCE", "frame_state.state_ref", "frame PTS is outside the selected occurrence")
        mode = occurrence.get("presentation")
        if mode not in {"play", "freeze", "rewind", "resume", "preview"}:
            _error("PRESENTATION_MODE", "occurrence.presentation", "is not allowlisted")
        presentation_range = occurrence.get("presentation_t_range") or [0.0, 0.0]
        presentation_pts = _finite((timeline or {}).get("presentation_pts_seconds", presentation_range[0]), "timeline.presentation_pts_seconds", non_negative=True)
        requested_stage = (timeline or {}).get("reveal_stage")
        default_stage = {"play": 1, "freeze": 3, "rewind": 2, "resume": 0, "preview": 3}[mode]
        reveal = default_stage if requested_stage is None else requested_stage
        if isinstance(reveal, bool) or not isinstance(reveal, int) or not 0 <= reveal <= 3:
            _error("REVEAL_STAGE", "timeline.reveal_stage", "must be an integer from 0 through 3")
        return list(occurrence.get("layers") or []), {
            "occurrence_id": _identifier(occurrence.get("occurrence_id"), "occurrence.occurrence_id"),
            "presentation_mode": mode,
            "presentation_pts_seconds": presentation_pts,
            "reveal_stage": reveal,
            "source_pts_seconds": pts,
            "source_pts_range": [start, end],
        }
    layers = visual_spec.get("layers")
    if not isinstance(layers, list):
        _error("VISUAL_LAYERS", "visual_spec.layers", "must be an array")
    # An occurrence-only preview override must retain the released presentation
    # and reveal fields.  Aliases are normalized without rewriting FrameState.
    released_timeline = _mapping(visual_spec.get("timeline"), "visual_spec.timeline")
    timeline = {**released_timeline, **dict(timeline or {})}
    reveal = timeline.get("reveal_stage", 3)
    if isinstance(reveal, bool) or not isinstance(reveal, int) or not 0 <= reveal <= 3:
        _error("REVEAL_STAGE", "timeline.reveal_stage", "must be an integer from 0 through 3")
    return layers, {
        "occurrence_id": _identifier(timeline.get("occurrence_id"), "timeline.occurrence_id"),
        "presentation_mode": timeline.get("presentation_mode", "preview"),
        "presentation_pts_seconds": _finite(timeline.get("presentation_pts_seconds", 0.0), "timeline.presentation_pts_seconds", non_negative=True),
        "reveal_stage": reveal,
        "source_pts_seconds": pts,
        "source_pts_range": [pts, pts],
    }


def _validate_document_bindings(
    visual_spec: Mapping[str, Any], claim_graph: Mapping[str, Any], state_ref: Mapping[str, Any], local: bool
) -> None:
    _same(claim_graph.get("schema"), "claim_graph/v1", "claim_graph.schema")
    if claim_graph.get("state") not in {"PASS", "DEGRADED"}:
        _error("CLAIM_GRAPH_STATE", "claim_graph.state", "must be PASS or DEGRADED")
    for name, document in (("visual_spec", visual_spec), ("claim_graph", claim_graph)):
        doc_run = document.get("run_id")
        doc_revision = document.get("revision")
        doc_ref = document.get("state_ref") if isinstance(document.get("state_ref"), Mapping) else {}
        doc_run = doc_run or doc_ref.get("run_id")
        doc_revision = doc_revision or doc_ref.get("revision")
        if not local and (doc_run is None or doc_revision is None):
            _error("DOCUMENT_BINDING_REQUIRED", name, "production input needs explicit run_id and revision")
        if doc_run is not None:
            _same(doc_run, state_ref["run_id"], f"{name}.run_id")
        if doc_revision is not None:
            _same(doc_revision, state_ref["revision"], f"{name}.revision")


def _claim_as_of(claim: Mapping[str, Any], state_ref: Mapping[str, Any], local: bool) -> tuple[bool, str | None]:
    as_of = claim.get("as_of")
    if not isinstance(as_of, Mapping):
        return False, "CLAIM_AS_OF_MISSING"
    if as_of.get("run_id") != state_ref["run_id"]:
        return False, "CLAIM_RUN_MISMATCH"
    revision = as_of.get("revision")
    if revision is not None and revision != state_ref["revision"]:
        return False, "CLAIM_REVISION_MISMATCH"
    seg_id = as_of.get("seg_id")
    if seg_id is not None and str(seg_id) != state_ref["seg_id"]:
        return False, "CLAIM_SEGMENT_MISMATCH"
    if not local and (revision is None or seg_id is None):
        return False, "CLAIM_BINDING_INCOMPLETE"
    frame = as_of.get("source_frame_index")
    if frame != state_ref["source_frame_index"]:
        return False, "CLAIM_FRAME_MISMATCH"
    try:
        pts = _pts(as_of, "claim.as_of", allow_source_t=local)
    except GraphicsSpecValidationError:
        return False, "CLAIM_PTS_MISSING"
    if abs(pts - state_ref["source_pts_seconds"]) > _EPS:
        return False, "CLAIM_PTS_MISMATCH"
    return True, None


def _claim_gate(
    claim: Mapping[str, Any],
    by_id: Mapping[str, Mapping[str, Any]],
    state_ref: Mapping[str, Any],
    local: bool,
    memo: dict[str, str | None] | None = None,
    visiting: set[str] | None = None,
) -> str | None:
    """Return the first display-blocking reason, including transitive deps.

    A dependency is evidence, not merely an ID whose status bit can be checked.
    It therefore has to pass its own as-of/evidence/future/dependency gate.  The
    explicit visiting set makes malformed dependency cycles fail closed.
    """

    memo = {} if memo is None else memo
    visiting = set() if visiting is None else visiting
    claim_id = str(claim.get("claim_id") or "")
    if claim_id in memo:
        return memo[claim_id]
    if not claim_id or claim_id in visiting:
        return "DEPENDENCY_CYCLE"
    visiting.add(claim_id)
    status = claim.get("status")
    display = claim.get("display_policy")
    if status == "withdrawn":
        reason = "CLAIM_WITHDRAWN"
    elif display == "hide":
        reason = "DISPLAY_POLICY_HIDE"
    elif status not in {"active", "degraded"} or display not in {"show", "show_with_limit"}:
        reason = "CLAIM_NOT_DISPLAYABLE"
    elif status == "degraded" and display != "show_with_limit":
        reason = "DEGRADED_POLICY_INVALID"
    else:
        bound, reason = _claim_as_of(claim, state_ref, local)
        if bound:
            refs = claim.get("evidence_refs")
            if not isinstance(refs, list) or not refs:
                reason = "CLAIM_EVIDENCE_MISSING"
            elif any(_future_evidence(ref, state_ref) for ref in refs):
                reason = "FUTURE_EVIDENCE_FORBIDDEN"
            else:
                reason = None
    if reason is None:
        dependencies = claim.get("dependency_claim_ids") or []
        if not isinstance(dependencies, list):
            reason = "DEPENDENCY_LIST_INVALID"
        else:
            for dependency_id in dependencies:
                dependency = by_id.get(dependency_id)
                if dependency is None:
                    reason = "DEPENDENCY_MISSING"
                    break
                if dependency.get("status") != "active" or dependency.get("display_policy") != "show":
                    reason = "DEPENDENCY_NOT_ACTIVE"
                    break
                dependency_reason = _claim_gate(
                    dependency, by_id, state_ref, local, memo=memo, visiting=visiting
                )
                if dependency_reason is not None:
                    reason = f"DEPENDENCY_{dependency_reason}"
                    break
    visiting.remove(claim_id)
    memo[claim_id] = reason
    return reason


def _future_evidence(ref: Any, state_ref: Mapping[str, Any]) -> bool:
    """Check typed evidence and its bound source; never trust only a status bit."""
    if not isinstance(ref, Mapping):
        return False
    if ref.get("type") == "outcome" or ref.get("source_kind") == "outcome" or ref.get("post_t0") is True:
        return True
    sources = [ref]
    sources.extend(ref[key] for key in ("state_ref", "source_ref", "max_source") if isinstance(ref.get(key), Mapping))
    for source in sources:
        for key in ("source_pts_seconds", "source_pts", "source_t_s"):
            value = source.get(key)
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value > state_ref["source_pts_seconds"] + _EPS:
                    return True
        index = source.get("source_frame_index")
        if index is not None and (isinstance(index, bool) or not isinstance(index, int) or index > state_ref["source_frame_index"]):
            return True
        if source.get("run_id") is not None and source["run_id"] != state_ref["run_id"]:
            return True
        if source.get("seg_id") is not None and str(source["seg_id"]) != state_ref["seg_id"]:
            return True
        if source.get("revision") is not None and source["revision"] != state_ref["revision"]:
            return True
    return False


def _evidence_refs(claim: Mapping[str, Any]) -> list[dict[str, Any]]:
    output = []
    for index, ref in enumerate(claim.get("evidence_refs") or []):
        if isinstance(ref, Mapping):
            source_kind = str(ref.get("type") or ref.get("source_kind") or "evidence")
            digest = ref.get("sha256") if isinstance(ref.get("sha256"), str) and _SHA256.fullmatch(ref["sha256"]) else None
            row = {
                "ref_id": f"evidence:{canonical_sha256(ref)[:20]}",
                "source_kind": re.sub(r"[^A-Za-z0-9._:@/-]", "_", source_kind)[:80] or "evidence",
            }
            if digest:
                row["sha256"] = digest
            output.append(row)
        else:
            output.append({"ref_id": f"evidence:{canonical_sha256([index, ref])[:20]}", "source_kind": "evidence"})
    return output


def _identity_map(identity_evidence: Any, state_ref: Mapping[str, Any], width: int, height: int) -> tuple[dict[str, Mapping[str, Any]], dict[str, Any]]:
    if identity_evidence is None:
        return {}, {"status": "NOT_AVAILABLE", "content_sha256": None}
    doc = _mapping(identity_evidence, "identity_evidence")
    _same(doc.get("schema_version"), IDENTITY_SCHEMA, "identity_evidence.schema_version")
    _same(doc.get("run_id"), state_ref["run_id"], "identity_evidence.run_id")
    _same(doc.get("revision"), state_ref["revision"], "identity_evidence.revision")
    ref = _mapping(doc.get("state_ref"), "identity_evidence.state_ref")
    _same(ref.get("run_id"), state_ref["run_id"], "identity_evidence.state_ref.run_id")
    _same(ref.get("revision"), state_ref["revision"], "identity_evidence.state_ref.revision")
    _same(str(ref.get("seg_id")), state_ref["seg_id"], "identity_evidence.state_ref.seg_id")
    _same(ref.get("source_frame_index"), state_ref["source_frame_index"], "identity_evidence.state_ref.source_frame_index")
    if abs(_pts(ref, "identity_evidence.state_ref", allow_source_t=False) - state_ref["source_pts_seconds"]) > _EPS:
        _error("BINDING_MISMATCH", "identity_evidence.state_ref", "PTS must equal FrameState")
    if doc.get("status") not in {"valid", "unknown", "conflict", "invalid"}:
        _error("IDENTITY_STATUS", "identity_evidence.status", "is not allowed")
    output: dict[str, Mapping[str, Any]] = {}
    bindings = doc.get("bindings") or []
    if not isinstance(bindings, list):
        _error("TYPE", "identity_evidence.bindings", "must be an array")
    for index, binding in enumerate(bindings):
        binding = _mapping(binding, f"identity_evidence.bindings[{index}]")
        subject = _identifier(binding.get("subject_ref"), f"identity_evidence.bindings[{index}].subject_ref")
        track = _identifier(binding.get("track_id"), f"identity_evidence.bindings[{index}].track_id")
        state = binding.get("identity_state")
        if state not in {"confirmed", "anonymous", "unknown", "conflict"}:
            _error("IDENTITY_STATE", f"identity_evidence.bindings[{index}].identity_state", "is not allowed")
        if state in {"unknown", "conflict"} and (binding.get("display_name") is not None or binding.get("jersey_number") is not None):
            _error("IDENTITY_LEAK", f"identity_evidence.bindings[{index}]", "unknown/conflict identity must not carry name or number")
        frame_range = binding.get("valid_frame_range")
        if not isinstance(frame_range, list) or len(frame_range) != 2 or not all(isinstance(v, int) and not isinstance(v, bool) for v in frame_range):
            _error("IDENTITY_FRAME_RANGE", f"identity_evidence.bindings[{index}].valid_frame_range", "must be [first,last]")
        if not frame_range[0] <= state_ref["source_frame_index"] <= frame_range[1]:
            continue
        bbox = binding.get("bbox_xyxy_px")
        if bbox is not None:
            if not isinstance(bbox, list) or len(bbox) != 4:
                _error("BBOX", f"identity_evidence.bindings[{index}].bbox_xyxy_px", "must have four values")
            bbox = [_finite(v, f"identity_evidence.bindings[{index}].bbox_xyxy_px") for v in bbox]
            if bbox[0] >= bbox[2] or bbox[1] >= bbox[3] or bbox[0] < 0 or bbox[1] < 0 or bbox[2] > width or bbox[3] > height:
                _error("BBOX", f"identity_evidence.bindings[{index}].bbox_xyxy_px", "must be ordered and inside the frame")
        normalized = dict(binding)
        normalized["bbox_xyxy_px"] = bbox
        output[subject] = normalized
        output[track] = normalized
    return output, {"status": doc.get("status"), "content_sha256": canonical_sha256(doc)}


def _mask_bindings(
    mask_refs: Any,
    state_ref: Mapping[str, Any],
    width: int,
    height: int,
    *,
    local: bool,
) -> list[dict[str, Any]]:
    if mask_refs is None:
        return []
    if not isinstance(mask_refs, list):
        _error("TYPE", "mask_refs", "must be an array")
    output = []
    for index, item in enumerate(mask_refs):
        ref = _mapping(item, f"mask_refs[{index}]")
        _same(ref.get("schema_version"), "nba_mask_sidecar/v1", f"mask_refs[{index}].schema_version")
        _same(ref.get("run_id"), state_ref["run_id"], f"mask_refs[{index}].run_id")
        _same(ref.get("revision"), state_ref["revision"], f"mask_refs[{index}].revision")
        _same(str(ref.get("seg_id")), state_ref["seg_id"], f"mask_refs[{index}].seg_id")
        _same(ref.get("source_frame_index"), state_ref["source_frame_index"], f"mask_refs[{index}].source_frame_index")
        if abs(_pts(ref, f"mask_refs[{index}]", allow_source_t=False) - state_ref["source_pts_seconds"]) > _EPS:
            _error("MASK_PTS_MISMATCH", f"mask_refs[{index}]", "PTS must equal FrameState")
        _same(ref.get("width_px"), width, f"mask_refs[{index}].width_px")
        _same(ref.get("height_px"), height, f"mask_refs[{index}].height_px")
        digest = _sha(ref.get("sha256"), f"mask_refs[{index}].sha256")
        review_status = ref.get("review_status")
        allowed_reviews = {"human_approved"}
        if local:
            allowed_reviews.add("agent_reviewed_approved")
        if review_status not in allowed_reviews:
            _error("MASK_NOT_APPROVED", f"mask_refs[{index}].review_status", "is not approved for this publication boundary")
        provenance_mode = _identifier(ref.get("provenance_mode"), f"mask_refs[{index}].provenance_mode")
        temporal_mode = _identifier(ref.get("temporal_mode"), f"mask_refs[{index}].temporal_mode")
        if review_status == "agent_reviewed_approved":
            if provenance_mode != "manual_corrected" or temporal_mode != "offline_smoothed":
                _error("LOCAL_REVIEW_PROVENANCE", f"mask_refs[{index}]", "agent-reviewed local masks require manual_corrected/offline_smoothed provenance")
            _identifier(ref.get("reviewer"), f"mask_refs[{index}].reviewer")
            limitations = ref.get("limitations")
            if not isinstance(limitations, list) or not limitations or not all(isinstance(item, str) and item.strip() for item in limitations):
                _error("LOCAL_REVIEW_LIMITATIONS", f"mask_refs[{index}].limitations", "must state non-empty local-validation limitations")
        ground_contact = ref.get("ground_contact_state", "unknown")
        if ground_contact not in {"grounded", "airborne", "unknown"}:
            _error("GROUND_CONTACT_STATE", f"mask_refs[{index}].ground_contact_state", "is not allowed")
        evidence_refs = ref.get("evidence_refs")
        if not isinstance(evidence_refs, list) or not evidence_refs:
            _error("MASK_REVIEW_EVIDENCE_REQUIRED", f"mask_refs[{index}].evidence_refs", "approved review requires evidence refs")
        ground_point = ref.get("ground_contact_point_px")
        if ground_contact == "grounded":
            ground_point = _point(ground_point, f"mask_refs[{index}].ground_contact_point_px")
        elif ground_point is not None:
            ground_point = _point(ground_point, f"mask_refs[{index}].ground_contact_point_px")
        path = ref.get("path")
        if path is not None:
            path_obj = Path(path)
            if not path_obj.is_file():
                _error("MASK_NOT_FOUND", f"mask_refs[{index}].path", "trusted mask artifact does not exist")
            actual = hashlib.sha256(path_obj.read_bytes()).hexdigest()
            if actual != digest:
                _error("MASK_HASH_MISMATCH", f"mask_refs[{index}].sha256", f"actual hash is {actual}")
        subject = _identifier(ref.get("subject_ref"), f"mask_refs[{index}].subject_ref")
        output.append({
            "mask_ref": f"mask:{digest}",
            "sha256": digest,
            "subject_ref": subject,
            "review_status": review_status,
            "provenance_mode": provenance_mode,
            "temporal_mode": temporal_mode,
            "ground_contact_state": ground_contact,
            "ground_contact_point_px": ground_point,
            "review_evidence_sha256": canonical_sha256(evidence_refs),
            "source_frame_index": state_ref["source_frame_index"],
            "source_pts_seconds": state_ref["source_pts_seconds"],
            "width_px": width,
            "height_px": height,
        })
    return output


def _subject_ground_state(
    frame_state: Mapping[str, Any], subject: str, masks: Sequence[Mapping[str, Any]]
) -> str:
    states: set[str] = set()
    players = frame_state.get("players") or []
    for player in players if isinstance(players, list) else []:
        if not isinstance(player, Mapping):
            continue
        refs = {player.get("subject_ref"), player.get("track_id"), player.get("player_id"), player.get("entity_ref")}
        if subject not in refs and str(subject) not in {str(ref) for ref in refs if ref is not None}:
            continue
        if player.get("airborne") is True or player.get("ground_state") == "airborne" or player.get("z_state") == "airborne":
            states.add("airborne")
        if player.get("ground_state") in {"grounded", "valid"} or ("airborne" in player and player.get("airborne") is False):
            states.add("grounded")
    for mask in masks:
        if mask.get("subject_ref") == subject and mask.get("review_status") in {"human_approved", "agent_reviewed_approved"}:
            state = mask.get("ground_contact_state")
            if state in {"grounded", "airborne"}:
                states.add(str(state))
    if len(states) > 1:
        return "conflict"
    return next(iter(states), "unknown")


def _subject_mask(subject: str, masks: Sequence[Mapping[str, Any]]) -> Mapping[str, Any] | None:
    return next(
        (
            mask
            for mask in masks
            if mask.get("subject_ref") == subject
            and mask.get("review_status") in {"human_approved", "agent_reviewed_approved"}
        ),
        None,
    )


def _frame_foot_point(frame_state: Mapping[str, Any], subject: str) -> list[float] | None:
    players = frame_state.get("players") or []
    for player in players if isinstance(players, list) else []:
        if not isinstance(player, Mapping):
            continue
        refs = {player.get("subject_ref"), player.get("track_id"), player.get("player_id"), player.get("entity_ref")}
        if subject not in refs and str(subject) not in {str(ref) for ref in refs if ref is not None}:
            continue
        pose = player.get("pose")
        if not isinstance(pose, Mapping):
            return None
        feet = []
        for key in ("ankle_l", "ankle_r"):
            point = pose.get(key)
            if isinstance(point, Mapping) and point.get("visible") is True and point.get("xy") is not None:
                feet.append(_point(point.get("xy"), f"frame_state.players.{key}.xy"))
        if not feet:
            return None
        return [round(sum(p[0] for p in feet) / len(feet), 4), round(sum(p[1] for p in feet) / len(feet), 4)]
    return None


def _points_close(first: Sequence[float] | None, second: Sequence[float] | None, tolerance_px: float = 12.0) -> bool:
    return bool(
        first is not None
        and second is not None
        and math.hypot(float(first[0]) - float(second[0]), float(first[1]) - float(second[1])) <= tolerance_px
    )


def _role_subjects(geometry: Mapping[str, Any]) -> list[dict[str, Any]]:
    subjects = []
    for key in ("holder", "receiver", "subject"):
        value = geometry.get(key)
        if isinstance(value, Mapping):
            row = dict(value)
            row["role"] = key
            subjects.append(row)
    defenders = geometry.get("defenders")
    if isinstance(defenders, list):
        for defender in defenders:
            if isinstance(defender, Mapping):
                row = dict(defender)
                row["role"] = "defender"
                subjects.append(row)
    if not subjects and geometry.get("subject_ref"):
        subjects.append(dict(geometry))
    return subjects


def _subject_ref(subject: Mapping[str, Any], path: str) -> str:
    return _identifier(subject.get("subject_ref") or subject.get("track_id") or subject.get("player_id"), path)


def _screen_anchor(subject: Mapping[str, Any], path: str) -> list[float] | None:
    for key in ("anchor_px", "foot_px", "center_px", "screen_anchor_px"):
        if subject.get(key) is not None:
            return _point(subject[key], f"{path}.{key}")
    return None


def _court_anchor(subject: Mapping[str, Any], unit: str, path: str) -> list[float] | None:
    preferred = "court_xy_ft" if unit == "court_ft" else "court_xy_m"
    value = subject.get(preferred)
    return _point(value, f"{path}.{preferred}") if value is not None else None


def _generic_label(subject: Mapping[str, Any]) -> str:
    label = subject.get("label")
    if isinstance(label, str) and label in _SAFE_GENERIC_LABELS:
        return label
    return {"holder": "持球人", "receiver": "接应点", "defender": "防守人"}.get(subject.get("role"), "球员")


def _identity_label(subject: str, subject_data: Mapping[str, Any], identity: Mapping[str, Mapping[str, Any]]) -> tuple[str | None, str, list[float] | None]:
    binding = identity.get(subject)
    if binding is None:
        return _generic_label(subject_data), "unknown", None
    state = binding.get("identity_state")
    bbox = binding.get("bbox_xyxy_px")
    if state == "conflict":
        return None, "conflict", bbox
    if state == "confirmed":
        name = binding.get("display_name")
        jersey = binding.get("jersey_number")
        if isinstance(name, str) and name.strip():
            return name.strip(), "confirmed", bbox
        if jersey is not None:
            return f"#{jersey}", "confirmed", bbox
    return _generic_label(subject_data), state if state in {"anonymous", "unknown"} else "unknown", bbox


def _layer(
    layer_id: str,
    kind: str,
    semantic: str,
    claim: Mapping[str, Any],
    geometry: Mapping[str, Any],
    style_preset: str,
    evidence: list[dict[str, Any]],
    pts: float,
) -> dict[str, Any]:
    claim_kind = claim.get("kind")
    role = claim_kind if claim_kind in {"observed", "derived", "scenario", "official"} else "neutral"
    return {
        "layer_id": layer_id,
        "kind": kind,
        "semantic_type": semantic,
        "claim_id": claim["claim_id"],
        "coordinate_space": "image_px",
        "unit": "px",
        "resolved_geometry": dict(geometry),
        "style": {"preset": style_preset, "role": role},
        "lifecycle": {"active": True, "withdrawal_reason": None, "source_pts_range": [pts, pts]},
        "evidence_refs": evidence,
    }


def _skip(skipped: list[dict[str, Any]], claim_id: Any, semantic: Any, reason: str, detail: str | None = None) -> None:
    row = {"claim_id": claim_id, "semantic_type": semantic, "reason_code": reason}
    if detail:
        row["detail"] = detail[:240]
    skipped.append(row)


def _compile_role(
    visual_layer: Mapping[str, Any], claim: Mapping[str, Any], frame_state: Mapping[str, Any], camera_status: str,
    matrix: list[list[float]] | None, source_unit: str, identity: Mapping[str, Mapping[str, Any]],
    masks: Sequence[Mapping[str, Any]], width: int, height: int, style: str,
    evidence: list[dict[str, Any]], pts: float, skipped: list[dict[str, Any]],
    ground_allowed: bool,
) -> list[dict[str, Any]]:
    geometry = _mapping(visual_layer.get("geometry") or visual_layer.get("resolved_geometry"), "visual_layer.geometry")
    output = []
    base = _identifier(visual_layer.get("layer_id"), "visual_layer.layer_id")
    for index, subject_data in enumerate(_role_subjects(geometry)):
        subject = _subject_ref(subject_data, "visual_layer.subject_ref")
        anchor = _screen_anchor(subject_data, "visual_layer.subject")
        court = _court_anchor(subject_data, source_unit, "visual_layer.subject")
        if court is not None and matrix is not None and camera_status == "valid":
            anchor = _project(court, matrix, "visual_layer.subject.court_xy")
        if anchor is None:
            _skip(skipped, claim.get("claim_id"), "role_highlight", "SCREEN_ANCHOR_MISSING", subject)
            continue
        ground_state = _subject_ground_state(frame_state, subject, masks)
        mask = _subject_mask(subject, masks)
        frame_foot = _frame_foot_point(frame_state, subject)
        mask_ground_point = mask.get("ground_contact_point_px") if mask is not None else None
        foot_consistent = _points_close(anchor, frame_foot) and _points_close(mask_ground_point, frame_foot)
        ground_reason = None
        if not ground_allowed:
            ground_reason = "LIMITED_CLAIM_GROUND_WITHDRAWN"
        elif ground_state == "airborne":
            ground_reason = "AIRBORNE_GROUND_WITHDRAWN"
        elif ground_state == "conflict":
            ground_reason = "GROUND_STATE_CONFLICT"
        elif ground_state != "grounded":
            ground_reason = "GROUND_STATE_UNKNOWN"
        elif camera_status != "valid" or matrix is None:
            ground_reason = "CAMERA_NOT_VALID_FOR_GROUND"
        elif mask is None:
            ground_reason = "APPROVED_MASK_REQUIRED"
        elif not foot_consistent:
            ground_reason = "FOOT_POINT_BINDING_MISMATCH"
        elif court is None:
            court = _project(anchor, _inverse3(matrix, "camera_mapping.H_court_to_image"), "visual_layer.subject.anchor_px")
        if ground_reason is not None:
            _skip(skipped, claim.get("claim_id"), "role_highlight", ground_reason, subject)
        else:
            ground_evidence = evidence + [{
                "ref_id": str(mask["mask_ref"]),
                "source_kind": "approved_mask_sidecar",
                "sha256": str(mask["sha256"]),
            }]
            output.append(_layer(
                f"{base}-{index}-spotlight", "spotlight", "role_highlight", claim,
                {"center_px": anchor, "radius_px": round(max(18.0, min(width, height) * 0.032), 4), "subject_ref": subject},
                style, ground_evidence, pts,
            ))
            radius = 1.5 if source_unit == "court_ft" else 0.46
            output.append(_layer(
                f"{base}-{index}-halo", "halo", "role_highlight", claim,
                {"center_px": anchor, "ground_polygon_px": _circle(court, radius, matrix), "subject_ref": subject, "airborne": False},
                style, ground_evidence, pts,
            ))
        label, identity_state, bbox = _identity_label(subject, subject_data, identity)
        if label is None:
            _skip(skipped, claim.get("claim_id"), "role_highlight", "IDENTITY_CONFLICT_LABEL_WITHDRAWN", subject)
        else:
            output.append(_layer(
                f"{base}-{index}-label", "follow_label", "role_highlight", claim,
                {"anchor_px": anchor, "text": label, "subject_ref": subject, "identity_state": identity_state, "bbox_hint": bbox},
                style, evidence, pts,
            ))
    return output


def _compile_corridor(
    visual_layer: Mapping[str, Any], claim: Mapping[str, Any], frame_state: Mapping[str, Any],
    camera_status: str, matrix: list[list[float]] | None, source_unit: str,
    masks: Sequence[Mapping[str, Any]], style: str,
    evidence: list[dict[str, Any]], pts: float, skipped: list[dict[str, Any]],
    state_ref: Mapping[str, Any], local: bool,
) -> list[dict[str, Any]]:
    if camera_status != "valid":
        _skip(skipped, claim.get("claim_id"), "corridor", "CAMERA_NOT_VALID_FOR_GROUND")
        return []
    geometry = _mapping(visual_layer.get("geometry") or visual_layer.get("resolved_geometry"), "visual_layer.geometry")
    if geometry.get("continuity_ok") is not True:
        _skip(skipped, claim.get("claim_id"), "corridor", "CONTINUITY_NOT_PROVEN")
        return []
    endpoints = []
    for key in ("holder", "target"):
        value = geometry.get(key) or geometry.get(f"{key}_ref")
        if isinstance(value, Mapping):
            value = value.get("subject_ref") or value.get("track_id") or value.get("player_id")
        if value is None:
            _skip(skipped, claim.get("claim_id"), "corridor", "CORRIDOR_ENDPOINT_MISSING", key)
            return []
        endpoints.append(_identifier(value, f"visual_layer.geometry.{key}"))
    endpoint_states = [_subject_ground_state(frame_state, subject, masks) for subject in endpoints]
    if any(state == "airborne" for state in endpoint_states):
        _skip(skipped, claim.get("claim_id"), "corridor", "AIRBORNE_GROUND_WITHDRAWN")
        return []
    if any(state == "conflict" for state in endpoint_states):
        _skip(skipped, claim.get("claim_id"), "corridor", "GROUND_STATE_CONFLICT")
        return []
    if any(state != "grounded" for state in endpoint_states):
        _skip(skipped, claim.get("claim_id"), "corridor", "GROUND_STATE_UNKNOWN")
        return []
    court_key = "points_court_ft" if source_unit == "court_ft" else "points_court_m"
    if geometry.get(court_key) is not None and matrix is not None:
        court_points = _points(geometry[court_key], f"visual_layer.geometry.{court_key}")
        points = [_project(point, matrix, f"visual_layer.geometry.{court_key}") for point in court_points]
        half_width = max(6.0, _finite(geometry.get("half_width_px", 18.0), "visual_layer.geometry.half_width_px", non_negative=True))
    else:
        _skip(skipped, claim.get("claim_id"), "corridor", "GROUND_GEOMETRY_UNRESOLVED")
        return []
    base = _identifier(visual_layer.get("layer_id"), "visual_layer.layer_id")
    relation = _identifier(geometry.get("relation_kind") or "claim_corridor", "visual_layer.geometry.relation_kind")
    connector = {"points_px": points, "relation_kind": relation, "continuity_ok": True}
    if relation in ALLOWED_DIRECTED_RELATIONS or geometry.get("approved_direction") is True:
        direction_refs, direction_reason = _corridor_direction(
            geometry, claim, state_ref, local, endpoints, court_key,
            points, frame_state, masks, relation,
        )
        if direction_reason:
            _skip(skipped, claim.get("claim_id"), "corridor", direction_reason, "arrowhead withheld; corridor remains undirected")
            if relation in ALLOWED_DIRECTED_RELATIONS:
                connector["relation_kind"] = "claim_corridor"
        else:
            connector.update({"approved_direction": True, "direction_evidence_ref_ids": direction_refs})
    return [
        _layer(base + "-zone", "zone_stripes", "corridor", claim, {"polygon_px": _ribbon(points, half_width)}, style, evidence, pts),
        _layer(base + "-connector", "connector", "corridor", claim, connector, style, evidence, pts),
    ]


def _corridor_direction(
    geometry: Mapping[str, Any], claim: Mapping[str, Any], state_ref: Mapping[str, Any],
    local: bool, endpoints: list[str], court_key: str,
    points: list[list[float]], frame_state: Mapping[str, Any], masks: Sequence[Mapping[str, Any]], relation: str,
) -> tuple[list[str], str | None]:
    """Approve local source-reviewed direction; never infer it from point order."""
    if relation not in ALLOWED_DIRECTED_RELATIONS:
        return [], "DIRECTION_RELATION_UNSUPPORTED"
    if not local:
        return [], "DIRECTION_LOCAL_VALIDATION_ONLY"
    if geometry.get("approved_direction") is not True:
        return [], "DIRECTION_NOT_APPROVED"
    requested = geometry.get("direction_evidence_refs")
    if not isinstance(requested, list) or not requested:
        return [], "DIRECTION_EVIDENCE_REQUIRED"
    available = {canonical_sha256(ref) for ref in claim.get("evidence_refs") or [] if isinstance(ref, Mapping)}
    ids: list[str] = []
    for ref in requested:
        if not isinstance(ref, Mapping) or canonical_sha256(ref) not in available:
            return [], "DIRECTION_EVIDENCE_NOT_IN_CLAIM"
        if ref.get("type", ref.get("source_kind")) != relation or ref.get("approved_direction") is not True:
            return [], "DIRECTION_EVIDENCE_NOT_APPROVED"
        if not isinstance(ref.get("sha256"), str) or not _SHA256.fullmatch(ref["sha256"]):
            return [], "DIRECTION_EVIDENCE_HASH_REQUIRED"
        if ref.get("review_status") not in {"human_approved", "agent_reviewed_approved"}:
            return [], "DIRECTION_SOURCE_REVIEW_REQUIRED"
        if ref.get("review_status") == "agent_reviewed_approved" and (
            ref.get("provenance_mode") != "manual_corrected"
            or ref.get("temporal_mode") != "offline_smoothed"
            or not isinstance(ref.get("limitations"), list) or not ref["limitations"]
        ):
            return [], "DIRECTION_LOCAL_REVIEW_PROVENANCE"
        bound, _ = _claim_as_of({"as_of": ref.get("state_ref")}, state_ref, local)
        direction_state = ref.get("state_ref")
        exact_state = isinstance(direction_state, Mapping) and all(
            direction_state.get(key) == state_ref.get(key)
            for key in ("run_id", "revision", "source_frame_index", "source_pts_seconds", "builder_version", "cut_id")
        ) and str(direction_state.get("seg_id")) == state_ref["seg_id"]
        if not bound or not exact_state:
            return [], "DIRECTION_STATE_BINDING_MISMATCH"
        if ref.get("source_subject_ref") != endpoints[0] or ref.get("target_subject_ref") != endpoints[1]:
            return [], "DIRECTION_ENDPOINT_ORDER_MISMATCH"
        # Exact point sequence binds the reviewed source->target observation.
        # Reversing both arrays still fails the native endpoint check below.
        if ref.get(court_key) != geometry.get(court_key):
            return [], "DIRECTION_POINT_ORDER_MISMATCH"
        ids.append("evidence:" + canonical_sha256(ref)[:20])
    if len(ids) != len(set(ids)):
        return [], "DIRECTION_EVIDENCE_DUPLICATED"
    for subject, point in zip(endpoints, (points[0], points[-1]), strict=True):
        native_foot = _frame_foot_point(frame_state, subject)
        mask = _subject_mask(subject, masks)
        ground_point = mask.get("ground_contact_point_px") if mask else None
        if not _points_close(point, native_foot) or not _points_close(ground_point, native_foot):
            return [], "DIRECTION_ENDPOINT_GEOMETRY_MISMATCH"
    return ids, None


def _compile_time_band(
    visual_layer: Mapping[str, Any], claim: Mapping[str, Any], style: str,
    evidence: list[dict[str, Any]], pts: float,
) -> list[dict[str, Any]]:
    band = visual_layer.get("band") or (visual_layer.get("resolved_geometry") or {}).get("band") or visual_layer.get("resolved_geometry")
    band = _mapping(band, "visual_layer.band")
    raw_segments = band.get("segments")
    if raw_segments is None and band.get("range_s") is not None:
        raw_segments = [{"label": band.get("kind") or "interval", "range_seconds": band.get("range_s")}]
    if not isinstance(raw_segments, list) or not raw_segments:
        _error("TIME_BAND_SEGMENTS", "visual_layer.band", "must contain evidence-bound segments")
    segments = []
    for index, segment in enumerate(raw_segments):
        segment = _mapping(segment, f"visual_layer.band.segments[{index}]")
        label = _identifier(segment.get("label"), f"visual_layer.band.segments[{index}].label")
        values = segment.get("range_seconds")
        if not isinstance(values, list) or len(values) != 2:
            _error("TIME_BAND_RANGE", f"visual_layer.band.segments[{index}]", "requires range_seconds")
        start = _finite(values[0], f"visual_layer.band.segments[{index}].range_seconds[0]")
        end = _finite(values[1], f"visual_layer.band.segments[{index}].range_seconds[1]")
        if start > end:
            _error("TIME_BAND_RANGE", f"visual_layer.band.segments[{index}]", "range is reversed")
        segments.append({"label": label, "range_seconds": [start, end]})
    return [_layer(
        _identifier(visual_layer.get("layer_id"), "visual_layer.layer_id"), "time_band", "time_band", claim,
        {"safe_zone": "lower_third", "segments": segments}, style, evidence, pts,
    )]


def _caption_allowed(text: Any, claim: Mapping[str, Any]) -> str:
    if not isinstance(text, str) or text not in (claim.get("allowed_phrases") or []):
        _error("CAPTION_NOT_APPROVED", "visual_layer.text", "must exactly match claim.allowed_phrases")
    for forbidden in claim.get("forbidden_phrases") or []:
        if forbidden and forbidden in text:
            _error("CAPTION_FORBIDDEN_PHRASE", "visual_layer.text", f"contains {forbidden!r}")
    if _METRIC_TEXT.search(text):
        official = claim.get("kind") == "official" and any(
            isinstance(ref, Mapping)
            and ref.get("type") in {"official", "official_metric"}
            and ref.get("join_status") == "matched"
            and ref.get("join_method", ref.get("method")) in {"exact_unique", "typed_exact", "official_event_id", "typed_composite_key"}
            and (ref.get("join_method", ref.get("method")) == "exact_unique" or ref.get("unique") is True)
            and isinstance(ref.get("sha256"), str) and _SHA256.fullmatch(ref["sha256"])
            for ref in claim.get("evidence_refs") or []
        )
        calibration = claim.get("calibration_ref")
        derived = bool(claim.get("metric_display") == "calibrated" and claim.get("unit")
            and isinstance(calibration, Mapping) and isinstance(calibration.get("sha256"), str)
            and _SHA256.fullmatch(calibration["sha256"])
            and calibration.get("status") == "PASS" and calibration.get("held_out") is True
            and any(isinstance(ref, Mapping) and ref.get("type") == "calibration" and ref.get("sha256") == calibration["sha256"] for ref in claim.get("evidence_refs") or []))
        if not (official or derived):
            _error("UNSOURCED_METRIC_TEXT", "visual_layer.text", "metric/probability text lacks an exact official or calibrated source")
    return text


def _compile_caption(
    visual_layer: Mapping[str, Any], claim: Mapping[str, Any], style: str,
    evidence: list[dict[str, Any]], pts: float,
) -> list[dict[str, Any]]:
    text = _caption_allowed(visual_layer.get("text") or (visual_layer.get("resolved_geometry") or {}).get("text"), claim)
    safe_zone = visual_layer.get("safe_zone") or (visual_layer.get("resolved_geometry") or {}).get("safe_zone") or "top_center"
    if safe_zone not in {"top_left", "top_center", "lower_third", "bottom_center"}:
        _error("CAPTION_SAFE_ZONE", "visual_layer.safe_zone", "is not allowlisted")
    return [_layer(
        _identifier(visual_layer.get("layer_id"), "visual_layer.layer_id"), "caption", "caption", claim,
        {"safe_zone": safe_zone, "text": text, "text_source": "claim.allowed_phrases"}, style, evidence, pts,
    )]


def compile_graphics_spec(
    visual_spec: Mapping[str, Any],
    claim_graph: Mapping[str, Any],
    frame_state: Mapping[str, Any],
    camera_mapping: Mapping[str, Any],
    identity_evidence: Mapping[str, Any] | None = None,
    style_preset: str = "clean_broadcast_v2",
    timeline: Mapping[str, Any] | None = None,
    source_ref: Mapping[str, Any] | None = None,
    mask_refs: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compile a single, exact source frame into ``nba_graphics_spec/v2``."""

    visual_spec = _mapping(visual_spec, "visual_spec")
    claim_graph = _mapping(claim_graph, "claim_graph")
    frame_state = _mapping(frame_state, "frame_state")
    _same(frame_state.get("schema_version"), "framestate/v2", "frame_state.schema_version")
    if style_preset not in ALLOWED_STYLE_PRESETS:
        _error("STYLE_PRESET", "style_preset", "is not allowlisted")
    _check_untrusted_keys(visual_spec)
    state_ref, local = _state_binding(frame_state, source_ref)
    source = _validate_source_ref(source_ref, state_ref)
    _validate_document_bindings(visual_spec, claim_graph, state_ref, local)

    # First pass validates camera binding; dimensions then cross-check every producer.
    camera_pre = _mapping(camera_mapping, "camera_mapping")
    width, height = _frame_dimensions(frame_state, camera_pre, _mapping(source_ref, "source_ref"))
    camera, matrix, source_unit = _validate_camera(camera_pre, state_ref, (width, height))
    identity, identity_binding = _identity_map(identity_evidence, state_ref, width, height)
    masks = _mask_bindings(mask_refs, state_ref, width, height, local=local)
    visual_layers, compiled_timeline = _select_layers(visual_spec, timeline, state_ref["source_pts_seconds"])

    claims = claim_graph.get("claims")
    if not isinstance(claims, list):
        _error("TYPE", "claim_graph.claims", "must be an array")
    by_id = {claim.get("claim_id"): claim for claim in claims if isinstance(claim, Mapping) and claim.get("claim_id")}
    layers: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for visual_index, raw_layer in enumerate(visual_layers):
        if not isinstance(raw_layer, Mapping):
            _error("TYPE", f"visual_spec.layers[{visual_index}]", "must be an object")
        semantic = raw_layer.get("semantic_type") or raw_layer.get("type")
        if semantic not in {"role_highlight", "corridor", "time_band", "caption"}:
            _error("SEMANTIC_TYPE", f"visual_spec.layers[{visual_index}]", "is outside the frozen VisualSpec allowlist")
        claim_id = raw_layer.get("claim_id")
        claim = by_id.get(claim_id)
        if claim is None:
            _skip(skipped, claim_id, semantic, "CLAIM_NOT_FOUND")
            continue
        reason = _claim_gate(claim, by_id, state_ref, local)
        if reason:
            _skip(skipped, claim_id, semantic, reason, claim.get("withdrawal_reason"))
            continue
        evidence = _evidence_refs(claim)
        if semantic == "caption":
            produced = _compile_caption(raw_layer, claim, style_preset, evidence, state_ref["source_pts_seconds"])
        elif semantic == "time_band":
            produced = _compile_time_band(raw_layer, claim, style_preset, evidence, state_ref["source_pts_seconds"])
        elif semantic == "corridor":
            if claim.get("status") == "degraded" or claim.get("display_policy") == "show_with_limit":
                _skip(skipped, claim.get("claim_id"), semantic, "LIMITED_CLAIM_GROUND_WITHDRAWN")
                produced = []
            else:
                produced = _compile_corridor(raw_layer, claim, frame_state, camera["status"], matrix, source_unit, masks, style_preset, evidence, state_ref["source_pts_seconds"], skipped, state_ref, local)
        else:
            produced = _compile_role(
                raw_layer, claim, frame_state, camera["status"], matrix, source_unit,
                identity, masks, width, height, style_preset, evidence,
                state_ref["source_pts_seconds"], skipped,
                ground_allowed=claim.get("status") == "active" and claim.get("display_policy") == "show",
            )
        layers.extend(produced)

    # Duplicate IDs are a compiler defect or malicious input; fail rather than rename.
    ids = [layer["layer_id"] for layer in layers]
    if len(ids) != len(set(ids)):
        _error("DUPLICATE_LAYER_ID", "visual_spec.layers", "compiled layer ids must be unique")

    hashes = {
        "visual_spec_sha256": canonical_sha256(visual_spec),
        "claim_graph_sha256": canonical_sha256(claim_graph),
        "frame_state_sha256": canonical_sha256(frame_state),
        "camera_mapping_sha256": canonical_sha256(camera_mapping),
    }
    if identity_evidence is not None:
        hashes["identity_evidence_sha256"] = canonical_sha256(identity_evidence)
    if masks:
        hashes["mask_bindings_sha256"] = canonical_sha256(masks)
    spec: dict[str, Any] = {
        "schema_version": GRAPHICS_SCHEMA,
        "run_id": state_ref["run_id"],
        "revision": state_ref["revision"],
        "state_ref": dict(state_ref),
        "source_ref": source,
        "timeline": compiled_timeline,
        "camera": camera,
        "frame": {
            "width_px": width,
            "height_px": height,
            "source_frame_index": state_ref["source_frame_index"],
            "source_pts_seconds": state_ref["source_pts_seconds"],
        },
        "layers": layers,
        "skipped": skipped,
        "bindings": {"identity": identity_binding, "mask_refs": masks},
        "render_config": {"style_preset": style_preset},
        "publication_status": "LOCAL_VALIDATION" if local else "UNPUBLISHED_COMPILED",
        "hashes": hashes,
    }
    spec["hashes"]["graphics_spec_sha256"] = graphics_spec_sha256(spec)
    validate_graphics_spec(spec)
    return spec


__all__ = ["compile_graphics_spec"]
