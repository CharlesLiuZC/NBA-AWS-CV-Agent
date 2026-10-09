"""Build source-bound native graphics inputs for an explicit media interval.

This command emits two deliberately separate suites:

* ``manual_corrected`` uses the existing offline-reviewed annotations and
  frame-specific registration.
* ``fully_automatic`` uses only the recorded automatic detector output and
  therefore withholds camera, identity, floor anchors, and person alpha.

Manual states are packaged unchanged. Automatic observations enter only the
existing pipeline_entry -> state_builder writer; no FrameState is constructed
or amended by this module.
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from tools.broadcast_graphics.homography_gate import (  # noqa: E402
    FrameRef,
    HomographyGateConfig,
    evaluate_homography,
)
from tools.broadcast_graphics.mask.manual import render_manual_alpha  # noqa: E402
from tools.broadcast_graphics.mask.sidecar import (  # noqa: E402
    sha256_file,
    subject_ref_sha256,
    validate_mask_sidecar,
)
from tools.broadcast_graphics.media.probe import probe_media  # noqa: E402
from tools.broadcast_graphics.media.segmenter import build_segments  # noqa: E402
from world_model.pipeline_entry import build_worldstate  # noqa: E402


class GoldenInputError(ValueError):
    """Raised when source evidence cannot satisfy an output binding."""


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _write_jsonl(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(
                json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                + "\n"
            )


def _relative(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _evidence_ref(path: Path, pointer: str | None = None) -> str:
    suffix = pointer or ""
    return f"sha256:{sha256_file(path)}:{path.name}{suffix}"


def _find_exact_by_time(rows: Sequence[Mapping[str, Any]], value: float) -> Mapping[str, Any]:
    matches = [row for row in rows if abs(float(row["source_t_s"]) - value) <= 1.0e-9]
    if len(matches) != 1:
        raise GoldenInputError(f"expected one source_t_s={value}, found {len(matches)}")
    return matches[0]


def _extract_frame(
    source_video: Path,
    destination: Path,
    source_frame_index: int,
    *,
    ffmpeg_bin: str,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(source_video),
        "-map",
        "0:v:0",
        "-vf",
        f"select=eq(n\\,{source_frame_index})",
        "-vsync",
        "0",
        "-frames:v",
        "1",
        "-y",
        str(destination),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, timeout=120)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        stderr = getattr(exc, "stderr", b"")
        detail = stderr.decode("utf-8", errors="replace") if isinstance(stderr, bytes) else str(stderr)
        raise GoldenInputError(f"ffmpeg frame extraction failed: {detail.strip()}") from exc
    if not destination.is_file():
        raise GoldenInputError("ffmpeg did not create the requested source frame")


def _state_ref(
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "builder_version": "state-builder-v0.2",
    }


def _normalized_h(matrix: np.ndarray) -> list[list[float]]:
    if matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
        raise GoldenInputError("homography must be finite 3x3")
    denominator = float(matrix[2, 2])
    if abs(denominator) <= 1.0e-12:
        raise GoldenInputError("homography has a zero normalization denominator")
    return (matrix / denominator).astype(float).tolist()


def _manual_camera_mapping(
    manual_path: Path,
    registration_path: Path,
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
    width: int,
    height: int,
) -> dict[str, Any]:
    manual = _json(manual_path)
    registrations = _json(registration_path)
    registration = _find_exact_by_time(registrations, source_pts_seconds)
    px_to_court = np.asarray(manual["court_fit"]["px_to_court_h"], dtype=np.float64)
    anchor_to_target = np.asarray(registration["anchor_to_target_h"], dtype=np.float64)
    court_to_image = anchor_to_target @ np.linalg.inv(px_to_court)
    image_to_court = np.linalg.inv(court_to_image)
    same_frame_holdouts = [
        row
        for row in manual["geometry_validation"]["court_line_holdouts"]
        if abs(float(row["t"]) - source_pts_seconds) <= 1.0e-9
    ]
    if len(same_frame_holdouts) < 2:
        raise GoldenInputError("manual camera mapping lacks same-frame independent holdouts")
    holdout_errors = np.asarray([row["error_px"] for row in same_frame_holdouts], dtype=np.float64)
    diagnostics = registration["diagnostics"]
    state_ref = _state_ref(
        run_id, revision, seg_id, cut_id, source_frame_index, source_pts_seconds
    )
    mapping = {
        "schema_version": "camera_mapping/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "valid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "frame": {"width_px": width, "height_px": height},
        "valid_from_source_pts_seconds": source_pts_seconds,
        "valid_until_source_pts_seconds": source_pts_seconds,
        "H_court_to_image": _normalized_h(court_to_image),
        "H_image_to_court": _normalized_h(image_to_court),
        "source_unit": "court_ft",
        "target_unit": "image_px",
        "provenance_mode": "manual_corrected",
        "temporal_mode": "frame_specific_registration",
        "mapping_age_frames": 0,
        "reproj_err_px": float(diagnostics["registration_reprojection_p95_px"]),
        "reproj_err_scope": "automatic_image_registration_inliers_not_court_holdout",
        "holdout": {
            "count": len(same_frame_holdouts),
            "median_px": float(np.median(holdout_errors)),
            "p95_px": float(np.percentile(holdout_errors, 95)),
            "max_px": float(np.max(holdout_errors)),
            "scope": "same_source_frame_manual_court_line_points",
            "independent_of_fit_points": True,
            "reference_mode": "single_annotator_visible_red_line_center",
        },
        "overall_holdout_summary": manual["geometry_validation"]["court_line_summary"],
        "calibration_ref": {
            "reference_source_pts_seconds": float(manual["court_fit"]["reference_t_s"]),
            "method": manual["court_fit"]["mode"],
        },
        "evidence_refs": [
            _evidence_ref(manual_path, "#/court_fit"),
            _evidence_ref(manual_path, "#/geometry_validation/court_line_holdouts"),
            _evidence_ref(registration_path, f"#/source_t_s={source_pts_seconds}"),
        ],
        "release_scope": "LOCAL_VALIDATION_ONLY",
        "limitations": [
            "Manual four-point reference; not an automatic court-fit result.",
            "Same-broadcast pixel holdout only; no metric-accuracy claim.",
            "Frame-specific mapping must not cross a cut or another source frame.",
        ],
    }
    decision = evaluate_homography(
        mapping,
        FrameRef(run_id, revision, seg_id, source_frame_index, source_pts_seconds, cut_id),
        config=HomographyGateConfig(minimum_holdout_points=2),
    )
    if not decision.valid:
        raise GoldenInputError(f"manual camera mapping failed gate: {decision.reason_codes}")
    mapping["gate_result"] = decision.to_dict()
    return mapping


def _track_at_time(manual: Mapping[str, Any], track_ref: str, source_pts_seconds: float) -> tuple[int, Mapping[str, Any]]:
    knots = manual["tracks"][track_ref]
    matches = [
        (index, knot)
        for index, knot in enumerate(knots)
        if abs(float(knot["t"]) - source_pts_seconds) <= 1.0e-9
    ]
    if len(matches) != 1:
        raise GoldenInputError(f"{track_ref} lacks an exact knot at {source_pts_seconds}")
    return matches[0]


def _render_mask_bundle(
    config_path: Path,
    source_frame_path: Path,
    source_video: Path,
    manual_path: Path,
    output_root: Path,
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
) -> tuple[dict[str, Any], Path, Path]:
    config = _json(config_path)
    manual = _json(manual_path)
    frame = Image.open(source_frame_path).convert("RGB")
    width, height = frame.size
    if [width, height] != [
        config["frame_size"]["width"],
        config["frame_size"]["height"],
    ]:
        raise GoldenInputError("mask config frame size does not match decoded frame")
    frame_index = int(config["source_frame_index"])
    pts = float(config["source_pts_seconds"])
    frame_sha = sha256_file(source_frame_path)
    config_sha = sha256_file(config_path)
    if config.get("source_media_sha256") != sha256_file(source_video) or config.get("source_frame_sha256") != frame_sha:
        raise GoldenInputError("manual mask geometry is not bound to this exact media and decoded source frame")
    manual_sha = sha256_file(manual_path)
    mask_dir = output_root / "manual_corrected" / "masks"
    mask_dir.mkdir(parents=True, exist_ok=True)
    review = dict(config["review"])
    subjects: list[dict[str, Any]] = []
    masks: list[dict[str, Any]] = []
    arrays: list[np.ndarray] = []
    for item in config["masks"]:
        subject_ref = str(item["subject_ref"])
        alpha = render_manual_alpha(
            (width, height), item["shapes"], supersample=4, feather_px=1.25
        )
        slug = re.sub(r"[^a-z0-9]+", "_", subject_ref.lower()).strip("_")
        alpha_path = mask_dir / f"frame{frame_index:06d}_{slug}.png"
        alpha.save(alpha_path, format="PNG", optimize=True)
        array = np.asarray(alpha, dtype=np.uint8)
        nonzero_y, nonzero_x = np.nonzero(array)
        if not nonzero_x.size:
            raise GoldenInputError(f"empty manual alpha for {subject_ref}")
        bbox = [
            int(nonzero_x.min()),
            int(nonzero_y.min()),
            int(nonzero_x.max()) + 1,
            int(nonzero_y.max()) + 1,
        ]
        track_ref = item.get("track_ref")
        court_xy = None
        evidence_refs: list[str]
        if track_ref:
            track_index, knot = _track_at_time(manual, str(track_ref), pts)
            court_xy = [float(value) for value in knot["court_xy_ft"]]
            evidence_refs = [
                f"sha256:{manual_sha}:manual_annotations.json#/tracks/{track_ref}/{track_index}",
                f"sha256:{manual_sha}:manual_annotations.json#/valid_ground_segments/{track_ref}",
            ]
        else:
            evidence_refs = [
                f"sha256:{config_sha}:{config_path.name}#/masks/{len(subjects)}"
            ]
        subject = {
            "subject_ref": subject_ref,
            "identity_state": item["identity_state"],
            "display_label": item.get("display_label"),
            "footpoint_px": item.get("footpoint_px"),
            "footpoint_source": item.get("footpoint_source"),
            "airborne": item.get("airborne"),
            "ground_contact_state": item.get("ground_contact_state", "unknown"),
            "continuity_ok": bool(item.get("continuity_ok", False)),
            "court_xy_ft": court_xy,
            "evidence_refs": evidence_refs,
        }
        subjects.append(subject)
        masks.append(
            {
                "subject_ref": subject_ref,
                "subject_ref_sha256": subject_ref_sha256(subject_ref),
                "role": item["role"],
                "alpha_path": _relative(alpha_path, output_root),
                "sha256": sha256_file(alpha_path),
                "bbox_xyxy": bbox,
                "source_frame_sha256": frame_sha,
                "source_frame_index": frame_index,
                "source_pts_seconds": pts,
                "coverage_ratio": float(np.count_nonzero(array)) / float(array.size),
                "edge_antialias_required": True,
                "alpha_semantics": "0=keep_composite,255=restore_source_frame",
                "review": review,
                "review_status": review.get("review_status", "agent_reviewed_approved"),
                "ground_contact_state": subject["ground_contact_state"],
                "continuity_ok": subject["continuity_ok"],
                "evidence_refs": evidence_refs,
            }
        )
        arrays.append(array)
    sidecar = {
        "schema_version": "nba_mask_sidecar/v1",
        "mode": "manual_corrected",
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "state_ref": _state_ref(run_id, revision, seg_id, cut_id, frame_index, pts),
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "source_media_sha256": sha256_file(source_video),
        "source_frame_sha256": frame_sha,
        "source_pts_seconds": pts,
        "source_frame_index": frame_index,
        "frame_size": {"width": width, "height": height},
        "alpha_contract": {
            "storage": "full_frame_png",
            "pixel_format": "uint8_gray_L",
            "range": [0, 255],
            "semantics": "white restores decoded source pixels over graphics; black preserves composite",
            "bbox_convention": "xyxy, max-exclusive, exact nonzero-alpha extent",
            "automatic_resize": False,
        },
        "subjects": subjects,
        "masks": masks,
        "review_scope": review,
        "limitations": [
            "Single manually corrected keyframe POC.",
            "Agent-reviewed local validation, not verified human approval or independent ground truth.",
            "Not causal online output.",
            "Coarse boundaries are not evidence of automatic segmentation quality.",
        ],
    }
    sidecar_path = output_root / "manual_corrected" / f"mask_sidecar_frame{frame_index}.json"
    _write_json(sidecar_path, sidecar)
    issues = validate_mask_sidecar(
        sidecar,
        output_root,
        expected_source_media_sha256=sidecar["source_media_sha256"],
        expected_source_frame_sha256=frame_sha,
        expected_source_frame_index=frame_index,
        expected_source_pts_seconds=pts,
        expected_frame_size=(width, height),
    )
    if issues:
        raise GoldenInputError(f"generated mask sidecar failed validation: {issues}")
    contact_path = _write_mask_contact(
        frame, config["masks"], arrays, output_root / "manual_corrected", frame_index=frame_index, pts=pts
    )
    combined = np.maximum.reduce(arrays)
    Image.fromarray(combined, "L").save(
        output_root / "manual_corrected" / f"combined_alpha_frame{frame_index}.png",
        format="PNG",
        optimize=True,
    )
    return sidecar, sidecar_path, contact_path


def _write_mask_contact(
    frame: Image.Image,
    definitions: Sequence[Mapping[str, Any]],
    arrays: Sequence[np.ndarray],
    output_dir: Path,
    *, frame_index: int, pts: float,
) -> Path:
    colors = [(0, 255, 255), (255, 128, 0), (255, 0, 255), (0, 160, 255)]
    base = np.asarray(frame, dtype=np.float32)
    combined = base.copy()
    for array, color in zip(arrays, colors):
        opacity = (array.astype(np.float32) / 255.0 * 0.58)[..., None]
        tint = np.empty_like(combined)
        tint[:] = color
        combined = combined * (1.0 - opacity) + tint * opacity
    combined_image = Image.fromarray(np.clip(combined, 0, 255).astype(np.uint8), "RGB")
    font = ImageFont.load_default(size=24)

    def panel(image: Image.Image, label: str, size: tuple[int, int]) -> Image.Image:
        result = image.copy().resize(size, Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(result)
        draw.rectangle((0, 0, min(size[0], 920), 38), fill=(0, 0, 0))
        draw.text((12, 7), label, fill="white", font=font)
        return result

    contact = Image.new("RGB", (2560, 1080), (25, 25, 25))
    contact.paste(panel(frame, f"DECODED SOURCE frame {frame_index} / PTS {pts:.6f} s", (1280, 720)), (0, 0))
    contact.paste(
        panel(combined_image, "MASK CONTACT: colors show restored-source alpha extents", (1280, 720)),
        (1280, 0),
    )
    for index, (item, array, color) in enumerate(zip(definitions, arrays, colors)):
        opacity = (array.astype(np.float32) / 255.0 * 0.70)[..., None]
        tint = np.empty_like(base)
        tint[:] = color
        individual = Image.fromarray(
            np.clip(base * (1.0 - opacity) + tint * opacity, 0, 255).astype(np.uint8),
            "RGB",
        )
        contact.paste(
            panel(
                individual,
                f"{item['role']} | {item['subject_ref']}",
                (640, 360),
            ),
            (index * 640, 720),
        )
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"mask_contact_sheet_frame{frame_index}.png"
    contact.save(path, format="PNG", optimize=True)
    return path


def _manual_identity_and_ground(
    manual_path: Path,
    mask_sidecar: Mapping[str, Any],
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
) -> tuple[dict[str, Any], dict[str, Any]]:
    bindings = []
    ground_entries = []
    for subject in mask_sidecar["subjects"]:
        label = subject.get("display_label")
        jersey_number = label[1:] if isinstance(label, str) and label.startswith("#") else None
        mask_entry = next(
            row for row in mask_sidecar["masks"] if row["subject_ref"] == subject["subject_ref"]
        )
        bindings.append(
            {
                "subject_ref": subject["subject_ref"],
                "track_id": subject["subject_ref"] if jersey_number else None,
                "identity_state": subject["identity_state"],
                "display_name": None,
                "display_label": label,
                "jersey_number": jersey_number,
                "bbox_xyxy_px": mask_entry["bbox_xyxy"],
                "valid_frame_range": [source_frame_index, source_frame_index],
                "evidence_refs": subject["evidence_refs"],
            }
        )
        ground_entries.append(
            {
                "subject_ref": subject["subject_ref"],
                "ground_contact_state": subject["ground_contact_state"],
                "footpoint_px": subject.get("footpoint_px"),
                "court_xy_ft": subject.get("court_xy_ft"),
                "continuity_ok": subject["continuity_ok"],
                "review_status": "agent_reviewed_approved",
                "evidence_refs": subject["evidence_refs"],
            }
        )
    state_ref = _state_ref(
        run_id, revision, seg_id, cut_id, source_frame_index, source_pts_seconds
    )
    identity = {
        "schema_version": "identity_evidence/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "valid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "bindings": bindings,
        "limitations": [
            "Jersey labels only; no player names asserted.",
            "Offline corrected evidence must not be represented as causal online tracking.",
        ],
    }
    ground = {
        "schema_version": "ground_contact_evidence/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "local_validation_only",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "review_status": "agent_reviewed_approved",
        "reviewer": "root",
        "entries": ground_entries,
        "policy": "Unknown or airborne entries cannot produce a floor anchor. This evidence does not amend FrameState.",
    }
    return identity, ground


def _pose_anchor(frame_state: Mapping[str, Any], subject_ref: str) -> list[float]:
    matches = [
        player
        for player in frame_state.get("players") or []
        if player.get("player_id") == subject_ref
    ]
    if len(matches) != 1:
        raise GoldenInputError(f"FrameState lacks unique {subject_ref}")
    pose = matches[0].get("pose") or {}
    points = []
    for name in ("ankle_l", "ankle_r"):
        point = pose.get(name) or {}
        xy = point.get("xy")
        if point.get("visible") is True and isinstance(xy, list) and len(xy) == 2:
            value = np.asarray(xy, dtype=np.float64)
            if np.all(np.isfinite(value)):
                points.append(value)
    if not points:
        raise GoldenInputError(f"FrameState has no visible ankle anchor for {subject_ref}")
    return np.mean(np.stack(points), axis=0).astype(float).tolist()


def _moving_identity_and_focus(
    manual_path: Path,
    frame_state: Mapping[str, Any],
    *,
    observation: Mapping[str, Any],
    observation_path: Path,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
    focus_subjects: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    manual_sha = sha256_file(manual_path)
    observation_sha = sha256_file(observation_path)
    state_ref = _state_ref(
        run_id,
        revision,
        seg_id,
        cut_id,
        source_frame_index,
        source_pts_seconds,
    )
    bindings = []
    focus_rows = []
    for subject in focus_subjects:
        subject_ref, track_ref = subject["subject_ref"], subject["track_ref"]
        if not any(player.get("player_id") == subject_ref for player in frame_state.get("players") or []):
            continue
        label = subject.get("display_label")
        jersey_number = label[1:] if isinstance(label, str) and label.startswith("#") else None
        observation_id = str(track_ref).removeprefix("track_")
        matches = [player for player in observation.get("players") or [] if str(player.get("id")) == observation_id]
        if len(matches) != 1:
            raise GoldenInputError(f"same-frame observation lacks unique {track_ref}")
        raw_bbox = matches[0].get("bbox")
        if not isinstance(raw_bbox, list) or len(raw_bbox) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in raw_bbox) or raw_bbox[2] <= raw_bbox[0] or raw_bbox[3] <= raw_bbox[1]:
            raise GoldenInputError("invalid same-frame observation bbox")
        bbox = [float(value) for value in raw_bbox]
        anchor = _pose_anchor(frame_state, subject_ref)
        keypoints = matches[0].get("kpts17") or []
        if len(keypoints) != 17:
            raise GoldenInputError("same-frame observation has no matching ankle evidence")
        visible_ankles = [np.asarray(k[:2], dtype=np.float64) for k in keypoints[15:17] if len(k) >= 3 and k[2] > 0]
        if not visible_ankles or not np.allclose(np.mean(visible_ankles, axis=0), anchor, rtol=0, atol=1e-6):
            raise GoldenInputError("same-frame observation ankle differs from sole-writer state")
        evidence_refs = [
            f"sha256:{manual_sha}:manual_annotations.json#/tracks/{track_ref}",
            f"sha256:{observation_sha}:{observation_path.name}#/frame={source_frame_index}/id={track_ref}",
            "framestate:v2:state_ref/source_frame_index=" + str(source_frame_index),
        ]
        bindings.append(
            {
                "subject_ref": subject_ref,
                "track_id": subject_ref,
                "identity_state": "confirmed",
                "display_name": None,
                "display_label": label,
                "jersey_number": jersey_number,
                "bbox_xyxy_px": bbox,
                "valid_frame_range": [source_frame_index, source_frame_index],
                "evidence_refs": evidence_refs,
            }
        )
        focus_rows.append(
            {
                "schema_version": "focus_observation/v1",
                "run_id": run_id,
                "revision": revision,
                "state_ref": state_ref,
                "subject_ref": subject_ref,
                "identity_state": "confirmed",
                "display_label": label,
                "bbox_xyxy_px": bbox,
                "anchor_px": anchor,
                "anchor_source": "sole_writer_framestate_visible_ankles",
                "source_frame_index": source_frame_index,
                "source_pts_seconds": source_pts_seconds,
                "health": "tracked",
                "visible": True,
                "provenance_mode": "manual_corrected",
                "temporal_mode": "offline_smoothed",
                "causal_online": False,
                "same_frame_bbox_consumed": True,
                "producer_interpolation_performed": False,
                "upstream_observation_mode": observation.get("observation_mode"),
                "evidence_refs": evidence_refs,
            }
        )
    identity = {
        "schema_version": "identity_evidence/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "valid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "bindings": bindings,
        "limitations": [
            "Bboxes consume existing same-frame observations unchanged; upstream observations were offline-smoothed from sparse manual knots and are not causal live evidence.",
            "Anchors are source-image pose observations, not court-ground claims.",
        ],
    }
    return identity, focus_rows


def _manual_observations(path: Path, indices: Sequence[int], frame_rows: Mapping[int, Mapping[str, Any]], seg_id: str) -> dict[int, Mapping[str, Any]]:
    wanted = set(indices)
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        index = row.get("frame")
        if isinstance(index, bool) or not isinstance(index, int):
            raise GoldenInputError("manual observation frame index is not an integer")
        if index not in wanted:
            continue
        timestamp = row.get("t")
        if index in result or str(row.get("seg_id")) != seg_id or isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)) or not math.isfinite(timestamp) or abs(timestamp - frame_rows[index]["pts_seconds"]) > 5e-7:
            raise GoldenInputError("manual observation source frame/PTS/segment mismatch")
        result[index] = row
    if set(result) != wanted:
        raise GoldenInputError("manual observations lack an exact requested source frame")
    return result


def _manual_timestamp_bridge(state: Mapping[str, Any], row: Mapping[str, Any], *, run_id: str, seg_id: str, media_sha: str, proof_path: Path) -> dict[str, Any] | None:
    ref = state.get("state_ref") or {}
    original = ref.get("source_t_s")
    exact = row["pts_seconds"]
    if state.get("schema_version") != "framestate/v2" or ref.get("run_id") != run_id or str(ref.get("seg_id")) != seg_id or ref.get("source_frame_index") != row["source_frame_index"] or isinstance(original, bool) or not isinstance(original, (int, float)) or not math.isfinite(original):
        raise GoldenInputError("manual sole-writer state disagrees with source/run/segment/time")
    difference = exact - original
    if abs(difference) <= 1e-9:
        return None
    if ref.get("pts") is not None or ref.get("builder_version") != "state-builder-v0.2" or round(exact, 3) != original or abs(difference) > 0.0005:
        raise GoldenInputError("native state has no permitted exact-frame millisecond timestamp bridge")
    proof = _json(proof_path)
    proof_rows = [candidate for candidate in proof.get("frames") or [] if candidate.get("source_frame_index") == row["source_frame_index"]]
    try:
        time_base = Fraction(proof["time_base"])
    except (KeyError, ValueError, TypeError, ZeroDivisionError) as exc:
        raise GoldenInputError("timestamp bridge has no rational probe timebase proof") from exc
    if proof.get("schema_version") != "nba_media_probe_evidence/v1" or proof.get("source_media_sha256") != media_sha or time_base <= 0 or len(proof_rows) != 1:
        raise GoldenInputError("timestamp bridge has no matching media/frame probe proof")
    proof_row = proof_rows[0]
    integer_pts = proof_row.get("pts")
    if isinstance(integer_pts, bool) or not isinstance(integer_pts, int) or proof_row.get("pts_seconds") != exact or float(integer_pts * time_base) != exact:
        raise GoldenInputError("timestamp bridge probe PTS differs from exact source frame")
    return {"method": "ffprobe_exact_frame", "source_frame_index": row["source_frame_index"], "original_source_t_s": original, "exact_source_pts_seconds": exact, "error_seconds": difference, "source_media_sha256": media_sha, "evidence_ref": proof_path.resolve().as_posix() + f"#/frames/source_frame_index={row['source_frame_index']}", "evidence_sha256": sha256_file(proof_path)}


def _automatic_suite(
    automatic_path: Path,
    source_video: Path,
    source_frame_path: Path,
    output_root: Path,
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    detector_seg_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
    width: int,
    height: int,
) -> dict[str, Path]:
    rows = [json.loads(line) for line in automatic_path.read_text(encoding="utf-8").splitlines()]
    matches = [row for row in rows if int(row["frame"]) == source_frame_index]
    if len(matches) != 1:
        raise GoldenInputError(f"automatic input has {len(matches)} rows for frame {source_frame_index}")
    row = matches[0]
    if abs(float(row["t"]) - source_pts_seconds) > 1.0e-9 or row["seg_id"] != detector_seg_id:
        raise GoldenInputError("automatic input frame/PTS/segment binding mismatch")
    state_ref = _state_ref(
        run_id, revision, seg_id, cut_id, source_frame_index, source_pts_seconds
    )
    automatic_sha = sha256_file(automatic_path)
    subjects = []
    focus_candidates = []
    identity_bindings = []
    for player in row["players"]:
        subject_ref = f"track_{player['id']}"
        keypoints = player.get("kpts17") or []
        ankle_proxy = None
        if len(keypoints) >= 17:
            ankles = np.asarray([keypoints[15][:2], keypoints[16][:2]], dtype=np.float64)
            if np.all(np.isfinite(ankles)):
                ankle_proxy = np.mean(ankles, axis=0).astype(float).tolist()
        evidence_refs = [
            f"sha256:{automatic_sha}:{automatic_path.name}#/frame={source_frame_index}/id={player['id']}"
        ]
        subjects.append(
            {
                "subject_ref": subject_ref,
                "identity_state": "unknown",
                "display_label": None,
                "footpoint_px": None,
                "footpoint_source": "automatic_withheld",
                "airborne": None,
                "ground_contact_state": "unknown",
                "continuity_ok": False,
                "evidence_refs": evidence_refs,
            }
        )
        identity_bindings.append(
            {
                "subject_ref": subject_ref,
                "track_id": player["id"],
                "identity_state": "unknown",
                "display_name": None,
                "display_label": None,
                "jersey_number": None,
                "bbox_xyxy_px": [float(value) for value in player["bbox"]],
                "valid_frame_range": [source_frame_index, source_frame_index],
                "evidence_refs": evidence_refs,
            }
        )
        focus_candidates.append(
            {
                "subject_ref": subject_ref,
                "detector_track_id": player["id"],
                "class_observation": player.get("class_name"),
                "bbox_xyxy_px": [float(value) for value in player["bbox"]],
                "confidence": float(player["conf"]),
                "ankle_proxy_px": ankle_proxy,
                "ground_contact_state": "unknown",
                "identity_state": "unknown",
                "display_label": None,
                "usable_as_floor_anchor": False,
                "evidence_refs": evidence_refs,
            }
        )
    automatic_dir = output_root / "fully_automatic"
    camera = {
        "schema_version": "camera_mapping/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "invalid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "frame": {"width_px": width, "height_px": height},
        "valid_from_source_pts_seconds": source_pts_seconds,
        "valid_until_source_pts_seconds": source_pts_seconds,
        "H_court_to_image": None,
        "source_unit": "court_ft",
        "target_unit": "image_px",
        "provenance_mode": "fully_automatic",
        "temporal_mode": "online_candidate_replay",
        "reproj_err_px": None,
        "holdout": {"count": 0, "p95_px": None},
        "reason_codes": [
            "AUTOMATIC_COURT_GATE_FAILED_IN_SOURCE_RUN",
            "NO_VALID_HOMOGRAPHY_EVIDENCE",
        ],
        "evidence_refs": [_evidence_ref(automatic_path)],
    }
    identity = {
        "schema_version": "identity_evidence/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "invalid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "provenance_mode": "fully_automatic",
        "temporal_mode": "online_candidate_replay",
        "bindings": identity_bindings,
        "reason_codes": [
            "AUTOMATIC_IDENTITY_CONTINUITY_FAILED_IN_SOURCE_RUN",
            "TRACK_IDS_ARE_ANONYMOUS_CANDIDATES",
        ],
    }
    focus = {
        "schema_version": "focus_candidates/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "status": "observation_only",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "candidates": focus_candidates,
        "policy": "Detector proximity cannot promote an anonymous candidate to a named focus target.",
    }
    mask_sidecar = {
        "schema_version": "nba_mask_sidecar/v1",
        "mode": "fully_automatic",
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "state_ref": state_ref,
        "provenance_mode": "fully_automatic",
        "temporal_mode": "online_candidate_replay",
        "source_media_sha256": sha256_file(source_video),
        "source_frame_sha256": sha256_file(source_frame_path),
        "source_pts_seconds": source_pts_seconds,
        "source_frame_index": source_frame_index,
        "frame_size": {"width": width, "height": height},
        "alpha_contract": {
            "storage": "full_frame_png",
            "pixel_format": "uint8_gray_L",
            "range": [0, 255],
            "automatic_resize": False,
        },
        "subjects": subjects,
        "masks": [],
        "review_scope": {"status": "unreviewed", "reviewer": None, "reviewed_at": None},
        "withheld_reasons": [
            "AUTOMATIC_PERSON_ALPHA_NOT_RUN_OR_REVIEWED",
            "NO_MASK_MAY_BE_BORROWED_FROM_MANUAL_CORRECTED_SUITE",
        ],
    }
    mask_issues = validate_mask_sidecar(
        mask_sidecar,
        output_root,
        expected_source_media_sha256=sha256_file(source_video),
        expected_source_frame_sha256=sha256_file(source_frame_path),
        expected_source_frame_index=source_frame_index,
        expected_source_pts_seconds=source_pts_seconds,
        expected_frame_size=(width, height),
        require_approved=False,
    )
    if mask_issues:
        raise GoldenInputError(f"automatic empty mask sidecar invalid: {mask_issues}")
    paths = {
        "camera_mapping": automatic_dir / f"camera_mapping_frame{source_frame_index}.json",
        "identity_evidence": automatic_dir / f"identity_evidence_frame{source_frame_index}.json",
        "focus_candidates": automatic_dir / f"focus_candidates_frame{source_frame_index}.json",
        "mask_sidecar": automatic_dir / f"mask_sidecar_frame{source_frame_index}.json",
    }
    _write_json(paths["camera_mapping"], camera)
    _write_json(paths["identity_evidence"], identity)
    _write_json(paths["focus_candidates"], focus)
    _write_json(paths["mask_sidecar"], mask_sidecar)
    manifest = {
        "schema_version": "broadcast_graphics_input_manifest/v1",
        "mode": "fully_automatic",
        "run_id": run_id,
        "revision": revision,
        "state_ref": state_ref,
        "source_media_sha256": sha256_file(source_video),
        "source_frame_sha256": sha256_file(source_frame_path),
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "source_evidence": [_evidence_ref(automatic_path)],
        "inputs": {name: _relative(path, output_root) for name, path in paths.items()},
        "render_policy": "clean_plate_only",
        "release_status": "WITHHELD",
        "withheld_reasons": [
            "CAMERA_MAPPING_INVALID",
            "IDENTITIES_UNKNOWN",
            "GROUND_CONTACT_UNKNOWN",
            "PERSON_ALPHA_UNAVAILABLE",
        ],
        "manual_evidence_refs": [],
        "worldstate_write": False,
        "state_packaging_only": True,
        "state_author": "world_model/state_builder.py",
    }
    manifest_path = automatic_dir / "input_manifest.json"
    _write_json(manifest_path, manifest)
    paths["input_manifest"] = manifest_path
    return paths


def _load_worldstate_frames(
    worldstate_path: Path, source_frame_indices: Sequence[int]
) -> dict[int, dict[str, Any]]:
    wanted = set(source_frame_indices)
    found: dict[int, dict[str, Any]] = {}
    for line in worldstate_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        state_ref = row.get("state_ref") or {}
        frame_index = state_ref.get("source_frame_index")
        if frame_index in wanted:
            if frame_index in found:
                raise GoldenInputError(f"ambiguous sole-writer source frame {frame_index}")
            found[int(frame_index)] = row
    missing = sorted(wanted - set(found))
    if missing:
        raise GoldenInputError(f"sole-writer WorldState lacks frames: {missing}")
    return found


def _build_automatic_worldstate(automatic_path: Path, output_root: Path, *, run_id: str, detector_seg_id: str, frame_rows: Sequence[Mapping[str, Any]], width: int, height: int, canonical_seg_id: int = 0) -> Path:
    """Generate anonymous states through the sole writer, never manual states.

    Raw detector observations stay intact. No events, team/jersey joins, court
    geometry, manual annotations, or approved alpha enter this builder call.
    """
    table = {row["source_frame_index"]: row for row in frame_rows}
    seen: set[int] = set()
    normalized_rows: list[dict[str, Any]] = []
    if isinstance(canonical_seg_id, bool) or not isinstance(canonical_seg_id, int) or canonical_seg_id < 0:
        raise GoldenInputError("canonical builder segment id must be a nonnegative integer")
    for line in automatic_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        index = row.get("frame")
        if isinstance(index, bool) or not isinstance(index, int) or index not in table or index in seen:
            raise GoldenInputError("automatic detector frame missing, duplicated, or outside source PTS table")
        seen.add(index)
        pts = row.get("t")
        if isinstance(pts, bool) or not isinstance(pts, (int, float)) or not math.isfinite(pts) or abs(pts - table[index]["pts_seconds"]) > 1e-6:
            raise GoldenInputError("automatic detector timestamp disagrees with source PTS table")
        if row.get("seg_id") != detector_seg_id:
            raise GoldenInputError("automatic raw detector segment disagrees with requested segment")
        ids: set[int] = set()
        for player in row.get("players", []):
            ident = player.get("id")
            if isinstance(ident, bool) or not isinstance(ident, int) or ident < 0 or ident in ids:
                raise GoldenInputError("automatic detector ID is invalid or duplicated")
            ids.add(ident)
            box = player.get("bbox")
            if not isinstance(box, list) or len(box) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in box) or not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height):
                raise GoldenInputError("automatic detector bbox invalid or out of source frame")
            confidence = player.get("conf")
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
                raise GoldenInputError("automatic detector confidence invalid")
            keypoints = player.get("kpts17")
            if keypoints is not None and (not isinstance(keypoints, list) or len(keypoints) != 17 or any(not isinstance(point, list) or len(point) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point) for point in keypoints)):
                raise GoldenInputError("automatic detector keypoints invalid")
        normalized_rows.append({"frame": index, "t": pts, "seg_id": canonical_seg_id, "players": [{key: player[key] for key in ("id", "bbox", "conf", "kpts17", "class_id", "class_name") if key in player} for player in row.get("players", [])]})
    builder_dir = output_root / "fully_automatic" / "builder_inputs"
    events_path = builder_dir / "unavailable_events.json"
    team_path = builder_dir / "unavailable_team_map.json"
    tracks_path = builder_dir / "tracks.jsonl"
    _write_jsonl(tracks_path, normalized_rows)
    _write_json(events_path, {"events": [], "status": "UNVERIFIED_NO_EVENT_INPUT"})
    _write_json(team_path, {"tracks": {}, "status": "UNKNOWN_NO_IDENTITY_JOIN"})
    out_path = output_root / "fully_automatic" / "sole_writer_worldstate.jsonl"
    build_worldstate(tracks_path, events_path, team_path, out_path, schema="v2", run_id=run_id)
    _write_json(builder_dir / "provenance.json", {
        "writer": "world_model/pipeline_entry.py -> state_builder.py", "schema": "v2",
        "run_id": run_id, "source_detector_sha256": sha256_file(automatic_path),
        "normalized_tracks_sha256": sha256_file(tracks_path),
        "segment_alias": {"raw_detector_seg_id": detector_seg_id, "canonical_integer_seg_id": canonical_seg_id, "mapping_source": "explicit_caller_segment_id"},
        "output_worldstate_sha256": sha256_file(out_path), "manual_evidence_refs": [],
        "limitations": ["Raw candidates include fragmented tracks and possible referee/player class conflicts; no business identity is inferred.", "The existing builder does not establish court position, floor contact, possession, or automatic tracking quality."],
    })
    return out_path


def _source_ref(
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    frame_index: int,
    pts: float,
    width: int,
    height: int,
    media_sha: str,
    frame_sha: str | None,
    timebase: str,
    frame_path: Path | None,
    timestamp_bridge: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    result = {
        "schema_version": "source_ref/v1",
        "run_id": run_id,
        "revision": revision,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "source_frame_index": frame_index,
        "source_pts_seconds": pts,
        "source_t_s": pts,
        "media_id": f"media-{media_sha[:16]}",
        "source_sha256": media_sha,
        "timebase": timebase,
        "frame": {"width_px": width, "height_px": height},
        "publication_status": "LOCAL_VALIDATION",
    }
    if frame_sha is not None:
        result["source_frame_sha256"] = frame_sha
    if frame_path is not None:
        result["decoded_frame_path"] = str(frame_path.resolve())
    if timestamp_bridge is not None:
        result["timestamp_bridge"] = dict(timestamp_bridge)
    return result


def _compiler_mask_refs(
    sidecar: Mapping[str, Any], output_root: Path
) -> list[dict[str, Any]]:
    subjects = {row["subject_ref"]: row for row in sidecar["subjects"]}
    refs: list[dict[str, Any]] = []
    limitations = [str(value) for value in sidecar.get("limitations") or []]
    for entry in sidecar["masks"]:
        subject = subjects[entry["subject_ref"]]
        alpha_path = (output_root / entry["alpha_path"]).resolve()
        ground_state = subject.get("ground_contact_state", "unknown")
        refs.append(
            {
                "schema_version": "nba_mask_sidecar/v1",
                "run_id": sidecar["run_id"],
                "revision": sidecar["revision"],
                "seg_id": sidecar["seg_id"],
                "cut_id": sidecar["cut_id"],
                "source_frame_index": sidecar["source_frame_index"],
                "source_pts_seconds": sidecar["source_pts_seconds"],
                "width_px": sidecar["frame_size"]["width"],
                "height_px": sidecar["frame_size"]["height"],
                "sha256": entry["sha256"],
                "path": str(alpha_path),
                "artifact_relative_path": entry["alpha_path"],
                "subject_ref": entry["subject_ref"],
                "role": entry["role"],
                "review_status": entry["review_status"],
                "reviewer": entry["review"]["reviewer"],
                "provenance_mode": sidecar["provenance_mode"],
                "temporal_mode": sidecar["temporal_mode"],
                "ground_contact_state": ground_state,
                "ground_contact_point_px": (
                    subject.get("footpoint_px") if ground_state == "grounded" else None
                ),
                "continuity_ok": bool(subject.get("continuity_ok", False)),
                "evidence_refs": entry["evidence_refs"],
                "limitations": limitations,
            }
        )
    return refs


def _invalid_withdrawal_camera(
    registration_path: Path,
    manual_path: Path,
    *,
    run_id: str,
    revision: str,
    seg_id: str,
    cut_id: str,
    source_frame_index: int,
    source_pts_seconds: float,
    width: int,
    height: int,
    reason_codes: Sequence[str] = (
        "NO_SAME_FRAME_INDEPENDENT_COURT_HOLDOUT",
        "GROUND_LAYER_WITHHELD",
    ),
) -> dict[str, Any]:
    return {
        "schema_version": "camera_mapping/v1",
        "run_id": run_id,
        "revision": revision,
        "state_ref": _state_ref(
            run_id,
            revision,
            seg_id,
            cut_id,
            source_frame_index,
            source_pts_seconds,
        ),
        "status": "invalid",
        "source_frame_index": source_frame_index,
        "source_pts_seconds": source_pts_seconds,
        "seg_id": seg_id,
        "cut_id": cut_id,
        "frame": {"width_px": width, "height_px": height},
        "valid_from_source_pts_seconds": source_pts_seconds,
        "valid_until_source_pts_seconds": source_pts_seconds,
        "H_court_to_image": None,
        "source_unit": "court_ft",
        "target_unit": "image_px",
        "provenance_mode": "manual_corrected",
        "temporal_mode": "frame_specific_registration",
        "reproj_err_px": None,
        "holdout": {
            "count": 0,
            "p95_px": None,
            "independent_of_fit_points": False,
        },
        "reason_codes": list(reason_codes),
        "evidence_refs": [
            _evidence_ref(registration_path),
            _evidence_ref(manual_path),
        ],
        "release_scope": "LOCAL_VALIDATION_ONLY",
    }


def _write_fixed_suite(
    suite_dir: Path,
    *,
    mode: str,
    run_id: str,
    revision: str,
    frames: Sequence[Mapping[str, Any]],
    release_status: str,
    source_media_sha256: str,
    extra_artifacts: Sequence[Path] = (),
) -> dict[str, Path]:
    suite_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "graphics_inputs": suite_dir / "graphics_inputs.json",
        "worldstate": suite_dir / "worldstate.jsonl",
        "camera_mapping": suite_dir / "camera_mapping.jsonl",
        "source_refs": suite_dir / "source_refs.jsonl",
        "identity_evidence": suite_dir / "identity_evidence.jsonl",
        "mask_refs": suite_dir / "mask_refs.jsonl",
    }
    aggregate = {
        "schema_version": "broadcast_graphics_inputs/v1",
        "mode": mode,
        "run_id": run_id,
        "revision": revision,
        "source_media_sha256": source_media_sha256,
        "frames": [dict(frame) for frame in frames],
        "worldstate_write": False,
        "state_packaging_only": True,
        "state_author": "world_model/state_builder.py",
    }
    _write_json(paths["graphics_inputs"], aggregate)
    _write_jsonl(paths["worldstate"], [frame["frame_state"] for frame in frames])
    _write_jsonl(paths["camera_mapping"], [frame["camera_mapping"] for frame in frames])
    _write_jsonl(paths["source_refs"], [frame["source_ref"] for frame in frames])
    _write_jsonl(
        paths["identity_evidence"],
        [frame["identity_evidence"] for frame in frames if frame.get("identity_evidence") is not None],
    )
    _write_jsonl(
        paths["mask_refs"],
        [ref for frame in frames for ref in frame.get("mask_refs", [])],
    )
    file_rows = []
    for name, path in paths.items():
        file_rows.append(
            {
                "logical_name": name,
                "path": path.name,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    artifact_rows = []
    for path in extra_artifacts:
        if path.is_file():
            artifact_rows.append(
                {
                    "path": str(path.resolve()),
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
    release = {
        "schema_version": "broadcast_graphics_release/v1",
        "mode": mode,
        "run_id": run_id,
        "revision": revision,
        "release_status": release_status,
        "entrypoint": paths["graphics_inputs"].name,
        "source_media_sha256": source_media_sha256,
        "files": file_rows,
        "artifacts": artifact_rows,
        "worldstate_write": False,
    }
    release_path = suite_dir / "release.json"
    _write_json(release_path, release)
    paths["release"] = release_path
    return paths


def prepare(args: argparse.Namespace) -> dict[str, Any]:
    source_video = Path(args.source_video).expanduser().resolve()
    legacy_root = Path(args.legacy_root).expanduser().resolve() if args.legacy_root else None
    def evidence_path(option: str, fallback: str) -> Path:
        value = getattr(args, option)
        if value:
            return Path(value).expanduser().resolve()
        if legacy_root is None:
            raise GoldenInputError(f"--{option.replace('_', '-')} or --legacy-root is required")
        return legacy_root / fallback
    manual_path = evidence_path("manual_annotations", "manual_annotations.json")
    registration_path = evidence_path("camera_registration", "camera_registration/registration.json")
    automatic_path = evidence_path("automatic_tracks", "automatic_tracks_raw.jsonl")
    worldstate_path = evidence_path("worldstate_path", "run/worldstate.jsonl")
    manual_observation_path = evidence_path("manual_track_observations", "run/tracks.jsonl")
    mask_config = Path(args.mask_config).expanduser().resolve()
    output_root = Path(args.output_root).expanduser().resolve()
    if not source_video.is_file():
        raise FileNotFoundError(source_video)
    if not math.isfinite(args.window_start) or not math.isfinite(args.window_end) or args.window_start < 0 or args.window_end < args.window_start:
        raise GoldenInputError("source interval must be finite, nonnegative, and ordered")
    if args.source_frame_index < 0 or args.withdrawal_source_frame_index < 0:
        raise GoldenInputError("source frame indices must be nonnegative")
    try:
        canonical_segment = int(args.seg_id)
    except ValueError as exc:
        raise GoldenInputError("the existing FrameState v2 writer requires a nonnegative integer --seg-id; named source cuts belong in --detector-seg-id") from exc
    if canonical_segment < 0 or str(canonical_segment) != args.seg_id:
        raise GoldenInputError("--seg-id must be a canonical nonnegative integer string")
    moving_frame_indices = list(args.focus_source_frame_indices)
    if not moving_frame_indices or moving_frame_indices != sorted(set(moving_frame_indices)) or args.source_frame_index not in moving_frame_indices or any(v < 0 for v in moving_frame_indices):
        raise GoldenInputError("focus frame indices must be ordered unique source indices containing the primary frame")
    output_root.mkdir(parents=True, exist_ok=True)
    probe = probe_media(source_video, ffprobe_bin=args.ffprobe_bin)
    source_manifest_path = output_root / "media" / "source_manifest.json"
    frame_table_path = output_root / "media" / "source_frame_pts.jsonl"
    _write_json(source_manifest_path, probe["manifest"])
    _write_jsonl(frame_table_path, probe["frames"])
    probe_path = output_root / "media" / "media_probe.json"
    _write_json(probe_path, {"schema_version": "nba_media_probe_evidence/v1", "source_media_sha256": probe["manifest"]["source_media_sha256"], "time_base": probe["manifest"]["video"]["time_base"], "manifest": probe["manifest"], "frames": probe["frames"]})
    frame_index = int(args.source_frame_index)
    try:
        frame_row = next(row for row in probe["frames"] if row["source_frame_index"] == frame_index)
    except StopIteration as exc:
        raise GoldenInputError(f"source frame {frame_index} is absent") from exc
    source_pts_seconds = float(frame_row["pts_seconds"])
    if not math.isfinite(source_pts_seconds):
        raise GoldenInputError("source PTS is not finite")
    config = _json(mask_config)
    if (
        isinstance(config.get("source_frame_index"), bool) or config.get("source_frame_index") != frame_index
        or isinstance(config.get("source_pts_seconds"), bool) or not isinstance(config.get("source_pts_seconds"), (int, float)) or not math.isfinite(config["source_pts_seconds"])
        or abs(config["source_pts_seconds"] - source_pts_seconds) > 1.0e-9
    ):
        raise GoldenInputError("mask config does not match probed frame/PTS")
    source_frame_path = output_root / "source_frames" / f"frame_{frame_index:06d}.png"
    _extract_frame(
        source_video,
        source_frame_path,
        frame_index,
        ffmpeg_bin=args.ffmpeg_bin,
    )
    with Image.open(source_frame_path) as source_frame:
        width, height = source_frame.size
    video = probe["manifest"]["video"]
    if (width, height) != (int(video["width"]), int(video["height"])):
        raise GoldenInputError("decoded frame size does not match probed stream")
    window_rows = [
        row
        for row in probe["frames"]
        if args.window_start - 1.0e-9
        <= float(row["pts_seconds"])
        <= args.window_end + 1.0e-9
    ]
    if not window_rows:
        raise GoldenInputError("golden source window contains no frames")
    segments = build_segments(window_rows, cut_start_frames=args.cut_start_frames, seg_prefix=args.detector_seg_id)
    packaged_indices = [*moving_frame_indices, args.withdrawal_source_frame_index]
    if any(index not in {r["source_frame_index"] for r in window_rows} for index in packaged_indices):
        raise GoldenInputError("focus or withdrawal frame falls outside the configured source interval")
    if len({s.seg_id for s in segments if any(s.contains(index) for index in packaged_indices)}) != 1:
        raise GoldenInputError("focus observations cross a declared cut; prepare each segment independently")
    segments_path = output_root / "media" / "segments.json"
    _write_json(
        segments_path,
        {
            "schema_version": "nba_source_segments/v1",
            "source_media_sha256": probe["manifest"]["source_media_sha256"],
            "index_semantics": "source indices are absolute decoder order; local indices reset per segment",
            "segments": [s.to_dict() for s in segments],
            "cut_evidence_mode": "explicit_caller_frame_indices; automatic_cut_detection_not_run",
            "reset_policy": [
                "focus tracker",
                "homography cache",
                "mask propagation",
                "temporal smoothing",
            ],
        },
    )
    manual_revision = f"{args.revision}-manual"
    automatic_revision = f"{args.revision}-automatic"
    mask_sidecar, mask_sidecar_path, contact_path = _render_mask_bundle(
        mask_config,
        source_frame_path,
        source_video,
        manual_path,
        output_root,
        run_id=args.run_id,
        revision=manual_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
    )
    camera = _manual_camera_mapping(
        manual_path,
        registration_path,
        run_id=args.run_id,
        revision=manual_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
        source_frame_index=frame_index,
        source_pts_seconds=source_pts_seconds,
        width=width,
        height=height,
    )
    identity, ground = _manual_identity_and_ground(
        manual_path,
        mask_sidecar,
        run_id=args.run_id,
        revision=manual_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
        source_frame_index=frame_index,
        source_pts_seconds=source_pts_seconds,
    )
    manual_dir = output_root / "manual_corrected"
    camera_path = manual_dir / f"camera_mapping_frame{frame_index}.json"
    identity_path = manual_dir / f"identity_evidence_frame{frame_index}.json"
    ground_path = manual_dir / f"ground_contact_evidence_frame{frame_index}.json"
    _write_json(camera_path, camera)
    _write_json(identity_path, identity)
    _write_json(ground_path, ground)
    manual_state_ref = _state_ref(
        args.run_id,
        manual_revision,
        args.seg_id,
        args.detector_seg_id,
        frame_index,
        source_pts_seconds,
    )
    manual_manifest = {
        "schema_version": "broadcast_graphics_input_manifest/v1",
        "mode": "manual_corrected",
        "run_id": args.run_id,
        "revision": manual_revision,
        "state_ref": manual_state_ref,
        "source_media_sha256": sha256_file(source_video),
        "source_frame_sha256": sha256_file(source_frame_path),
        "source_frame_index": frame_index,
        "source_pts_seconds": source_pts_seconds,
        "frame": {"width_px": width, "height_px": height},
        "provenance_mode": "manual_corrected",
        "temporal_mode": "offline_smoothed",
        "source_evidence": [
            _evidence_ref(manual_path),
            _evidence_ref(registration_path),
            _evidence_ref(mask_config),
        ],
        "inputs": {
            "camera_mapping": _relative(camera_path, output_root),
            "identity_evidence": _relative(identity_path, output_root),
            "ground_contact_evidence": _relative(ground_path, output_root),
            "mask_sidecar": _relative(mask_sidecar_path, output_root),
            "mask_contact_sheet": _relative(contact_path, output_root),
        },
        "release_status": "LOCAL_VALIDATION_ONLY",
        "review_status": "agent_reviewed_approved",
        "runtime_policy": [
            "Do not amend the legacy FrameState in the renderer.",
            "Compiler must bind the exact run/revision/segment/frame/PTS before consuming evidence.",
            "Floor layers require valid camera plus an accepted ground-contact policy; agent review is not human approval.",
            "Withdrawal observations are explicitly frame-bound in the mask configuration; no airborne status is inferred from alpha approval.",
        ],
        "worldstate_write": False,
    }
    manual_manifest_path = manual_dir / "input_manifest.json"
    _write_json(manual_manifest_path, manual_manifest)
    automatic_paths = _automatic_suite(
        automatic_path,
        source_video,
        source_frame_path,
        output_root,
        run_id=args.run_id,
        revision=automatic_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
        detector_seg_id=args.detector_seg_id,
        source_frame_index=frame_index,
        source_pts_seconds=source_pts_seconds,
        width=width,
        height=height,
    )
    media_sha = sha256_file(source_video)
    withdrawal_frame_index = args.withdrawal_source_frame_index
    packaged_indices = sorted(set([*moving_frame_indices, withdrawal_frame_index]))
    worldstate_frames = _load_worldstate_frames(worldstate_path, packaged_indices)
    timestamp_bridges = {}
    for index, state in worldstate_frames.items():
        row = next(row for row in probe["frames"] if row["source_frame_index"] == index)
        timestamp_bridges[index] = _manual_timestamp_bridge(state, row, run_id=args.run_id, seg_id=args.seg_id, media_sha=media_sha, proof_path=probe_path)
    frame_rows_by_index = {
        int(row["source_frame_index"]): row for row in probe["frames"]
    }
    manual_observations = _manual_observations(manual_observation_path, packaged_indices, frame_rows_by_index, args.seg_id)
    withdrawal_row = frame_rows_by_index[withdrawal_frame_index]
    withdrawal_pts = float(withdrawal_row["pts_seconds"])
    withdrawal_evidence = config.get("withdrawal_observation") or {}
    if withdrawal_evidence.get("source_frame_index") != withdrawal_frame_index or withdrawal_evidence.get("source_pts_seconds") != withdrawal_pts or withdrawal_evidence.get("ground_contact_state") != "airborne" or not withdrawal_evidence.get("subject_ref") or not withdrawal_evidence.get("evidence_refs"):
        raise GoldenInputError("withdrawal requires explicit source-frame airborne observation and evidence refs")
    withdrawal_frame_path = (
        output_root / "source_frames" / f"frame_{withdrawal_frame_index:06d}.png"
    )
    _extract_frame(
        source_video,
        withdrawal_frame_path,
        withdrawal_frame_index,
        ffmpeg_bin=args.ffmpeg_bin,
    )
    withdrawal_camera = _invalid_withdrawal_camera(
        registration_path,
        manual_path,
        run_id=args.run_id,
        revision=manual_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
        source_frame_index=withdrawal_frame_index,
        source_pts_seconds=withdrawal_pts,
        width=width,
        height=height,
        reason_codes=(
            "NO_SAME_FRAME_INDEPENDENT_COURT_HOLDOUT",
            "AIRBORNE_GROUND_ANCHOR_WITHDRAWN",
            "GROUND_LAYER_WITHHELD",
        ),
    )
    withdrawal_camera_path = manual_dir / f"camera_mapping_frame{withdrawal_frame_index}.json"
    _write_json(withdrawal_camera_path, withdrawal_camera)
    withdrawal_ground = {
        "schema_version": "ground_contact_evidence/v1",
        "run_id": args.run_id,
        "revision": manual_revision,
        "state_ref": _state_ref(
            args.run_id,
            manual_revision,
            args.seg_id,
            args.detector_seg_id,
            withdrawal_frame_index,
            withdrawal_pts,
        ),
        "status": "local_validation_only",
        "source_frame_index": withdrawal_frame_index,
        "source_pts_seconds": withdrawal_pts,
        "review_status": "agent_reviewed_approved",
        "reviewer": "root",
        "entries": [
            {
                "subject_ref": withdrawal_evidence["subject_ref"],
                "ground_contact_state": "airborne",
                "footpoint_px": None,
                "court_xy_ft": None,
                "continuity_ok": True,
                "evidence_refs": withdrawal_evidence["evidence_refs"],
            }
        ],
        "policy": "Airborne observation withdraws the floor anchor; it does not synthesize a replacement court point or amend FrameState.",
    }
    withdrawal_ground_path = manual_dir / f"ground_contact_evidence_frame{withdrawal_frame_index}.json"
    _write_json(withdrawal_ground_path, withdrawal_ground)
    compiler_mask_refs = _compiler_mask_refs(mask_sidecar, output_root)
    manual_frames: list[dict[str, Any]] = []
    focus_rows: list[dict[str, Any]] = []
    moving_identity_docs: dict[int, dict[str, Any]] = {}
    for moving_index in packaged_indices:
        moving_pts = float(frame_rows_by_index[moving_index]["pts_seconds"])
        moving_identity, frame_focus_rows = _moving_identity_and_focus(
            manual_path,
            worldstate_frames[moving_index],
            observation=manual_observations[moving_index],
            observation_path=manual_observation_path,
            run_id=args.run_id,
            revision=manual_revision,
            seg_id=args.seg_id,
            cut_id=args.detector_seg_id,
            source_frame_index=moving_index,
            source_pts_seconds=moving_pts,
            focus_subjects=[item for item in config["masks"] if item.get("track_ref") and item.get("identity_state") == "confirmed"],
        )
        moving_identity_docs[moving_index] = moving_identity
        focus_rows.extend(frame_focus_rows)
        moving_camera = camera if moving_index == frame_index else withdrawal_camera if moving_index == withdrawal_frame_index else _invalid_withdrawal_camera(
            registration_path,
            manual_path,
            run_id=args.run_id,
            revision=manual_revision,
            seg_id=args.seg_id,
            cut_id=args.detector_seg_id,
            source_frame_index=moving_index,
            source_pts_seconds=moving_pts,
            width=width,
            height=height,
            reason_codes=(
                "NO_EXACT_FRAME_CAMERA_MAPPING_WITH_INDEPENDENT_HOLDOUT",
                "GROUND_LAYER_WITHHELD_LABEL_LAYER_MAY_CONTINUE",
            ),
        )
        decoded_path = source_frame_path if moving_index == frame_index else withdrawal_frame_path if moving_index == withdrawal_frame_index else None
        decoded_sha = sha256_file(decoded_path) if decoded_path is not None else None
        manual_frames.append(
            {
                "source_frame_index": moving_index,
                "source_pts_seconds": moving_pts,
                "frame_state": worldstate_frames[moving_index],
                "camera_mapping": moving_camera,
                "source_ref": _source_ref(
                    run_id=args.run_id,
                    revision=manual_revision,
                    seg_id=args.seg_id,
                    cut_id=args.detector_seg_id,
                    frame_index=moving_index,
                    pts=moving_pts,
                    width=width,
                    height=height,
                    media_sha=media_sha,
                    frame_sha=decoded_sha,
                    timebase=video["time_base"],
                    frame_path=decoded_path,
                    timestamp_bridge=timestamp_bridges[moving_index],
                ),
                "identity_evidence": moving_identity,
                "mask_refs": compiler_mask_refs if moving_index == frame_index else [],
            }
        )
    focus_path = manual_dir / f"focus_track_frames{moving_frame_indices[0]}_{moving_frame_indices[-1]}.jsonl"
    _write_jsonl(focus_path, focus_rows)
    manual_release_paths = _write_fixed_suite(
        manual_dir,
        mode="manual_corrected",
        run_id=args.run_id,
        revision=manual_revision,
        frames=manual_frames,
        release_status="LOCAL_VALIDATION_ONLY",
        source_media_sha256=media_sha,
        extra_artifacts=[
            mask_sidecar_path,
            contact_path,
            focus_path,
            ground_path,
            withdrawal_ground_path,
            source_frame_path,
            withdrawal_frame_path,
            probe_path,
            manual_observation_path,
            worldstate_path,
            *[(output_root / entry["alpha_path"]).resolve() for entry in mask_sidecar["masks"]],
        ],
    )
    auto_camera = _json(automatic_paths["camera_mapping"])
    auto_identity = _json(automatic_paths["identity_evidence"])
    auto_source_ref = _source_ref(
        run_id=args.run_id,
        revision=automatic_revision,
        seg_id=args.seg_id,
        cut_id=args.detector_seg_id,
        frame_index=frame_index,
        pts=source_pts_seconds,
        width=width,
        height=height,
        media_sha=media_sha,
        frame_sha=sha256_file(source_frame_path),
        timebase=video["time_base"],
        frame_path=source_frame_path,
    )
    automatic_worldstate_path = _build_automatic_worldstate(automatic_path, output_root, run_id=args.run_id, detector_seg_id=args.detector_seg_id, frame_rows=probe["frames"], width=width, height=height, canonical_seg_id=canonical_segment)
    automatic_frames = _load_worldstate_frames(automatic_worldstate_path, [frame_index])
    automatic_release_paths = _write_fixed_suite(
        output_root / "fully_automatic",
        mode="fully_automatic",
        run_id=args.run_id,
        revision=automatic_revision,
        frames=[
            {
                "source_frame_index": frame_index,
                "source_pts_seconds": source_pts_seconds,
                "frame_state": automatic_frames[frame_index],
                "camera_mapping": auto_camera,
                "source_ref": auto_source_ref,
                "identity_evidence": auto_identity,
                "mask_refs": [],
            }
        ],
        release_status="WITHHELD",
        source_media_sha256=media_sha,
        extra_artifacts=[
            automatic_paths["focus_candidates"],
            automatic_paths["mask_sidecar"],
            source_frame_path,
            automatic_worldstate_path,
            output_root / "fully_automatic" / "builder_inputs" / "provenance.json",
            probe_path,
        ],
    )
    manual_manifest["inputs"].update(
        {
            "graphics_inputs": _relative(manual_release_paths["graphics_inputs"], output_root),
            "release": _relative(manual_release_paths["release"], output_root),
            "focus_track": _relative(focus_path, output_root),
            "withdrawal_camera": _relative(withdrawal_camera_path, output_root),
            "withdrawal_ground_contact": _relative(withdrawal_ground_path, output_root),
            "withdrawal_source_frame": _relative(withdrawal_frame_path, output_root),
        }
    )
    _write_json(manual_manifest_path, manual_manifest)
    automatic_manifest = _json(automatic_paths["input_manifest"])
    automatic_manifest["inputs"].update(
        {
            "graphics_inputs": _relative(automatic_release_paths["graphics_inputs"], output_root),
            "release": _relative(automatic_release_paths["release"], output_root),
            "sole_writer_worldstate": _relative(automatic_worldstate_path, output_root),
            "builder_provenance": "fully_automatic/builder_inputs/provenance.json",
        }
    )
    _write_json(automatic_paths["input_manifest"], automatic_manifest)
    index = {
        "schema_version": "broadcast_graphics_inputs_index/v1",
        "source_media_sha256": sha256_file(source_video),
        "source_frame_sha256": sha256_file(source_frame_path),
        "source_frame_index": frame_index,
        "source_pts_seconds": source_pts_seconds,
        "media": {
            "source_manifest": _relative(source_manifest_path, output_root),
            "source_frame_pts": _relative(frame_table_path, output_root),
            "media_probe_evidence": _relative(probe_path, output_root),
            "segments": _relative(segments_path, output_root),
            "decoded_source_frame": _relative(source_frame_path, output_root),
        },
        "suites": {
            "manual_corrected": {
                "manifest": _relative(manual_manifest_path, output_root),
                "release": _relative(manual_release_paths["release"], output_root),
                "graphics_inputs": _relative(manual_release_paths["graphics_inputs"], output_root),
            },
            "fully_automatic": {
                "manifest": _relative(automatic_paths["input_manifest"], output_root),
                "release": _relative(automatic_release_paths["release"], output_root),
                "graphics_inputs": _relative(automatic_release_paths["graphics_inputs"], output_root),
            },
        },
        "separation_gate": {
            "manual_evidence_may_enter_automatic_suite": False,
            "automatic_default": "clean_plate_only",
        },
        "worldstate_write": False,
    }
    index_path = output_root / "inputs_index.json"
    _write_json(index_path, index)
    inventory_rows = []
    for path in sorted(output_root.rglob("*")):
        if path.is_file() and path.name != "artifact_inventory.json":
            inventory_rows.append(
                {
                    "path": _relative(path, output_root),
                    "bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
    inventory_path = output_root / "artifact_inventory.json"
    _write_json(
        inventory_path,
        {
            "schema_version": "broadcast_graphics_artifact_inventory/v1",
            "inventory_scope": "all retained local files; inventory inclusion is not release approval; active inputs are selected by inputs_index and each suite release",
            "files": inventory_rows,
        },
    )
    return {
        "inputs_index": str(index_path),
        "manual_manifest": str(manual_manifest_path),
        "manual_mask_sidecar": str(mask_sidecar_path),
        "mask_contact_sheet": str(contact_path),
        "automatic_manifest": str(automatic_paths["input_manifest"]),
        "manual_release": str(manual_release_paths["release"]),
        "manual_graphics_inputs": str(manual_release_paths["graphics_inputs"]),
        "focus_track": str(focus_path),
        "withdrawal_source_frame": str(withdrawal_frame_path),
        "automatic_release": str(automatic_release_paths["release"]),
        "automatic_graphics_inputs": str(automatic_release_paths["graphics_inputs"]),
        "artifact_inventory": str(inventory_path),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-video", required=True)
    parser.add_argument("--legacy-root", help="Convenience root for the four existing evidence inputs")
    parser.add_argument("--manual-annotations")
    parser.add_argument("--camera-registration")
    parser.add_argument("--automatic-tracks")
    parser.add_argument("--worldstate-path")
    parser.add_argument("--manual-track-observations", help="Existing exact-frame offline observations paired to the sole-writer state; no new interpolation")
    parser.add_argument("--mask-config", required=True)
    parser.add_argument("--output-root", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--seg-id", required=True, help="Canonical sole-writer FrameState segment id")
    parser.add_argument("--detector-seg-id", required=True)
    parser.add_argument("--source-frame-index", type=int, required=True)
    parser.add_argument("--focus-source-frame-indices", type=int, nargs="+", required=True)
    parser.add_argument("--withdrawal-source-frame-index", type=int, required=True)
    parser.add_argument("--window-start", type=float, required=True)
    parser.add_argument("--window-end", type=float, required=True)
    parser.add_argument("--cut-start-frames", type=int, nargs="*", default=[])
    parser.add_argument("--ffprobe-bin", default="ffprobe")
    parser.add_argument("--ffmpeg-bin", default="ffmpeg")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    result = prepare(_parser().parse_args(argv))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
