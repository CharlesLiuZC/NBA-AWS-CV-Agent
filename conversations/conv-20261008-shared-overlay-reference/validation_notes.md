# Validation notes

## Local reproduction

Command:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
& 'D:\anaconda3\python.exe' -m pytest -q -p no:cacheprovider tests/test_renderer.py
```

Result:

```text
11 passed, 1 skipped, 1 failed
```

Failed item: `test_tool_published_only_and_stage_not_release`.

The local Python environment has Pillow, pytest and Strands, but does not have CairoSVG. `test_output_png_and_svg` skips on that absence. The wrapper integration test proceeds, `render_scene()` raises the missing-CairoSVG import during PNG output, and the wrapper converts it to `{"status":"INVALID_REQUEST",...}` rather than the expected `OK`.

The source package itself was not changed. No dependency was installed. The failure is preserved as evidence that the shared page's `13/13` statement is environment-specific.

## Scope note for self-improvement logging

The `self-improvement` skill normally writes a project-root `.learnings/ERRORS.md`. This subtask is explicitly restricted to creating files only under `conversations/conv-20261008-shared-overlay-reference/`, so the error is recorded here instead of modifying project-level learning files.

