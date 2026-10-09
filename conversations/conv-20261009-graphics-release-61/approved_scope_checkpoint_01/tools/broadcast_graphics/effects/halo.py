"""Perspective ground halo with broadcast-weight material treatment."""

from __future__ import annotations

import cv2
import numpy as np

from ..geometry import clipped_int_points, resample_closed_polyline
from .common import canvas
from .theme import resolve


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[np.ndarray, dict]:
    height, width = shape_hw
    sampled = resample_closed_polyline(geometry["ground_polygon_px"], max(96, len(geometry["ground_polygon_px"])))
    polygon = clipped_int_points(sampled, width, height)
    scale = max(1.0, width / 1280.0)
    theme = resolve(style)
    out = canvas(shape_hw)

    shadow = canvas(shape_hw)
    shadow_offset = np.array([round(4 * scale), round(8 * scale)], dtype=np.int32)
    cv2.fillPoly(shadow, [polygon + shadow_offset], (0, 0, 0, 150), lineType=cv2.LINE_AA)
    shadow = cv2.GaussianBlur(shadow, (0, 0), sigmaX=9 * scale, sigmaY=7 * scale)
    out = np.maximum(out, shadow)

    glow = canvas(shape_hw)
    edge_color = theme["edge_bgra"]
    cv2.polylines(glow, [polygon], True, edge_color, max(2, round(13 * scale)), cv2.LINE_AA)
    glow = cv2.GaussianBlur(glow, (0, 0), sigmaX=8 * scale, sigmaY=8 * scale)
    out = np.maximum(out, glow)

    face = theme["face_bgra"]
    cv2.fillPoly(out, [polygon], face, lineType=cv2.LINE_AA)
    cv2.polylines(out, [polygon], True, (18, 22, 92, 235), max(2, round(10 * scale)), cv2.LINE_AA)
    cv2.polylines(out, [polygon], True, edge_color, max(2, round(6 * scale)), cv2.LINE_AA)

    # Two independently phased white segmented rings make the ellipse legible
    # over parquet without turning it into a flat UI outline.
    segments = 0
    n = len(polygon)
    inner_center = np.mean(sampled, axis=0)
    inner = np.rint(inner_center + (sampled - inner_center) * 0.79).astype(np.int32)
    for ring, phase, on, off, thickness in (
        (polygon, 0, 10, 7, max(2, round(3.2 * scale))),
        (inner, 5, 7, 10, max(1, round(2.0 * scale))),
    ):
        index = phase
        while index < n + phase:
            indices = np.arange(index, min(index + on + 1, n + phase)) % n
            cv2.polylines(out, [ring[indices]], False, (248, 248, 250, 245), thickness, cv2.LINE_AA)
            segments += 1
            index += on + off

    # Directional highlight on the camera-facing upper-left rim.
    highlight_idx = np.arange(int(n * 0.53), int(n * 0.78)) % n
    cv2.polylines(out, [polygon[highlight_idx]], False, (255, 238, 222, 220), max(1, round(2 * scale)), cv2.LINE_AA)
    return out, {"sample_count": int(len(sampled)), "white_arc_segments": segments, "material": "broadcast_ground_halo_v2"}

