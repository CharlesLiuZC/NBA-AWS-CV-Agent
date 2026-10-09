"""Deterministic pixel geometry helpers for the native broadcast renderer.

Court-to-image projection belongs to the trusted compiler.  The renderer uses
these helpers only for validating and rasterising already-resolved image-pixel
geometry.  The standalone projection functions exist for compiler-side tests
and never infer a camera mapping.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Iterable, Sequence

import cv2
import numpy as np


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def finite_point(point: Sequence[float]) -> tuple[float, float]:
    if not isinstance(point, (list, tuple, np.ndarray)) or len(point) != 2:
        raise ValueError("point must contain exactly two coordinates")
    x, y = float(point[0]), float(point[1])
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("point coordinates must be finite")
    return x, y


def points_array(points: Iterable[Sequence[float]], *, minimum: int = 1) -> np.ndarray:
    array = np.asarray([finite_point(point) for point in points], dtype=np.float64)
    if array.ndim != 2 or array.shape[1:] != (2,) or len(array) < minimum:
        raise ValueError(f"expected at least {minimum} image-pixel points")
    return array


def sample_court_circle(
    center_xy_ft: Sequence[float], radius_ft: float, samples: int = 96
) -> np.ndarray:
    """Sample a court-plane circle without choosing or applying a camera."""
    cx, cy = finite_point(center_xy_ft)
    radius = float(radius_ft)
    if not math.isfinite(radius) or radius <= 0:
        raise ValueError("radius_ft must be positive and finite")
    if int(samples) < 64:
        raise ValueError("broadcast ground rings require at least 64 samples")
    theta = np.linspace(0.0, 2.0 * math.pi, int(samples), endpoint=False)
    return np.column_stack((cx + radius * np.cos(theta), cy + radius * np.sin(theta)))


def project_points(points_xy: Iterable[Sequence[float]], homography: Sequence[Sequence[float]]) -> np.ndarray:
    """Apply an explicit, finite 3x3 homography to a point set."""
    points = points_array(points_xy)
    matrix = np.asarray(homography, dtype=np.float64)
    if matrix.shape != (3, 3) or not np.isfinite(matrix).all():
        raise ValueError("homography must be a finite 3x3 matrix")
    homogeneous = np.column_stack((points, np.ones(len(points), dtype=np.float64)))
    projected = homogeneous @ matrix.T
    w = projected[:, 2]
    if np.any(np.abs(w) < 1e-9):
        raise ValueError("homography projects a point to infinity")
    result = projected[:, :2] / w[:, None]
    if not np.isfinite(result).all():
        raise ValueError("projection produced a non-finite coordinate")
    return result


def resample_closed_polyline(points: Iterable[Sequence[float]], samples: int = 96) -> np.ndarray:
    polygon = points_array(points, minimum=3)
    if int(samples) < 3:
        raise ValueError("samples must be at least three")
    closed = np.vstack((polygon, polygon[0]))
    segment_lengths = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    perimeter = float(segment_lengths.sum())
    if perimeter < 1e-6:
        raise ValueError("polygon perimeter is degenerate")
    cumulative = np.concatenate(([0.0], np.cumsum(segment_lengths)))
    targets = np.linspace(0.0, perimeter, int(samples), endpoint=False)
    result = np.empty((len(targets), 2), dtype=np.float64)
    for index, target in enumerate(targets):
        segment = min(int(np.searchsorted(cumulative, target, side="right") - 1), len(polygon) - 1)
        length = segment_lengths[segment]
        fraction = 0.0 if length <= 1e-9 else (target - cumulative[segment]) / length
        result[index] = closed[segment] * (1.0 - fraction) + closed[segment + 1] * fraction
    return result


def clipped_int_points(points: Iterable[Sequence[float]], width: int, height: int) -> np.ndarray:
    array = points_array(points, minimum=1)
    array[:, 0] = np.clip(array[:, 0], -2 * width, 3 * width)
    array[:, 1] = np.clip(array[:, 1], -2 * height, 3 * height)
    return np.rint(array).astype(np.int32)


def polygon_mask(shape_hw: tuple[int, int], points: Iterable[Sequence[float]]) -> np.ndarray:
    height, width = int(shape_hw[0]), int(shape_hw[1])
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(mask, [clipped_int_points(points, width, height)], 255, lineType=cv2.LINE_AA)
    return mask


def normalize_alpha(alpha: np.ndarray, shape_hw: tuple[int, int], *, strict_shape: bool = True) -> np.ndarray:
    array = np.asarray(alpha)
    if array.ndim == 3:
        if array.shape[2] == 4:
            array = array[:, :, 3]
        else:
            array = cv2.cvtColor(array, cv2.COLOR_BGR2GRAY)
    if array.ndim != 2:
        raise ValueError("alpha mask must be two-dimensional or an image")
    if array.shape != tuple(shape_hw):
        if strict_shape:
            raise ValueError(f"alpha mask shape {array.shape} does not match frame {tuple(shape_hw)}")
        array = cv2.resize(array, (shape_hw[1], shape_hw[0]), interpolation=cv2.INTER_LINEAR)
    array = array.astype(np.float32)
    if not np.isfinite(array).all():
        raise ValueError("alpha mask contains NaN or infinity")
    maximum = float(array.max(initial=0.0))
    if maximum > 1.0:
        array /= 65535.0 if maximum > 255.0 else 255.0
    return np.clip(array, 0.0, 1.0)


def safe_label_origin(
    anchor_px: Sequence[float],
    box_wh: Sequence[int],
    frame_wh: Sequence[int],
    occupied: list[tuple[int, int, int, int]] | None = None,
    margin: int = 24,
) -> tuple[int, int, tuple[int, int, int, int]]:
    """Place a label in the HUD-safe frame and avoid earlier label boxes."""
    ax, ay = finite_point(anchor_px)
    box_w, box_h = int(box_wh[0]), int(box_wh[1])
    frame_w, frame_h = int(frame_wh[0]), int(frame_wh[1])
    safe_top = max(margin, int(round(frame_h * 0.065)))
    safe_bottom = frame_h - max(margin, int(round(frame_h * 0.075)))
    candidates = [
        (ax - box_w / 2, ay - box_h - 28),
        (ax + 28, ay - box_h / 2),
        (ax - box_w - 28, ay - box_h / 2),
        (ax - box_w / 2, ay + 28),
    ]
    occupied = occupied or []
    best: tuple[int, int, tuple[int, int, int, int]] | None = None
    best_overlap = float("inf")
    for x, y in candidates:
        x = int(np.clip(round(x), margin, max(margin, frame_w - margin - box_w)))
        y = int(np.clip(round(y), safe_top, max(safe_top, safe_bottom - box_h)))
        rect = (x, y, x + box_w, y + box_h)
        overlap = 0
        for ox1, oy1, ox2, oy2 in occupied:
            overlap += max(0, min(rect[2], ox2) - max(rect[0], ox1)) * max(
                0, min(rect[3], oy2) - max(rect[1], oy1)
            )
        if overlap < best_overlap:
            best = (x, y, rect)
            best_overlap = overlap
    assert best is not None
    return best

