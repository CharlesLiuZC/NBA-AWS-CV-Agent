"""HUD-safe identity label with strict verified-identity gating."""

from __future__ import annotations

import cv2
import numpy as np

from ..geometry import finite_point, safe_label_origin
from .common import canvas, measure_text, put_text_px


VERIFIED_IDENTITY_STATES = {"verified", "confirmed", "human_confirmed", "approved"}
ANONYMOUS_LABELS = {"持球人", "接应点", "防守人", "弱侧球员", "进攻球员", "防守球员", "球员", "handler", "receiver", "defender", "player"}


def render(
    shape_hw: tuple[int, int],
    geometry: dict,
    style: dict,
    occupied: list[tuple[int, int, int, int]],
) -> tuple[np.ndarray, dict]:
    identity_state = str(geometry.get("identity_state", "unknown")).lower()
    text = str(geometry.get("text", "")).strip()
    if identity_state not in VERIFIED_IDENTITY_STATES and not (identity_state in {"unknown", "anonymous"} and text in ANONYMOUS_LABELS):
        raise ValueError("follow label name/number requires verified identity; anonymous label must be allowlisted")
    if not text:
        raise ValueError("follow label text is empty")
    anchor = finite_point(geometry["anchor_px"])
    bbox_hint = geometry.get("bbox_hint")
    if isinstance(bbox_hint, (list, tuple)) and len(bbox_hint) == 4:
        x1, y1, x2, _ = map(float, bbox_hint)
        if x2 > x1:
            # Labels follow the upper body while the floor anchor remains a
            # separate compiler fact used by ground effects.
            anchor = ((x1 + x2) * 0.5, y1)
    height, width = shape_hw
    scale = max(1.0, width / 1280.0)
    font_px = round(24 * scale)
    text_w, text_h = measure_text(text, font_px, bold=False)
    box_w = text_w + round(32 * scale)
    box_h = max(round(34 * scale), text_h + round(13 * scale))
    x, y, rect = safe_label_origin(anchor, (box_w, box_h), (width, height), occupied, margin=round(18 * scale))
    occupied.append(rect)

    out = canvas(shape_hw)
    radius = max(3, round(5 * scale))
    cv2.rectangle(out, (x + radius, y), (x + box_w - radius, y + box_h), (5, 7, 10, 232), -1, cv2.LINE_AA)
    cv2.rectangle(out, (x, y + radius), (x + box_w, y + box_h - radius), (5, 7, 10, 232), -1, cv2.LINE_AA)
    cv2.rectangle(out, (x, y), (x + max(4, round(7 * scale)), y + box_h), (38, 45, 232, 255), -1, cv2.LINE_AA)
    cv2.line(out, (x + round(10 * scale), y + box_h - 2), (x + box_w - 3, y + box_h - 2), (222, 225, 232, 190), max(1, round(scale)), cv2.LINE_AA)
    text_y = y + max(1, (box_h - text_h) // 2 - round(scale))
    put_text_px(out, text, (x + round(18 * scale), text_y), font_px, (248, 248, 250, 255))

    ax, ay = map(int, map(round, anchor))
    attachment_x = int(np.clip(ax, x + 10, x + box_w - 10))
    attachment_y = y + box_h if ay > y + box_h else y
    cv2.line(out, (attachment_x, attachment_y), (ax, ay), (244, 246, 250, 205), max(1, round(1.5 * scale)), cv2.LINE_AA)
    return out, {"identity_state": identity_state, "label_rect_xyxy": list(rect), "hud_safe": True, "font_px_at_1280": 24}

