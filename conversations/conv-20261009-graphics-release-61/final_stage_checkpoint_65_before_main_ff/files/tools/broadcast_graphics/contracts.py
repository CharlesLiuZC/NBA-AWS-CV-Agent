"""Strict contracts for evidence-bound broadcast graphics.

The validator deliberately accepts only the renderer's normalized image-pixel
geometry.  It is not a converter and never repairs a malformed specification.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from typing import Any


GRAPHICS_SCHEMA = "nba_graphics_spec/v2"
CAMERA_SCHEMA = "camera_mapping/v1"
IDENTITY_SCHEMA = "identity_evidence/v1"

ALLOWED_STYLE_PRESETS = frozenset({"clean_broadcast_v2", "high_contrast_accessible_v1"})
ALLOWED_STYLE_ROLES = frozenset({"observed", "derived", "scenario", "official", "neutral"})
ALLOWED_LAYER_KINDS = frozenset(
    {"halo", "spotlight", "follow_label", "zone_stripes", "connector", "trail", "caption", "time_band"}
)
ALLOWED_SEMANTIC_TYPES = frozenset({"role_highlight", "corridor", "time_band", "caption"})
ALLOWED_PRESENTATION_MODES = frozenset({"play", "freeze", "rewind", "resume", "preview"})
ALLOWED_IDENTITY_STATES = frozenset({"confirmed", "anonymous", "unknown", "conflict"})
ALLOWED_PUBLICATION_STATES = frozenset({"UNPUBLISHED_COMPILED", "LOCAL_VALIDATION"})
ALLOWED_DIRECTED_RELATIONS = frozenset({"directed_relationship", "observed_motion_prefix"})

_KINDS_BY_SEMANTIC = {
    "role_highlight": frozenset({"halo", "spotlight", "follow_label"}),
    "corridor": frozenset({"zone_stripes", "connector", "trail"}),
    "time_band": frozenset({"time_band"}),
    "caption": frozenset({"caption"}),
}

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,179}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DISALLOWED_TEXT = re.compile(r"(?:<\s*script\b|javascript\s*:|data\s*:\s*text/html|\x00)", re.I)


class GraphicsSpecValidationError(ValueError):
    """A deterministic contract failure with a stable machine code."""

    def __init__(self, code: str, path: str, message: str):
        self.code = code
        self.path = path
        self.message = message
        super().__init__(f"[{code}] {path}: {message}")


def canonical_json_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise GraphicsSpecValidationError("NON_CANONICAL_VALUE", "$", str(exc)) from exc


def canonical_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def graphics_spec_sha256(spec: Mapping[str, Any]) -> str:
    payload = dict(spec)
    hashes = dict(payload.get("hashes") or {})
    hashes.pop("graphics_spec_sha256", None)
    payload["hashes"] = hashes
    return canonical_sha256(payload)


def _fail(code: str, path: str, message: str) -> None:
    raise GraphicsSpecValidationError(code, path, message)


def _mapping(value: Any, path: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        _fail("TYPE", path, "must be an object")
    return value


def _list(value: Any, path: str) -> list[Any]:
    if not isinstance(value, list):
        _fail("TYPE", path, "must be an array")
    return value


def _text(value: Any, path: str, *, max_length: int = 240, identifier: bool = False) -> str:
    if not isinstance(value, str) or not value:
        _fail("TYPE", path, "must be a non-empty string")
    if len(value) > max_length:
        _fail("TEXT_TOO_LONG", path, f"must be <= {max_length} characters")
    if _DISALLOWED_TEXT.search(value) or any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        _fail("UNSAFE_TEXT", path, "contains disallowed executable or control text")
    if identifier and not _SAFE_ID.fullmatch(value):
        _fail("UNSAFE_IDENTIFIER", path, "contains unsupported identifier characters")
    return value


def _number(value: Any, path: str, *, non_negative: bool = False, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        _fail("FINITE_NUMBER", path, "must be a finite number")
    number = float(value)
    if positive and number <= 0:
        _fail("RANGE", path, "must be > 0")
    if non_negative and number < 0:
        _fail("RANGE", path, "must be >= 0")
    return number


def _integer(value: Any, path: str, *, positive: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail("INTEGER", path, "must be an integer")
    if (positive and value <= 0) or (not positive and value < 0):
        _fail("RANGE", path, "is outside the allowed range")
    return value


def _point(value: Any, path: str) -> None:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        _fail("POINT", path, "must contain exactly two coordinates")
    _number(value[0], f"{path}[0]")
    _number(value[1], f"{path}[1]")


def _points(value: Any, path: str, minimum: int) -> None:
    rows = _list(value, path)
    if len(rows) < minimum:
        _fail("POINT_COUNT", path, f"must contain at least {minimum} points")
    for index, point in enumerate(rows):
        _point(point, f"{path}[{index}]")


def _range(value: Any, path: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        _fail("RANGE", path, "must be a two-value array")
    start = _number(value[0], f"{path}[0]", non_negative=True)
    end = _number(value[1], f"{path}[1]", non_negative=True)
    if start > end:
        _fail("RANGE", path, "start must be <= end")
    return start, end


def _ordered_numbers(value: Any, path: str) -> tuple[float, float]:
    if not isinstance(value, list) or len(value) != 2:
        _fail("RANGE", path, "must be a two-value array")
    start = _number(value[0], f"{path}[0]")
    end = _number(value[1], f"{path}[1]")
    if start > end:
        _fail("RANGE", path, "start must be <= end")
    return start, end


def _sha(value: Any, path: str) -> None:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        _fail("SHA256", path, "must be a lowercase 64-character SHA-256")


def _same(value: Any, expected: Any, path: str) -> None:
    if value != expected:
        _fail("BINDING_MISMATCH", path, f"must equal {expected!r}")


def _validate_state_ref(ref: Mapping[str, Any], run_id: str, revision: str) -> tuple[str, int, float]:
    _same(ref.get("run_id"), run_id, "$.state_ref.run_id")
    _same(ref.get("revision"), revision, "$.state_ref.revision")
    seg_id = _text(ref.get("seg_id"), "$.state_ref.seg_id", identifier=True)
    frame = _integer(ref.get("source_frame_index"), "$.state_ref.source_frame_index")
    pts = _number(ref.get("source_pts_seconds"), "$.state_ref.source_pts_seconds", non_negative=True)
    _text(ref.get("builder_version"), "$.state_ref.builder_version", identifier=True)
    if ref.get("cut_id") is not None:
        _text(ref.get("cut_id"), "$.state_ref.cut_id", identifier=True)
    return seg_id, frame, pts


def _validate_geometry(kind: str, geometry: Mapping[str, Any], path: str) -> None:
    keys_by_kind = {
        "halo": {"center_px", "ground_polygon_px", "subject_ref", "airborne"},
        "spotlight": {"center_px", "radius_px", "subject_ref"},
        "follow_label": {"anchor_px", "text", "subject_ref", "identity_state", "bbox_hint"},
        "zone_stripes": {"polygon_px"},
        "connector": {"points_px", "relation_kind", "continuity_ok", "approved_direction", "direction_evidence_ref_ids"},
        "trail": {"points_px", "relation_kind", "continuity_ok"},
        "caption": {"anchor_px", "safe_zone", "text", "text_source"},
        "time_band": {"anchor_px", "safe_zone", "segments"},
    }
    allowed = keys_by_kind[kind]
    unknown = set(geometry) - allowed
    if unknown:
        _fail("GEOMETRY_KEYS", path, f"contains unsupported keys: {sorted(unknown)}")
    if kind == "halo":
        _point(geometry.get("center_px"), f"{path}.center_px")
        _points(geometry.get("ground_polygon_px"), f"{path}.ground_polygon_px", 3)
        _text(geometry.get("subject_ref"), f"{path}.subject_ref", identifier=True)
        if geometry.get("airborne") is not False:
            _fail("GROUND_AIRBORNE", f"{path}.airborne", "ground halo requires airborne=false")
    elif kind == "spotlight":
        _point(geometry.get("center_px"), f"{path}.center_px")
        _number(geometry.get("radius_px"), f"{path}.radius_px", positive=True)
        _text(geometry.get("subject_ref"), f"{path}.subject_ref", identifier=True)
    elif kind == "follow_label":
        _point(geometry.get("anchor_px"), f"{path}.anchor_px")
        _text(geometry.get("text"), f"{path}.text", max_length=120)
        _text(geometry.get("subject_ref"), f"{path}.subject_ref", identifier=True)
        if geometry.get("identity_state") not in ALLOWED_IDENTITY_STATES:
            _fail("ENUM", f"{path}.identity_state", "is not an allowed identity state")
        bbox = geometry.get("bbox_hint")
        if bbox is not None:
            if not isinstance(bbox, list) or len(bbox) != 4:
                _fail("BBOX", f"{path}.bbox_hint", "must be null or [x1,y1,x2,y2]")
            values = [_number(v, f"{path}.bbox_hint[{i}]") for i, v in enumerate(bbox)]
            if values[0] >= values[2] or values[1] >= values[3]:
                _fail("BBOX", f"{path}.bbox_hint", "must have positive width and height")
    elif kind == "zone_stripes":
        _points(geometry.get("polygon_px"), f"{path}.polygon_px", 3)
    elif kind in {"connector", "trail"}:
        _points(geometry.get("points_px"), f"{path}.points_px", 2)
        _text(geometry.get("relation_kind"), f"{path}.relation_kind", identifier=True)
        if not isinstance(geometry.get("continuity_ok"), bool):
            _fail("TYPE", f"{path}.continuity_ok", "must be boolean")
        if "approved_direction" in geometry or "direction_evidence_ref_ids" in geometry:
            if geometry.get("approved_direction") is not True or geometry.get("relation_kind") not in ALLOWED_DIRECTED_RELATIONS or geometry.get("continuity_ok") is not True:
                _fail("DIRECTION_APPROVAL", path, "directed connector requires explicit approval, supported relation and continuity")
            refs = _list(geometry.get("direction_evidence_ref_ids"), f"{path}.direction_evidence_ref_ids")
            for index, ref in enumerate(refs):
                _text(ref, f"{path}.direction_evidence_ref_ids[{index}]", identifier=True)
            if not refs or len(refs) != len(set(refs)):
                _fail("DIRECTION_EVIDENCE", f"{path}.direction_evidence_ref_ids", "requires unique direction evidence refs")
    elif kind == "caption":
        if "anchor_px" in geometry:
            _point(geometry.get("anchor_px"), f"{path}.anchor_px")
        elif geometry.get("safe_zone") not in {"top_left", "top_center", "lower_third", "bottom_center"}:
            _fail("CAPTION_ANCHOR", path, "requires anchor_px or an allowed safe_zone")
        _text(geometry.get("text"), f"{path}.text")
        if geometry.get("text_source") != "claim.allowed_phrases":
            _fail("TEXT_SOURCE", f"{path}.text_source", "caption text must come from claim.allowed_phrases")
    elif kind == "time_band":
        if "anchor_px" in geometry:
            _point(geometry.get("anchor_px"), f"{path}.anchor_px")
        elif geometry.get("safe_zone") not in {"top_left", "top_center", "lower_third", "bottom_center"}:
            _fail("TIME_BAND_ANCHOR", path, "requires anchor_px or an allowed safe_zone")
        segments = _list(geometry.get("segments"), f"{path}.segments")
        if not segments:
            _fail("TIME_BAND_EMPTY", f"{path}.segments", "must not be empty")
        for index, segment in enumerate(segments):
            segment = _mapping(segment, f"{path}.segments[{index}]")
            _text(segment.get("label"), f"{path}.segments[{index}].label", identifier=True)
            _ordered_numbers(segment.get("range_seconds"), f"{path}.segments[{index}].range_seconds")


def validate_graphics_spec(spec: Mapping[str, Any]) -> None:
    """Validate ``nba_graphics_spec/v2`` or raise a deterministic exception."""

    spec = _mapping(spec, "$")
    required = (
        "schema_version", "run_id", "revision", "state_ref", "source_ref", "timeline",
        "camera", "frame", "layers", "skipped", "bindings", "render_config",
        "publication_status", "hashes",
    )
    for key in required:
        if key not in spec:
            _fail("MISSING_FIELD", f"$.{key}", "is required")
    if set(spec) != set(required):
        _fail("TOP_LEVEL_KEYS", "$", f"contains unsupported keys: {sorted(set(spec) - set(required))}")
    _same(spec.get("schema_version"), GRAPHICS_SCHEMA, "$.schema_version")
    run_id = _text(spec.get("run_id"), "$.run_id", identifier=True)
    revision = _text(spec.get("revision"), "$.revision", identifier=True)

    state_ref = _mapping(spec.get("state_ref"), "$.state_ref")
    if set(state_ref) - {"run_id", "revision", "seg_id", "source_frame_index", "source_pts_seconds", "builder_version", "cut_id"}:
        _fail("STATE_REF_KEYS", "$.state_ref", "contains unsupported fields")
    seg_id, source_frame, source_pts = _validate_state_ref(state_ref, run_id, revision)

    source = _mapping(spec.get("source_ref"), "$.source_ref")
    if set(source) - {"media_id", "source_sha256", "seg_id", "source_frame_index", "source_pts_seconds", "timebase"}:
        _fail("SOURCE_REF_KEYS", "$.source_ref", "contains unsupported fields")
    _text(source.get("media_id"), "$.source_ref.media_id", identifier=True)
    _sha(source.get("source_sha256"), "$.source_ref.source_sha256")
    _same(source.get("seg_id"), seg_id, "$.source_ref.seg_id")
    _same(source.get("source_frame_index"), source_frame, "$.source_ref.source_frame_index")
    source_ref_pts = _number(
        source.get("source_pts_seconds"), "$.source_ref.source_pts_seconds", non_negative=True
    )
    _same(source_ref_pts, source_pts, "$.source_ref.source_pts_seconds")

    timeline = _mapping(spec.get("timeline"), "$.timeline")
    if set(timeline) != {"occurrence_id", "presentation_mode", "presentation_pts_seconds", "reveal_stage", "source_pts_seconds", "source_pts_range"}:
        _fail("TIMELINE_KEYS", "$.timeline", "must use only the fixed compiler timeline fields")
    _text(timeline.get("occurrence_id"), "$.timeline.occurrence_id", identifier=True)
    if timeline.get("presentation_mode") not in ALLOWED_PRESENTATION_MODES:
        _fail("ENUM", "$.timeline.presentation_mode", "is not an allowed mode")
    _number(timeline.get("presentation_pts_seconds"), "$.timeline.presentation_pts_seconds", non_negative=True)
    reveal_stage = timeline.get("reveal_stage")
    if isinstance(reveal_stage, bool) or not isinstance(reveal_stage, int) or not 0 <= reveal_stage <= 3:
        _fail("REVEAL_STAGE", "$.timeline.reveal_stage", "must be an integer from 0 through 3")
    timeline_pts = _number(
        timeline.get("source_pts_seconds"), "$.timeline.source_pts_seconds", non_negative=True
    )
    _same(timeline_pts, source_pts, "$.timeline.source_pts_seconds")
    source_range = _range(timeline.get("source_pts_range"), "$.timeline.source_pts_range")
    if not (source_range[0] <= source_pts <= source_range[1]):
        _fail("PTS_OUTSIDE_RANGE", "$.timeline.source_pts_seconds", "must fall inside source_pts_range")

    camera = _mapping(spec.get("camera"), "$.camera")
    camera_keys = {
        "schema_version", "run_id", "revision", "state_ref", "status", "cut_id",
        "source_frame_index", "source_pts_seconds", "frame",
        "valid_from_source_pts_seconds", "valid_until_source_pts_seconds",
        "source_unit", "target_unit", "provenance_mode", "temporal_mode", "content_sha256",
    }
    if set(camera) != camera_keys:
        _fail("CAMERA_KEYS", "$.camera", "must use only the fixed camera binding fields")
    _same(camera.get("schema_version"), CAMERA_SCHEMA, "$.camera.schema_version")
    _same(camera.get("run_id"), run_id, "$.camera.run_id")
    _same(camera.get("revision"), revision, "$.camera.revision")
    if camera.get("status") not in {"valid", "invalid", "stale"}:
        _fail("ENUM", "$.camera.status", "must be valid, invalid, or stale")
    camera_ref = _mapping(camera.get("state_ref"), "$.camera.state_ref")
    for key in ("run_id", "revision", "seg_id", "source_frame_index", "source_pts_seconds"):
        _same(camera_ref.get(key), state_ref.get(key), f"$.camera.state_ref.{key}")
    _same(camera.get("source_frame_index"), source_frame, "$.camera.source_frame_index")
    _same(_number(camera.get("source_pts_seconds"), "$.camera.source_pts_seconds", non_negative=True), source_pts, "$.camera.source_pts_seconds")
    camera_frame = _mapping(camera.get("frame"), "$.camera.frame")
    if set(camera_frame) != {"width_px", "height_px"}:
        _fail("CAMERA_FRAME_KEYS", "$.camera.frame", "must contain width_px and height_px")
    _number(camera.get("valid_from_source_pts_seconds"), "$.camera.valid_from_source_pts_seconds", non_negative=True)
    _number(camera.get("valid_until_source_pts_seconds"), "$.camera.valid_until_source_pts_seconds", non_negative=True)
    if camera.get("source_unit") not in {"court_ft", "court_m"} or camera.get("target_unit") != "image_px":
        _fail("CAMERA_UNITS", "$.camera", "requires explicit court source units and image_px target")
    _text(camera.get("provenance_mode"), "$.camera.provenance_mode", identifier=True)
    _text(camera.get("temporal_mode"), "$.camera.temporal_mode", identifier=True)
    _sha(camera.get("content_sha256"), "$.camera.content_sha256")

    frame = _mapping(spec.get("frame"), "$.frame")
    if set(frame) != {"width_px", "height_px", "source_frame_index", "source_pts_seconds"}:
        _fail("FRAME_KEYS", "$.frame", "must use only fixed frame fields")
    width = _integer(frame.get("width_px"), "$.frame.width_px", positive=True)
    height = _integer(frame.get("height_px"), "$.frame.height_px", positive=True)
    _same(camera_frame.get("width_px"), width, "$.camera.frame.width_px")
    _same(camera_frame.get("height_px"), height, "$.camera.frame.height_px")
    _same(frame.get("source_frame_index"), source_frame, "$.frame.source_frame_index")
    frame_pts = _number(frame.get("source_pts_seconds"), "$.frame.source_pts_seconds", non_negative=True)
    _same(frame_pts, source_pts, "$.frame.source_pts_seconds")

    render = _mapping(spec.get("render_config"), "$.render_config")
    if set(render) != {"style_preset"}:
        _fail("RENDER_CONFIG_KEYS", "$.render_config", "only style_preset is allowed")
    if render.get("style_preset") not in ALLOWED_STYLE_PRESETS:
        _fail("STYLE_PRESET", "$.render_config.style_preset", "is not allowlisted")
    if spec.get("publication_status") not in ALLOWED_PUBLICATION_STATES:
        _fail("PUBLICATION_STATE", "$.publication_status", "compiler cannot claim published status")

    layer_ids: set[str] = set()
    for index, value in enumerate(_list(spec.get("layers"), "$.layers")):
        path = f"$.layers[{index}]"
        layer = _mapping(value, path)
        layer_id = _text(layer.get("layer_id"), f"{path}.layer_id", identifier=True)
        if layer_id in layer_ids:
            _fail("DUPLICATE_LAYER_ID", f"{path}.layer_id", "must be unique")
        layer_ids.add(layer_id)
        kind = layer.get("kind")
        semantic = layer.get("semantic_type")
        if kind not in ALLOWED_LAYER_KINDS:
            _fail("LAYER_KIND", f"{path}.kind", "is not allowlisted")
        if semantic not in ALLOWED_SEMANTIC_TYPES:
            _fail("SEMANTIC_TYPE", f"{path}.semantic_type", "is not frozen VisualSpec semantics")
        if kind not in _KINDS_BY_SEMANTIC[semantic]:
            _fail("SEMANTIC_KIND_MISMATCH", path, f"{kind} is not an appearance for {semantic}")
        expected_layer_keys = {
            "layer_id", "kind", "semantic_type", "claim_id", "coordinate_space", "unit",
            "resolved_geometry", "style", "lifecycle", "evidence_refs",
        }
        if set(layer) != expected_layer_keys:
            _fail("LAYER_KEYS", path, "contains unsupported layer fields")
        _text(layer.get("claim_id"), f"{path}.claim_id", identifier=True)
        _same(layer.get("coordinate_space"), "image_px", f"{path}.coordinate_space")
        _same(layer.get("unit"), "px", f"{path}.unit")
        style = _mapping(layer.get("style"), f"{path}.style")
        if set(style) != {"preset", "role"}:
            _fail("STYLE_KEYS", f"{path}.style", "only preset and role are allowed")
        _same(style.get("preset"), render.get("style_preset"), f"{path}.style.preset")
        if style.get("role") not in ALLOWED_STYLE_ROLES:
            _fail("STYLE_ROLE", f"{path}.style.role", "is not allowlisted")
        lifecycle = _mapping(layer.get("lifecycle"), f"{path}.lifecycle")
        if lifecycle.get("active") is not True or lifecycle.get("withdrawal_reason") is not None:
            _fail("VISIBLE_LIFECYCLE", f"{path}.lifecycle", "visible layers must be active with no withdrawal reason")
        layer_range = _range(lifecycle.get("source_pts_range"), f"{path}.lifecycle.source_pts_range")
        if layer_range[0] < source_range[0] or layer_range[1] > source_range[1]:
            _fail("LIFECYCLE_RANGE", f"{path}.lifecycle.source_pts_range", "must stay inside timeline source range")
        evidence = _list(layer.get("evidence_refs"), f"{path}.evidence_refs")
        if not evidence:
            _fail("EVIDENCE_REQUIRED", f"{path}.evidence_refs", "must not be empty")
        for ev_index, ev in enumerate(evidence):
            ev = _mapping(ev, f"{path}.evidence_refs[{ev_index}]")
            if set(ev) - {"ref_id", "source_kind", "sha256"}:
                _fail("EVIDENCE_KEYS", f"{path}.evidence_refs[{ev_index}]", "contains unsupported evidence fields")
            _text(ev.get("ref_id"), f"{path}.evidence_refs[{ev_index}].ref_id", identifier=True)
            _text(ev.get("source_kind"), f"{path}.evidence_refs[{ev_index}].source_kind", identifier=True)
            if ev.get("sha256") is not None:
                _sha(ev.get("sha256"), f"{path}.evidence_refs[{ev_index}].sha256")
        _validate_geometry(kind, _mapping(layer.get("resolved_geometry"), f"{path}.resolved_geometry"), f"{path}.resolved_geometry")
        geometry = layer["resolved_geometry"]
        if geometry.get("approved_direction") is True:
            if spec.get("publication_status") != "LOCAL_VALIDATION":
                _fail("DIRECTION_LOCAL_ONLY", f"{path}.resolved_geometry", "current direction evidence adapter is local validation only")
            refs = {ref["ref_id"]: ref for ref in evidence}
            for ref_id in geometry["direction_evidence_ref_ids"]:
                ref = refs.get(ref_id)
                if ref is None or ref.get("source_kind") != geometry["relation_kind"] or ref.get("sha256") is None:
                    _fail("DIRECTION_EVIDENCE", f"{path}.evidence_refs", "direction approval must bind typed immutable claim evidence")

    for index, value in enumerate(_list(spec.get("skipped"), "$.skipped")):
        path = f"$.skipped[{index}]"
        row = _mapping(value, path)
        _text(row.get("reason_code"), f"{path}.reason_code", identifier=True)
        if row.get("claim_id") is not None:
            _text(row.get("claim_id"), f"{path}.claim_id", identifier=True)
        if row.get("semantic_type") is not None and row.get("semantic_type") not in ALLOWED_SEMANTIC_TYPES:
            _fail("SEMANTIC_TYPE", f"{path}.semantic_type", "is not allowed")
        if set(row) - {"claim_id", "semantic_type", "reason_code", "detail"}:
            _fail("SKIPPED_KEYS", path, "contains unsupported fields")
        if row.get("detail") is not None:
            _text(row.get("detail"), f"{path}.detail")

    bindings = _mapping(spec.get("bindings"), "$.bindings")
    if set(bindings) != {"identity", "mask_refs"}:
        _fail("BINDING_KEYS", "$.bindings", "must contain identity and mask_refs only")
    identity = _mapping(bindings.get("identity"), "$.bindings.identity")
    if set(identity) != {"status", "content_sha256"}:
        _fail("IDENTITY_BINDING_KEYS", "$.bindings.identity", "contains unsupported fields")
    if identity.get("status") not in {"NOT_AVAILABLE", "valid", "unknown", "conflict", "invalid"}:
        _fail("IDENTITY_STATUS", "$.bindings.identity.status", "is not allowed")
    if identity.get("content_sha256") is None:
        if identity.get("status") != "NOT_AVAILABLE":
            _fail("IDENTITY_HASH", "$.bindings.identity.content_sha256", "may be null only when NOT_AVAILABLE")
    else:
        _sha(identity.get("content_sha256"), "$.bindings.identity.content_sha256")
    masks = _list(bindings.get("mask_refs"), "$.bindings.mask_refs")
    for index, value in enumerate(masks):
        path = f"$.bindings.mask_refs[{index}]"
        mask = _mapping(value, path)
        expected = {
            "mask_ref", "sha256", "subject_ref", "review_status", "provenance_mode",
            "temporal_mode", "ground_contact_state", "ground_contact_point_px",
            "review_evidence_sha256", "source_frame_index", "source_pts_seconds",
            "width_px", "height_px",
        }
        if set(mask) != expected:
            _fail("MASK_BINDING_KEYS", path, "must use only fixed mask binding fields")
        _text(mask.get("mask_ref"), f"{path}.mask_ref", identifier=True)
        _sha(mask.get("sha256"), f"{path}.sha256")
        _same(mask.get("mask_ref"), f"mask:{mask.get('sha256')}", f"{path}.mask_ref")
        _text(mask.get("subject_ref"), f"{path}.subject_ref", identifier=True)
        review = mask.get("review_status")
        if review not in {"human_approved", "agent_reviewed_approved"}:
            _fail("MASK_REVIEW", f"{path}.review_status", "is not allowed")
        if review == "agent_reviewed_approved" and spec.get("publication_status") != "LOCAL_VALIDATION":
            _fail("MASK_REVIEW_BOUNDARY", path, "agent review is local-validation only")
        _text(mask.get("provenance_mode"), f"{path}.provenance_mode", identifier=True)
        _text(mask.get("temporal_mode"), f"{path}.temporal_mode", identifier=True)
        if mask.get("ground_contact_state") not in {"grounded", "airborne", "unknown"}:
            _fail("GROUND_CONTACT_STATE", f"{path}.ground_contact_state", "is not allowed")
        point = mask.get("ground_contact_point_px")
        if mask.get("ground_contact_state") == "grounded" and point is None:
            _fail("GROUND_CONTACT_POINT", f"{path}.ground_contact_point_px", "is required for grounded")
        if point is not None:
            _point(point, f"{path}.ground_contact_point_px")
        _sha(mask.get("review_evidence_sha256"), f"{path}.review_evidence_sha256")
        _same(mask.get("source_frame_index"), source_frame, f"{path}.source_frame_index")
        _same(_number(mask.get("source_pts_seconds"), f"{path}.source_pts_seconds", non_negative=True), source_pts, f"{path}.source_pts_seconds")
        _same(mask.get("width_px"), frame.get("width_px"), f"{path}.width_px")
        _same(mask.get("height_px"), frame.get("height_px"), f"{path}.height_px")
    hashes = _mapping(spec.get("hashes"), "$.hashes")
    for name in (
        "visual_spec_sha256", "claim_graph_sha256", "frame_state_sha256",
        "camera_mapping_sha256", "graphics_spec_sha256",
    ):
        _sha(hashes.get(name), f"$.hashes.{name}")
    expected = graphics_spec_sha256(spec)
    if hashes.get("graphics_spec_sha256") != expected:
        _fail("GRAPHICS_SPEC_HASH", "$.hashes.graphics_spec_sha256", f"must equal recomputed {expected}")


__all__ = [
    "ALLOWED_LAYER_KINDS",
    "ALLOWED_STYLE_PRESETS",
    "GRAPHICS_SCHEMA",
    "GraphicsSpecValidationError",
    "canonical_json_bytes",
    "canonical_sha256",
    "graphics_spec_sha256",
    "validate_graphics_spec",
]
