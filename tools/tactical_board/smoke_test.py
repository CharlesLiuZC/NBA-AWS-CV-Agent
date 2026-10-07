"""Small executable smoke test for the standalone tactical-board renderer."""

from __future__ import annotations

import sys
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tactical_board.renderer import demo_scene, render_svg, render_to_file


def main() -> int:
    scene = demo_scene()
    svg = render_svg(scene)
    required = (
        '<svg',
        'data-court="nba-half-court"',
        'data-space-kind="offense"',
        'data-space-kind="defense"',
        'data-card="GRAVITY___supplied_metrics"',
        'expected',
        'actual',
        'proxy',
        'OPEN_ZONE',
        'SHOT_Q',
        'HELP_LATE',
    )
    missing = [token for token in required if token not in svg]
    if missing:
        raise AssertionError(f"SVG smoke check missing: {missing}")
    if svg.count('class="entity player"') != 10:
        raise AssertionError("demo scene must render a complete 5-on-5 frame")
    # Also exercise file output without leaving an artifact in the repository.
    with TemporaryDirectory(prefix="tactical-board-") as temp_dir:
        output = render_to_file(scene, Path(temp_dir) / "board.svg")
        if not output.exists() or output.stat().st_size < 1000:
            raise AssertionError("renderer did not write a useful SVG")
    print(f"tactical board smoke ok ({len(svg)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
