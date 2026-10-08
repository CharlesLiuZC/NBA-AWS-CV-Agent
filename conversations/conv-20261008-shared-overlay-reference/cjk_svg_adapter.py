"""Task-local Windows CJK font adapter for public telestrator SVG output.

The adapter changes only the requested CSS font family. It never changes text
content, layer geometry, claims, or evidence. CairoSVG rasterization remains the
preserved renderer's output path.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
DEPS_DIR = HERE / ".deps"
CAIRO_DLL_DIR = Path(r"C:\Program Files\Tesseract-OCR")
SOURCE_FAMILY = "Noto Sans CJK SC"
ALLOWED_WINDOWS_FAMILIES = frozenset({"Microsoft YaHei", "SimHei", "DengXian", "Noto Sans SC"})

_STYLE_BLOCK = re.compile(r"(?P<open><style(?:\s[^>]*)?>)(?P<body>.*?)(?P<close></style>)", re.I | re.S)
_DLL_HANDLES: list[Any] = []


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _text_signature(svg_text: str) -> list[tuple[tuple[tuple[str, str], ...], str]]:
    root = ET.fromstring(svg_text)
    signature: list[tuple[tuple[tuple[str, str], ...], str]] = []
    for node in root.iter():
        if node.tag.rsplit("}", 1)[-1] == "text":
            signature.append((tuple(sorted(node.attrib.items())), "".join(node.itertext())))
    return signature


def prepare_tasklocal_cairo_runtime() -> None:
    """Expose task-local CairoSVG and the existing native Cairo to this process."""

    if not DEPS_DIR.is_dir():
        raise FileNotFoundError(f"Task-local dependencies are missing: {DEPS_DIR}")
    if str(DEPS_DIR) not in sys.path:
        sys.path.insert(0, str(DEPS_DIR))

    cairo_dll = CAIRO_DLL_DIR / "libcairo-2.dll"
    if not cairo_dll.is_file():
        raise FileNotFoundError(f"Native Cairo is missing: {cairo_dll}")
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    if str(CAIRO_DLL_DIR).casefold() not in {part.casefold() for part in path_parts}:
        os.environ["PATH"] = str(CAIRO_DLL_DIR) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt" and not _DLL_HANDLES:
        _DLL_HANDLES.append(os.add_dll_directory(str(CAIRO_DLL_DIR)))


def adapt_cjk_font_family(
    svg_text: str,
    *,
    target_family: str = "Microsoft YaHei",
) -> tuple[str, dict[str, Any]]:
    """Replace the renderer's unavailable CJK CSS family and prove text is unchanged."""

    if target_family not in ALLOWED_WINDOWS_FAMILIES:
        raise ValueError(f"Unsupported Windows CJK family: {target_family!r}")
    original_signature = _text_signature(svg_text)
    family_pattern = re.compile(rf"(?P<quote>['\"]){re.escape(SOURCE_FAMILY)}(?P=quote)")
    replacement_count = 0

    def replace_style(match: re.Match[str]) -> str:
        nonlocal replacement_count

        def replace_family(family_match: re.Match[str]) -> str:
            nonlocal replacement_count
            replacement_count += 1
            quote = family_match.group("quote")
            return f"{quote}{target_family}{quote}"

        body = family_pattern.sub(replace_family, match.group("body"))
        return match.group("open") + body + match.group("close")

    adapted_svg = _STYLE_BLOCK.sub(replace_style, svg_text)
    if replacement_count == 0:
        raise ValueError(f"No CSS reference to {SOURCE_FAMILY!r} was found")
    adapted_signature = _text_signature(adapted_svg)
    if adapted_signature != original_signature:
        raise ValueError("CJK font adaptation changed SVG text content or text geometry")

    metadata = {
        "schema_version": "cjk_svg_font_adapter.v1",
        "source_family": SOURCE_FAMILY,
        "target_family": target_family,
        "replacement_count": replacement_count,
        "text_node_count": len(original_signature),
        "text_semantics_unchanged": True,
        "original_svg_sha256": _sha256_text(svg_text),
        "adapted_svg_sha256": _sha256_text(adapted_svg),
    }
    return adapted_svg, metadata


def rasterize_svg_with_windows_cjk(
    svg_text: str,
    *,
    png_path: str | Path,
    width: int,
    height: int,
    adapted_svg_path: str | Path | None = None,
    manifest_path: str | Path | None = None,
    target_family: str = "Microsoft YaHei",
) -> dict[str, Any]:
    """Adapt public render_svg output, rasterize it, and return auditable hashes."""

    if isinstance(width, bool) or not isinstance(width, int) or width <= 0:
        raise ValueError("width must be a positive integer")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer")

    adapted_svg, manifest = adapt_cjk_font_family(svg_text, target_family=target_family)
    prepare_tasklocal_cairo_runtime()
    import cairosvg

    output = Path(png_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if adapted_svg_path is not None:
        adapted_output = Path(adapted_svg_path)
        adapted_output.parent.mkdir(parents=True, exist_ok=True)
        adapted_output.write_text(adapted_svg, encoding="utf-8")
        manifest["adapted_svg_path"] = str(adapted_output)

    cairosvg.svg2png(
        bytestring=adapted_svg.encode("utf-8"),
        write_to=str(output),
        output_width=width,
        output_height=height,
    )
    png_bytes = output.read_bytes()
    manifest.update(
        {
            "status": "OK",
            "png_path": str(output),
            "png_bytes": len(png_bytes),
            "png_sha256": hashlib.sha256(png_bytes).hexdigest(),
            "width": width,
            "height": height,
        }
    )
    if manifest_path is not None:
        manifest_output = Path(manifest_path)
        manifest_output.parent.mkdir(parents=True, exist_ok=True)
        manifest_output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest["manifest_path"] = str(manifest_output)
    return manifest


__all__ = [
    "adapt_cjk_font_family",
    "prepare_tasklocal_cairo_runtime",
    "rasterize_svg_with_windows_cjk",
]
