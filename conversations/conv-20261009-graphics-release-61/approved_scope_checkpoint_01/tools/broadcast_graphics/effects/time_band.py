"""Source/presentation time band for auditable freeze and resume moments."""

from __future__ import annotations

import cv2
import numpy as np

from .common import canvas, measure_text, put_text_px


def render(shape_hw: tuple[int, int], geometry: dict, style: dict) -> tuple[np.ndarray, dict]:
    height, width = shape_hw
    segments = list(geometry.get("segments", []))
    if not segments:
        raise ValueError("time band has no segments")
    scale = max(1.0, width / 1280.0)
    margin = round(20 * scale)
    band_w = min(round(360 * scale), width - 2 * margin)
    band_h = round(36 * scale)
    x, y = margin, margin
    out = canvas(shape_hw)
    cv2.rectangle(out, (x, y), (x + band_w, y + band_h), (4, 7, 12, 218), -1, cv2.LINE_AA)
    def duration(item: dict) -> float:
        if "duration" in item:
            return max(0.0, float(item["duration"]))
        values = item.get("range_seconds", [0.0, 0.0])
        return max(0.0, float(values[1]) - float(values[0]))

    total = sum(duration(item) for item in segments) or 1.0
    cursor = x
    colors = {"play": (104, 192, 242, 240), "resume": (104, 192, 242, 240), "freeze": (44, 55, 238, 245), "rewind": (214, 112, 52, 245)}
    for item in segments:
        item_duration = duration(item)
        next_cursor = min(x + band_w, cursor + round(band_w * item_duration / total))
        cv2.rectangle(out, (cursor, y + band_h - round(7 * scale)), (next_cursor, y + band_h), colors.get(str(item.get("mode")), (180, 180, 180, 235)), -1)
        cursor = next_cursor
    first_range = segments[0].get("range_seconds", [0.0, 0.0])
    label = str(geometry.get("text", f"证据前缀 {float(first_range[0]):g}–{float(first_range[1]):g} 秒"))
    font_px = round(16 * scale)
    _, text_h = measure_text(label, font_px)
    put_text_px(out, label, (x + round(13 * scale), y + (band_h - text_h) // 2), font_px, (248, 248, 250, 255))
    return out, {"segment_count": len(segments), "source_presentation_distinct": True}

