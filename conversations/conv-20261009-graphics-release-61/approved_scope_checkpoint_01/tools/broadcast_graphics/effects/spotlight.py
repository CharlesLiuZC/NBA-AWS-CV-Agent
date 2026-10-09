"""Screen-space 2.5D spotlight; it never projects an airborne body through H."""

from __future__ import annotations

import cv2
import numpy as np

from ..geometry import finite_point
from .common import canvas
from .theme import resolve


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[np.ndarray, dict]:
    height, width = shape_hw
    cx, cy = finite_point(geometry["center_px"])
    radius = float(geometry.get("radius_px", max(42.0, width * 0.045)))
    scale = max(1.0, width / 1280.0)
    theme = resolve(style)
    out = canvas(shape_hw)
    yy, xx = np.ogrid[:height, :width]
    rx = max(radius, 1.0)
    ry = max(radius * 0.42, 1.0)
    distance = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
    alpha = np.clip(1.0 - distance, 0.0, 1.0) ** 1.7
    out[:, :, :3] = np.array((235, 245, 255), dtype=np.uint8)
    out[:, :, 3] = np.rint(alpha * float(theme["floor_alpha"])).astype(np.uint8)

    beam = canvas(shape_hw)
    top_y = int(max(0, cy - radius * 4.0))
    floor_y = int(np.clip(cy, 0, height - 1))
    beam_poly = np.array(
        [[cx - radius * 0.28, top_y], [cx + radius * 0.28, top_y], [cx + radius, floor_y], [cx - radius, floor_y]],
        dtype=np.int32,
    )
    cv2.fillConvexPoly(beam, beam_poly, (245, 246, 255, int(theme["beam_alpha"])), cv2.LINE_AA)
    beam = cv2.GaussianBlur(beam, (0, 0), sigmaX=18 * scale, sigmaY=8 * scale)
    out = np.maximum(out, beam)
    return out, {"material": "screen_space_2_5d", "radius_px": radius, "camera_projection_used": False}

