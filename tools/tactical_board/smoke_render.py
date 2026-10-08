"""Compatibility name for the tactical-board smoke test.

Run from the repository root with ``python tools/tactical_board/smoke_render.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.tactical_board.smoke_test import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
