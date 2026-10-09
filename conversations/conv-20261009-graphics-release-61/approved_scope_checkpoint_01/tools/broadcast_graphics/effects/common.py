"""Shared raster primitives for native RGBA effects."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def canvas(shape_hw: tuple[int, int]) -> np.ndarray:
    return np.zeros((int(shape_hw[0]), int(shape_hw[1]), 4), dtype=np.uint8)


def color_bgra(value: Sequence[int] | None, fallback: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if value is None or not isinstance(value, (list, tuple)) or len(value) not in (3, 4):
        return fallback
    values = [int(np.clip(v, 0, 255)) for v in value]
    if len(values) == 3:
        values.append(fallback[3])
    return tuple(values)  # type: ignore[return-value]


def put_text(
    layer: np.ndarray,
    text: str,
    origin: tuple[int, int],
    scale: float,
    color: tuple[int, int, int, int],
    thickness: int,
) -> None:
    cv2.putText(
        layer,
        str(text),
        origin,
        cv2.FONT_HERSHEY_DUPLEX,
        float(scale),
        color,
        int(thickness),
        lineType=cv2.LINE_AA,
    )


@lru_cache(maxsize=64)
def _font(pixel_size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        Path(r"C:/Windows/Fonts/msyhbd.ttc" if bold else r"C:/Windows/Fonts/msyh.ttc"),
        Path(r"C:/Windows/Fonts/arialbd.ttf" if bold else r"C:/Windows/Fonts/arial.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), max(8, int(pixel_size)))
    return ImageFont.load_default()


def measure_text(text: str, pixel_size: int, *, bold: bool = False, stroke_width: int = 0) -> tuple[int, int]:
    font = _font(int(pixel_size), bold)
    left, top, right, bottom = font.getbbox(str(text), stroke_width=int(stroke_width))
    return right - left, bottom - top


def put_text_px(
    layer: np.ndarray,
    text: str,
    origin: tuple[int, int],
    pixel_size: int,
    color_bgra: tuple[int, int, int, int],
    *,
    bold: bool = False,
    stroke_width: int = 0,
    stroke_bgra: tuple[int, int, int, int] = (0, 0, 0, 0),
) -> None:
    """Draw ClearType-quality text with Microsoft YaHei when available."""
    rgba = cv2.cvtColor(layer, cv2.COLOR_BGRA2RGBA)
    image = Image.fromarray(rgba, mode="RGBA")
    draw = ImageDraw.Draw(image)
    b, g, r, a = color_bgra
    sb, sg, sr, sa = stroke_bgra
    draw.text(
        (int(origin[0]), int(origin[1])),
        str(text),
        font=_font(int(pixel_size), bold),
        fill=(r, g, b, a),
        stroke_width=int(stroke_width),
        stroke_fill=(sr, sg, sb, sa),
    )
    layer[:] = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGBA2BGRA)


def dashed_polyline(
    image: np.ndarray,
    points: np.ndarray,
    color: tuple[int, int, int, int],
    thickness: int,
    dash_px: float,
    gap_px: float,
) -> int:
    drawn = 0
    for p0, p1 in zip(points[:-1], points[1:]):
        vector = p1.astype(np.float64) - p0.astype(np.float64)
        length = float(np.linalg.norm(vector))
        if length <= 1e-6:
            continue
        unit = vector / length
        cursor = 0.0
        while cursor < length:
            end = min(length, cursor + dash_px)
            start_point = np.rint(p0 + unit * cursor).astype(int)
            end_point = np.rint(p0 + unit * end).astype(int)
            cv2.line(image, tuple(start_point), tuple(end_point), color, thickness, cv2.LINE_AA)
            drawn += 1
            cursor += dash_px + gap_px
    return drawn

