"""Offline SVG tactical-board renderer.

The exports are lazy so ``python -m tools.tactical_board.renderer`` does not import
the module twice during ``runpy`` startup.
"""

__all__ = [
    "demo_scene",
    "render_svg",
    "render_to_file",
    "frame_state_to_tactical_scene",
    "build_tactical_board_state",
    "visual_spec_to_tactical_scene",
]


def render_svg(*args, **kwargs):
    from .renderer import render_svg as _render_svg

    return _render_svg(*args, **kwargs)


def render_to_file(*args, **kwargs):
    from .renderer import render_to_file as _render_to_file

    return _render_to_file(*args, **kwargs)


def demo_scene(*args, **kwargs):
    from .renderer import demo_scene as _demo_scene

    return _demo_scene(*args, **kwargs)


def frame_state_to_tactical_scene(*args, **kwargs):
    from .worldstate_adapter import frame_state_to_tactical_scene as _adapter

    return _adapter(*args, **kwargs)


def build_tactical_board_state(*args, **kwargs):
    from .worldstate_adapter import build_tactical_board_state as _adapter

    return _adapter(*args, **kwargs)


def visual_spec_to_tactical_scene(*args, **kwargs):
    from .worldstate_adapter import visual_spec_to_tactical_scene as _adapter

    return _adapter(*args, **kwargs)
