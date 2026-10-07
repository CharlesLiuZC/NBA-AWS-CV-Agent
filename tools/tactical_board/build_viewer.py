"""Build a tiny interactive wrapper around a tactical-board SVG.

The viewer is deliberately static after generation: it does not fetch data, call an
LLM, or execute arbitrary scene code in the browser.  A review build can therefore
be opened from disk and still expose the same evidence-backed SVG that the renderer
produced.  Controls only toggle explanatory layers; the ten player positions remain
visible in every mode.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .renderer import demo_scene, render_svg


_HTML_HEAD = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>NBA Tactical Board · Focused Read</title>
  <style>
    :root { color-scheme: light; --ink:#17212b; --muted:#71808d; --line:#dde4eb; --blue:#1769e0; }
    * { box-sizing: border-box; }
    body { margin:0; background:#f3f6f8; color:var(--ink); font:14px/1.4 Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif; }
    .shell { max-width: 1240px; margin: 24px auto; padding: 0 18px 28px; }
    .bar { display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:12px; }
    .brand { letter-spacing:.08em; text-transform:uppercase; font-size:11px; font-weight:700; color:#5c6b77; }
    .hint { color:var(--muted); font-size:12px; }
    .controls { display:flex; flex-wrap:wrap; gap:6px; }
    button { border:1px solid var(--line); border-radius:999px; background:#fff; color:#4a5863; cursor:pointer; padding:6px 11px; font:600 12px inherit; transition: all .15s ease; }
    button:hover { border-color:#9eb8d4; color:#1c5fae; }
    button[data-on="true"] { border-color:#9ec4ef; color:#135aa9; background:#edf5ff; }
    .frame { overflow:hidden; border:1px solid var(--line); border-radius:18px; background:#fff; box-shadow:0 12px 34px rgba(31,50,67,.08); }
    #board { width:100%; line-height:0; }
    #board > svg { display:block; width:100%; height:auto; }
    .legend { display:flex; justify-content:space-between; gap:14px; padding:9px 14px; border-top:1px solid #edf1f4; color:var(--muted); font-size:11px; }
    .legend strong { color:#455462; }
    @media (max-width: 760px) { .bar { align-items:flex-start; flex-direction:column; } .shell { margin:10px auto; padding:0 8px 16px; } }
  </style>
</head>
<body>
  <main class="shell">
    <div class="bar">
      <div><div class="brand">Broadcast Code · Focused read</div><div class="hint">Five-on-five world first. One explanation at a time.</div></div>
      <div class="controls" role="group" aria-label="Display layers">
        <button type="button" data-layer="gaussian-space" data-on="true">Space</button>
        <button type="button" data-layer="tactical-arrow" data-on="true">Route</button>
        <button type="button" data-layer="trajectory" data-on="true">Trail</button>
        <button type="button" data-layer="hud-insight" data-on="true">Evidence</button>
        <button type="button" id="reset">Reset</button>
      </div>
    </div>
    <section class="frame" aria-label="NBA half-court tactical board">
      <div id="board">__SVG__</div>
      <div class="legend"><span><strong>Focus policy</strong> · 1 route · 1 open window · 1 help response</span><span>Positions remain visible when overlays are hidden</span></div>
    </section>
  </main>
  <script>
    const board = document.getElementById('board');
    const buttons = [...document.querySelectorAll('[data-layer]')];
    function apply(button) {
      const on = button.dataset.on === 'true';
      document.querySelectorAll('#board .' + button.dataset.layer).forEach((node) => { node.style.display = on ? '' : 'none'; });
      button.setAttribute('aria-pressed', String(on));
    }
    buttons.forEach((button) => button.addEventListener('click', () => { button.dataset.on = button.dataset.on !== 'true' ? 'true' : 'false'; apply(button); }));
    document.getElementById('reset').addEventListener('click', () => { buttons.forEach((button) => { button.dataset.on = 'true'; apply(button); }); });
    buttons.forEach(apply);
  </script>
</body>
</html>
"""


def build_viewer(output: str | Path, svg: str | None = None) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    embedded = svg if svg is not None else render_svg(demo_scene())
    path.write_text(_HTML_HEAD.replace("__SVG__", embedded), encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--svg", type=Path, help="embed an existing SVG instead of the deterministic demo")
    args = parser.parse_args()
    svg = args.svg.read_text(encoding="utf-8") if args.svg else None
    print(build_viewer(args.output, svg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
