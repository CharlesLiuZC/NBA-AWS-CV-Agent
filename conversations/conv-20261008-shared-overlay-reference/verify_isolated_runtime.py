"""Verify the preserved telestrator with task-local CairoSVG dependencies."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
DEPS = HERE / ".deps"
SOURCE_ROOT = HERE / "Broadcast_Telestrator_v0.1_AgentTool"
OUTPUT_DIR = HERE / "runtime_validation"
CAIRO_DLL_DIR = Path(r"C:\Program Files\Tesseract-OCR")

# Keep the handle alive for the whole process. This makes the native Cairo lookup
# independent of whether the caller inherited Tesseract-OCR on PATH.
_dll_handle = None
if os.name == "nt" and CAIRO_DLL_DIR.is_dir():
    os.environ["PATH"] = str(CAIRO_DLL_DIR) + os.pathsep + os.environ.get("PATH", "")
    _dll_handle = os.add_dll_directory(str(CAIRO_DLL_DIR))

sys.path.insert(0, str(DEPS))
sys.path.insert(0, str(SOURCE_ROOT))

from tools.broadcast_telestrator.compiler import compile_directive
from tools.broadcast_telestrator import render_scene


def main() -> None:
    examples = SOURCE_ROOT / "examples"
    bundle = json.loads((examples / "evidence_bundle.demo.json").read_text(encoding="utf-8"))
    directive = json.loads((examples / "agent_directive.demo.json").read_text(encoding="utf-8"))
    scene = compile_directive(bundle, directive)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    svg_path = OUTPUT_DIR / "isolated_illustrative_explain.svg"
    png_path = OUTPUT_DIR / "isolated_illustrative_explain.png"
    ledger_path = OUTPUT_DIR / "isolated_illustrative_explain.ledger.json"
    ledger = render_scene(
        scene,
        examples / "illustrative_court.png",
        svg_path,
        png_path,
        phase="explain",
    )
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")

    payload = {
        "status": ledger["status"],
        "rendered_count": len(ledger["rendered"]),
        "skipped_count": len(ledger["skipped"]),
        "png_path": str(png_path),
        "png_bytes": png_path.stat().st_size,
        "png_sha256": hashlib.sha256(png_path.read_bytes()).hexdigest(),
        "svg_path": str(svg_path),
        "ledger_path": str(ledger_path),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
