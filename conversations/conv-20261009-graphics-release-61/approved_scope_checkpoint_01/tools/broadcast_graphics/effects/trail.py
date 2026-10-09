"""Observed-history trail that refuses discontinuous or unknown spans."""

from __future__ import annotations

import cv2

from ..geometry import clipped_int_points
from .common import canvas, dashed_polyline


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[np.ndarray, dict]:
    if geometry.get("continuity_ok") is not True:
        raise ValueError("trail continuity is not proven")
    height, width = shape_hw
    points = clipped_int_points(geometry["points_px"], width, height)
    if len(points) < 2:
        raise ValueError("trail needs at least two points")
    scale = max(1.0, width / 1280.0)
    out = canvas(shape_hw)
    cv2.polylines(out, [points], False, (4, 8, 12, 190), max(4, round(7 * scale)), cv2.LINE_AA)
    count = dashed_polyline(out, points, (48, 55, 236, 245), max(2, round(4 * scale)), 18 * scale, 12 * scale)
    cv2.circle(out, tuple(points[-1]), max(3, round(5 * scale)), (245, 247, 252, 245), -1, cv2.LINE_AA)
    return out, {"semantic": "past_observed_history_only", "dash_count": count, "continuity_ok": True}

