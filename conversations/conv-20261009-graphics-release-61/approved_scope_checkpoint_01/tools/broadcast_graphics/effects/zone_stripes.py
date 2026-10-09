"""Hatched court zone with clipped luminous boundary."""

from __future__ import annotations

import cv2
import numpy as np

from ..geometry import clipped_int_points, polygon_mask
from .common import canvas
from .theme import resolve


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[np.ndarray, dict]:
    height, width = shape_hw
    polygon = clipped_int_points(geometry["polygon_px"], width, height)
    mask = polygon_mask(shape_hw, geometry["polygon_px"])
    scale = max(1.0, width / 1280.0)
    theme = resolve(style)
    out = canvas(shape_hw)
    fill = np.zeros_like(out)
    fill[:, :, :3] = (42, 166, 58)
    fill[:, :, 3] = np.rint(mask.astype(np.float32) / 255.0 * float(theme["zone_fill_alpha"])).astype(np.uint8)
    out = np.maximum(out, fill)

    stripes = canvas(shape_hw)
    spacing = max(18, round(28 * scale))
    thickness = max(2, round(2.5 * scale))
    for intercept in range(-height, width + height, spacing):
        cv2.line(stripes, (intercept, height), (intercept + height, 0), (166, 255, 180, 150), thickness, cv2.LINE_AA)
    stripes[:, :, 3] = cv2.bitwise_and(stripes[:, :, 3], mask)
    out = np.maximum(out, stripes)

    glow = canvas(shape_hw)
    cv2.polylines(glow, [polygon], True, (68, 244, 109, 225), max(3, round(6 * scale)), cv2.LINE_AA)
    blurred = cv2.GaussianBlur(glow, (0, 0), sigmaX=5 * scale, sigmaY=5 * scale)
    out = np.maximum(out, blurred)
    cv2.polylines(out, [polygon], True, (196, 255, 212, 245), max(2, round(3 * scale)), cv2.LINE_AA)
    return out, {"material": "striped_translucent_zone", "stripe_spacing_px": spacing}

