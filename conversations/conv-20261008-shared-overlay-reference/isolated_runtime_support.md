# Isolated CairoSVG runtime support

## Result

The preserved renderer's SVG-to-PNG path now works through a task-local Python target directory. The global Anaconda environment and system PATH were not modified.

- Python: `D:\anaconda3\python.exe` (3.12.7)
- Python packages: `D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference\.deps`
- Native Cairo: `C:\Program Files\Tesseract-OCR\libcairo-2.dll` (Cairo 1.18.0)
- Preserved source root: `D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference\Broadcast_Telestrator_v0.1_AgentTool`
- Verification script: `D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference\verify_isolated_runtime.py`
- Exact task-local package versions: `isolated_runtime_requirements.txt`

The `.deps` directory contains 447 files and occupies 19,380,926 bytes (18.48 MiB). It was produced with:

```powershell
& 'D:\anaconda3\python.exe' -m pip install `
  --disable-pip-version-check --no-input `
  --target 'D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference\.deps' `
  CairoSVG
```

This does not repair or install CairoSVG into the global interpreter. A plain global import can still fail.

## Copyable public-renderer invocation

For PowerShell commands, prepend the task-local packages and the existing Tesseract Cairo directory only in that process:

```powershell
$taskRoot = 'D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference'
$sourceRoot = "$taskRoot\Broadcast_Telestrator_v0.1_AgentTool"
$env:PYTHONPATH = "$taskRoot\.deps;$sourceRoot"
$env:PATH = "C:\Program Files\Tesseract-OCR;$env:PATH"

& 'D:\anaconda3\python.exe' "$taskRoot\verify_isolated_runtime.py"
```

For code that imports the renderer directly, prepare the process before the first CairoSVG import:

```python
import os
import sys
from pathlib import Path

task_root = Path(r"D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference")
source_root = task_root / "Broadcast_Telestrator_v0.1_AgentTool"
cairo_dir = Path(r"C:\Program Files\Tesseract-OCR")

# cairocffi resolves the Cairo library by name, so both settings are retained.
os.environ["PATH"] = str(cairo_dir) + os.pathsep + os.environ.get("PATH", "")
cairo_dll_handle = os.add_dll_directory(str(cairo_dir))
sys.path.insert(0, str(task_root / ".deps"))
sys.path.insert(0, str(source_root))

from tools.broadcast_telestrator.compiler import compile_directive
from tools.broadcast_telestrator import render_scene

scene = compile_directive(evidence_bundle, agent_directive)
ledger = render_scene(
    scene,
    background_path=frame_path,
    svg_path=output_svg_path,
    png_path=output_png_path,
    phase="explain",
)
```

The `cairo_dll_handle` variable must remain alive until rendering finishes. `os.add_dll_directory()` alone did not make `cairocffi` find the by-name library when Tesseract was absent from the process PATH; the process-local PATH prefix is therefore part of the verified invocation. Neither setting persists after the process exits.

## Render proof

The verification script calls the attachment's public `compile_directive()` and `render_scene()` without changing the preserved attachment source. It rendered the exact illustrative evidence bundle and background into:

- `runtime_validation/isolated_illustrative_explain.svg`
- `runtime_validation/isolated_illustrative_explain.png`
- `runtime_validation/isolated_illustrative_explain.ledger.json`

Observed result:

```text
status: OK
rendered layers: 9
skipped layers: 0
PNG bytes: 91,121
PNG SHA256: CA55D03457D70477973EA1252CB185294149798825ECB50143AE9EF26CD0ABC8
```

Visual inspection confirmed a non-empty 1600×900 output with the court, zone, both beams/halos, link, dashed route, metric and caption cards at the expected positions. The Windows Cairo backend does not resolve the attachment's requested `Noto Sans CJK SC` font family correctly, so the Chinese caption glyphs appear as squares in this isolated PNG. The original attachment PNG has readable Chinese. This is a separate font-rendering limitation; it does not affect geometry or the 13 functional tests. Use ASCII/English captions for this exact runtime unless a validated CJK-capable Cairo font path is added.

A task-local font alias/fontconfig experiment was attempted but did not change the Cairo output. Its files remain in `build_font_alias.py`, `fonts/` and `fontconfig/` because project policy forbids deleting local files. They are not part of the supported invocation above.

## Test proof

The exact isolated command was:

```powershell
$taskRoot = 'D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference'
$sourceRoot = "$taskRoot\Broadcast_Telestrator_v0.1_AgentTool"
$env:PYTHONPATH = "$taskRoot\.deps;$sourceRoot"
$env:PATH = "C:\Program Files\Tesseract-OCR;$env:PATH"
Set-Location $sourceRoot
& 'D:\anaconda3\python.exe' -m pytest -q tests/test_renderer.py
```

Actual result:

```text
.............                                                            [100%]
13 passed in 1.27s
```

Pytest also emitted the repository/user-site `pytest_asyncio` loop-scope deprecation warning. It did not affect the result.
