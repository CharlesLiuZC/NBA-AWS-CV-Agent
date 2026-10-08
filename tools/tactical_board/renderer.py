"""Compatibility exports for the tactical-board SVG renderer.

The implementation lives with the commentary tool boundary so application
agents do not depend on the repository's top-level orchestration tools.  This
module remains a stable import and CLI path for existing offline callers.
"""

from __future__ import annotations

from agent.commentator.tools.tactical_board_renderer import (
    demo_scene,
    main,
    render_svg,
    render_to_file,
)

__all__ = ["demo_scene", "main", "render_svg", "render_to_file"]


if __name__ == "__main__":  # pragma: no cover - delegated CLI
    raise SystemExit(main())
