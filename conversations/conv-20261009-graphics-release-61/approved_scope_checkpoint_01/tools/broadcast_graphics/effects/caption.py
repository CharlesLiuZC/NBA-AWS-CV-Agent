"""Evidence caption and semantic type chip."""

from __future__ import annotations

import cv2

from ..geometry import finite_point
from .common import canvas, measure_text, put_text_px
from .theme import resolve


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[object, dict]:
    height, width = shape_hw
    text = str(geometry.get("text", "")).strip()
    if not text:
        raise ValueError("caption text is empty")
    if "anchor_px" in geometry:
        anchor = finite_point(geometry["anchor_px"])
    else:
        safe_zone = str(geometry.get("safe_zone", "top_center"))
        anchors = {
            "top_left": (width * 0.27, height * 0.12),
            "top_center": (width * 0.5, height * 0.12),
            "lower_third": (width * 0.5, height * 0.73),
            "bottom_center": (width * 0.5, height * 0.84),
        }
        anchor = anchors.get(safe_zone, anchors["top_center"])
    semantic = str(resolve(style)["semantic_chip"])[:16].upper()
    scale = max(1.0, width / 1280.0)
    font_px = round(24 * scale)
    chip_font_px = round(15 * scale)
    tw, th = measure_text(text, font_px)
    cw, ch = measure_text(semantic, chip_font_px)
    total_w = min(width - round(48 * scale), tw + cw + round(78 * scale))
    box_h = max(round(42 * scale), th + round(17 * scale))
    x = int(max(round(24 * scale), min(anchor[0] - total_w / 2, width - total_w - round(24 * scale))))
    y = int(max(round(height * 0.07), min(anchor[1] - box_h / 2, height - box_h - round(height * 0.08))))
    out = canvas(shape_hw)
    cv2.rectangle(out, (x, y), (x + total_w, y + box_h), (4, 7, 12, 218), -1, cv2.LINE_AA)
    chip_w = cw + round(28 * scale)
    cv2.rectangle(out, (x, y), (x + chip_w, y + box_h), (37, 43, 224, 245), -1, cv2.LINE_AA)
    put_text_px(out, semantic, (x + round(13 * scale), y + (box_h - ch) // 2), chip_font_px, (252, 252, 253, 255))
    put_text_px(out, text, (x + chip_w + round(17 * scale), y + (box_h - th) // 2), font_px, (246, 247, 250, 255))
    return out, {"safe_zone": "lower_third", "semantic_chip": semantic}

