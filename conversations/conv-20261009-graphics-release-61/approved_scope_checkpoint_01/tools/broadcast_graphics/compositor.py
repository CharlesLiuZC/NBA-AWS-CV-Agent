"""Deterministic native compositor for trusted ``nba_graphics_spec/v2`` data.

The compositor is intentionally fact-blind: it consumes image-pixel geometry
resolved by the compiler and never reads tracks, court coordinates, camera
homographies, or free-form drawing commands.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Mapping

import cv2
import numpy as np

from .contracts import validate_graphics_spec
from .effects import caption, connector, follow_label, halo, spotlight, time_band, trail, zone_stripes
from .geometry import canonical_sha256, normalize_alpha
from .ledger import build_render_ledger


SCHEMA_VERSION = "nba_graphics_spec/v2"
ALLOWED_KINDS = {
    "halo",
    "spotlight",
    "follow_label",
    "zone_stripes",
    "connector",
    "trail",
    "caption",
    "time_band",
}
GROUND_KINDS = {"halo", "spotlight", "zone_stripes", "connector", "trail"}
FOREGROUND_KINDS = {"follow_label", "caption", "time_band"}
PRESET_Z_ORDER = {
    "zone_stripes": 0,
    "trail": 1,
    "connector": 2,
    "spotlight": 3,
    "halo": 4,
    "follow_label": 5,
    "caption": 6,
    "time_band": 7,
}
REVEAL_STAGE = {
    "halo": 0,
    "spotlight": 0,
    "connector": 1,
    "trail": 1,
    "zone_stripes": 2,
    "follow_label": 2,
    "caption": 3,
    "time_band": 3,
}


@dataclass(frozen=True)
class _MaskRecord:
    subject_ref: str
    alpha: np.ndarray
    review: str


def _uint8_bgr(frame_bgr: np.ndarray) -> np.ndarray:
    frame = np.asarray(frame_bgr)
    if frame.ndim != 3 or frame.shape[2] != 3:
        raise ValueError("frame_bgr must have shape HxWx3")
    if frame.dtype == np.uint8:
        return np.ascontiguousarray(frame)
    if np.issubdtype(frame.dtype, np.integer):
        maximum = float(np.iinfo(frame.dtype).max)
        return np.rint(frame.astype(np.float32) * (255.0 / maximum)).clip(0, 255).astype(np.uint8)
    frame_float = frame.astype(np.float32)
    if not np.isfinite(frame_float).all():
        raise ValueError("source frame raster contains NaN or infinite values")
    if float(frame_float.max(initial=0.0)) <= 1.0:
        frame_float *= 255.0
    return np.rint(frame_float).clip(0, 255).astype(np.uint8)


def _alpha_composite(base_bgr: np.ndarray, overlay_bgra: np.ndarray) -> np.ndarray:
    if overlay_bgra.shape[:2] != base_bgr.shape[:2] or overlay_bgra.shape[2] != 4:
        raise ValueError("effect must return frame-sized BGRA")
    alpha = overlay_bgra[:, :, 3:4].astype(np.float32) / 255.0
    foreground = overlay_bgra[:, :, :3].astype(np.float32)
    background = base_bgr.astype(np.float32)
    return np.rint(foreground * alpha + background * (1.0 - alpha)).clip(0, 255).astype(np.uint8)


def _validate_compiled_spec(spec: Mapping[str, Any]) -> None:
    validate_graphics_spec(spec)
    if spec.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"renderer requires {SCHEMA_VERSION}")
    required = {
        "run_id",
        "revision",
        "state_ref",
        "source_ref",
        "timeline",
        "camera",
        "frame",
        "layers",
        "skipped",
        "bindings",
        "hashes",
        "render_config",
        "publication_status",
    }
    missing = sorted(required - set(spec))
    if missing:
        raise ValueError(f"compiled graphics spec missing keys: {missing}")
    if not isinstance(spec.get("layers"), list):
        raise ValueError("compiled graphics spec layers must be a list")


def _validate_frame_binding(spec: Mapping[str, Any], frame_shape: tuple[int, int, int]) -> None:
    frame = spec.get("frame")
    if not isinstance(frame, Mapping):
        raise ValueError("compiled graphics spec frame must be an object")
    expected_width = frame.get("width_px")
    expected_height = frame.get("height_px")
    if expected_width is None or expected_height is None:
        raise ValueError("compiled graphics spec frame must bind width and height")
    actual_height, actual_width = frame_shape[:2]
    if int(expected_width) != actual_width or int(expected_height) != actual_height:
        raise ValueError(
            f"source raster mismatch: spec={int(expected_width)}x{int(expected_height)} "
            f"frame={actual_width}x{actual_height}"
        )


def _layer_active(layer: Mapping[str, Any], source_pts: float | None, effect_pts: float | None) -> tuple[bool, str | None]:
    lifecycle = layer.get("lifecycle")
    if not isinstance(lifecycle, Mapping):
        return False, "missing_lifecycle"
    if lifecycle.get("active") is not True:
        return False, str(lifecycle.get("withdrawal_reason") or "inactive")
    pts_range = lifecycle.get("source_pts_range")
    if pts_range is not None and source_pts is not None:
        if not isinstance(pts_range, (list, tuple)) or len(pts_range) != 2:
            return False, "invalid_source_pts_range"
        if source_pts < float(pts_range[0]) - 1e-9 or source_pts > float(pts_range[1]) + 1e-9:
            return False, "outside_source_pts_range"
    return True, None


def _extract_masks(
    mask_arrays: Any,
    shape_hw: tuple[int, int],
    graphics_spec: Mapping[str, Any],
) -> tuple[list[_MaskRecord], list[dict]]:
    records: list[_MaskRecord] = []
    rejected: list[dict] = []
    if mask_arrays is None:
        return records, rejected
    if not isinstance(mask_arrays, Mapping):
        raise ValueError("mask_arrays must map subject_ref to alpha or approved mask record")
    frame = graphics_spec["frame"]
    bindings = {
        str(item.get("subject_ref")): item
        for item in graphics_spec.get("bindings", {}).get("mask_refs", [])
        if item.get("subject_ref") is not None
    }
    for subject_ref, value in sorted(mask_arrays.items(), key=lambda item: str(item[0])):
        if not isinstance(value, Mapping):
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_record_required"})
            continue
        binding = bindings.get(str(subject_ref))
        if binding is None:
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_absent_from_graphics_spec_bindings"})
            continue
        review_value = value.get("review", "unreviewed")
        if isinstance(review_value, Mapping):
            review = str(review_value.get("status", "unreviewed"))
        else:
            review = str(review_value)
        alpha_value = value.get("alpha")
        if review.lower() not in {"approved", "human_approved", "reviewed_approved"}:
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_not_approved", "review": review})
            continue
        expected = {
            "sha256": str(binding.get("sha256")),
            "source_frame_index": int(frame["source_frame_index"]),
            "source_pts_seconds": float(frame["source_pts_seconds"]),
            "width_px": int(frame["width_px"]),
            "height_px": int(frame["height_px"]),
        }
        try:
            actual = {
                "sha256": str(value["sha256"]),
                "source_frame_index": int(value["source_frame_index"]),
                "source_pts_seconds": float(value["source_pts_seconds"]),
                "width_px": int(value["width_px"]),
                "height_px": int(value["height_px"]),
            }
        except (KeyError, TypeError, ValueError):
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_binding_metadata_missing"})
            continue
        if not np.isfinite(actual["source_pts_seconds"]):
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_pts_non_finite"})
            continue
        if actual != expected:
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_binding_metadata_mismatch"})
            continue
        if alpha_value is None:
            rejected.append({"subject_ref": str(subject_ref), "reason": "mask_alpha_missing", "review": review})
            continue
        try:
            alpha = normalize_alpha(np.asarray(alpha_value), shape_hw)
        except (TypeError, ValueError) as exc:
            rejected.append({"subject_ref": str(subject_ref), "reason": f"invalid_mask:{exc}", "review": review})
            continue
        records.append(_MaskRecord(str(subject_ref), alpha, review))
    return records, rejected


def _dispatch(
    kind: str,
    shape_hw: tuple[int, int],
    geometry: dict,
    style: dict,
    occupied: list[tuple[int, int, int, int]],
    *,
    direction_approved: bool = False,
) -> tuple[np.ndarray, dict]:
    if kind == "halo":
        return halo.render(shape_hw, geometry, style)
    if kind == "spotlight":
        return spotlight.render(shape_hw, geometry, style)
    if kind == "zone_stripes":
        return zone_stripes.render(shape_hw, geometry, style)
    if kind == "connector":
        return connector.render(shape_hw, geometry, style, direction_approved=direction_approved)
    if kind == "trail":
        return trail.render(shape_hw, geometry, style)
    if kind == "follow_label":
        return follow_label.render(shape_hw, geometry, style, occupied)
    if kind == "caption":
        return caption.render(shape_hw, geometry, style)
    if kind == "time_band":
        return time_band.render(shape_hw, geometry, style)
    raise ValueError(f"unsupported effect kind: {kind}")


def _connector_direction_approved(layer: Mapping[str, Any], spec: Mapping[str, Any]) -> bool:
    """Material permission comes only from the signed compiler evidence binding."""
    geometry = layer.get("resolved_geometry", {})
    relation = geometry.get("relation_kind")
    refs = geometry.get("direction_evidence_ref_ids")
    if (spec.get("publication_status") != "LOCAL_VALIDATION"
            or layer.get("semantic_type") != "corridor" or not layer.get("claim_id")
            or relation not in connector.DIRECTED_RELATIONS
            or geometry.get("approved_direction") is not True
            or not isinstance(refs, list) or not refs or not all(isinstance(ref, str) for ref in refs)
            or len(set(refs)) != len(refs)):
        return False
    evidence = {ref.get("ref_id"): ref for ref in layer.get("evidence_refs", [])}
    for ref_id in refs:
        ref = evidence.get(ref_id, {})
        sha = ref.get("sha256")
        if (ref.get("source_kind") != relation or not isinstance(sha, str)
                or len(sha) != 64 or any(char not in "0123456789abcdef" for char in sha)):
            return False
    return True


def render_frame(
    frame_bgr: np.ndarray,
    graphics_spec: Mapping[str, Any],
    mask_arrays: Mapping[str, Any] | None = None,
) -> tuple[np.ndarray, dict]:
    """Composite one frame and return a deterministic evidence ledger.

    Every mask record must match a compiler binding. Ground effects require
    all declared approved masks to be loaded; missing restoration data cannot
    silently turn a trusted occluded effect into an unoccluded drawing.
    """
    _validate_compiled_spec(graphics_spec)
    original = _uint8_bgr(frame_bgr)
    _validate_frame_binding(graphics_spec, original.shape)
    output = original.copy()
    shape_hw = original.shape[:2]

    frame_info = graphics_spec.get("frame", {})
    timeline = graphics_spec.get("timeline", {})
    source_pts_value = frame_info.get("source_pts_seconds", timeline.get("source_pts_seconds")) if isinstance(frame_info, Mapping) else None
    effect_pts_value = timeline.get("effect_pts_seconds") if isinstance(timeline, Mapping) else None
    reveal_stage = int(timeline.get("reveal_stage", 3)) if isinstance(timeline, Mapping) else 3
    source_pts = None if source_pts_value is None else float(source_pts_value)
    effect_pts = None if effect_pts_value is None else float(effect_pts_value)

    masks, rejected_masks = _extract_masks(mask_arrays, shape_hw, graphics_spec)
    declared_masks = {str(item["subject_ref"]) for item in graphics_spec["bindings"]["mask_refs"]}
    loaded_masks = {record.subject_ref for record in masks}
    ground_masks_valid = bool(declared_masks) and declared_masks == loaded_masks
    occupied: list[tuple[int, int, int, int]] = []
    rendered: list[dict] = []
    withheld: list[dict] = [
        {
            "layer_id": None,
            "reason": str(item.get("reason_code", "compiler_skipped")),
            "claim_id": item.get("claim_id"),
            "semantic_type": item.get("semantic_type"),
        }
        for item in graphics_spec.get("skipped", [])
    ]

    enumerated = list(enumerate(graphics_spec["layers"]))
    ordered = sorted(
        enumerated,
        key=lambda item: (
            PRESET_Z_ORDER.get(str(item[1].get("kind")), 99),
            item[0],
        ),
    )
    ground_count = 0
    foreground_queue: list[tuple[int, Mapping[str, Any]]] = []
    for source_order, layer in ordered:
        layer_id = str(layer.get("layer_id", f"layer-{source_order}"))
        kind = str(layer.get("kind", ""))
        if kind not in ALLOWED_KINDS:
            withheld.append({"layer_id": layer_id, "reason": "kind_not_whitelisted", "kind": kind})
            continue
        if REVEAL_STAGE[kind] > reveal_stage:
            withheld.append({"layer_id": layer_id, "reason": "awaiting_reveal_stage", "kind": kind})
            continue
        if kind in GROUND_KINDS and not ground_masks_valid:
            withheld.append({"layer_id": layer_id, "reason": "APPROVED_MASK_DATA_UNAVAILABLE", "kind": kind})
            continue
        if layer.get("coordinate_space") != "image_px" or layer.get("unit") not in {"px", "pixel", "pixels"}:
            withheld.append({"layer_id": layer_id, "reason": "renderer_requires_resolved_image_px", "kind": kind})
            continue
        active, reason = _layer_active(layer, source_pts, effect_pts)
        if not active:
            withheld.append({"layer_id": layer_id, "reason": reason, "kind": kind})
            continue
        geometry = layer.get("resolved_geometry")
        style = layer.get("style") or {}
        if not isinstance(geometry, dict) or not isinstance(style, dict):
            withheld.append({"layer_id": layer_id, "reason": "missing_resolved_geometry_or_style", "kind": kind})
            continue
        if kind in FOREGROUND_KINDS:
            foreground_queue.append((source_order, layer))
            continue
        try:
            rgba, metrics = _dispatch(kind, shape_hw, geometry, style, occupied,
                                      direction_approved=kind == "connector" and _connector_direction_approved(layer, graphics_spec))
            output = _alpha_composite(output, rgba)
            ground_count += 1
            rendered.append({"layer_id": layer_id, "kind": kind, "phase": "behind_subject", "metrics": metrics})
        except (KeyError, TypeError, ValueError, cv2.error) as exc:
            withheld.append({"layer_id": layer_id, "reason": f"renderer_rejected:{exc}", "kind": kind})

    # Restore the pristine source pixels over every behind-subject effect.  The
    # operation is alpha-aware and therefore preserves hair/limb boundaries.
    combined_alpha = np.zeros(shape_hw, dtype=np.float32)
    for record in masks:
        combined_alpha = 1.0 - (1.0 - combined_alpha) * (1.0 - record.alpha)
    if masks and ground_count:
        alpha3 = combined_alpha[:, :, None]
        output = np.rint(original.astype(np.float32) * alpha3 + output.astype(np.float32) * (1.0 - alpha3)).clip(0, 255).astype(np.uint8)

    for source_order, layer in sorted(foreground_queue, key=lambda item: item[0]):
        layer_id = str(layer.get("layer_id", f"layer-{source_order}"))
        kind = str(layer["kind"])
        try:
            rgba, metrics = _dispatch(kind, shape_hw, layer["resolved_geometry"], layer.get("style") or {}, occupied)
            output = _alpha_composite(output, rgba)
            rendered.append({"layer_id": layer_id, "kind": kind, "phase": "hud", "metrics": metrics})
        except (KeyError, TypeError, ValueError, cv2.error) as exc:
            withheld.append({"layer_id": layer_id, "reason": f"renderer_rejected:{exc}", "kind": kind})

    output_sha = hashlib.sha256(output.tobytes()).hexdigest()
    ledger = build_render_ledger(
        graphics_spec,
        rendered_layers=rendered,
        withheld_layers=withheld,
        output_sha256=output_sha,
        renderer="native_opencv",
        occlusion={
            "mode": "approved_alpha_source_restore" if masks else "none",
            "approved_subject_refs": [record.subject_ref for record in masks],
            "rejected_masks": rejected_masks,
            "combined_coverage_ratio": float(np.mean(combined_alpha > 0.01)) if masks else 0.0,
        },
    )
    return output, ledger

