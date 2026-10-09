"""Render explicit human-authored mask geometry to antialiased alpha PNGs."""

from __future__ import annotations

from typing import Mapping, Sequence

from PIL import Image, ImageDraw, ImageFilter


def render_manual_alpha(
    frame_size: tuple[int, int],
    shapes: Sequence[Mapping],
    *,
    supersample: int = 4,
    feather_px: float = 1.25,
) -> Image.Image:
    """Rasterize manual polygons/ellipses; white restores original foreground."""

    width, height = frame_size
    if width <= 0 or height <= 0:
        raise ValueError("frame_size must be positive")
    if supersample < 1:
        raise ValueError("supersample must be >= 1")
    scale = supersample
    alpha = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(alpha)
    for shape in shapes:
        kind = shape.get("kind")
        if kind == "polygon":
            points = shape.get("points") or []
            if len(points) < 3:
                raise ValueError("manual mask polygon requires at least 3 points")
            scaled = [(round(float(x) * scale), round(float(y) * scale)) for x, y in points]
            draw.polygon(scaled, fill=255)
        elif kind == "ellipse":
            box = shape.get("bbox_xyxy") or []
            if len(box) != 4 or float(box[2]) <= float(box[0]) or float(box[3]) <= float(box[1]):
                raise ValueError("manual mask ellipse requires valid bbox_xyxy")
            draw.ellipse(tuple(round(float(value) * scale) for value in box), fill=255)
        else:
            raise ValueError(f"unsupported manual mask shape: {kind!r}")
    if feather_px > 0:
        alpha = alpha.filter(ImageFilter.GaussianBlur(radius=feather_px * scale))
    if scale != 1:
        alpha = alpha.resize((width, height), Image.Resampling.LANCZOS)
    return alpha
