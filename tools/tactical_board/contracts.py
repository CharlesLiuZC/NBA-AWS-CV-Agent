"""Small public typing contract for the tactical-board integration seam.

The renderer accepts a JSON-like mapping for offline use.  Production callers
should use these names when passing the adapter output between WorldState,
VisualSpec, AgentCore and the browser.  Runtime validation remains in
``worldstate_adapter.py`` and ``schemas/tactical_board.schema.json``.
"""

from __future__ import annotations

from typing import Any, TypedDict

try:  # Python 3.11+
    from typing import NotRequired
except ImportError:  # Python 3.10 runtime images
    from typing_extensions import NotRequired


class StateRef(TypedDict):
    run_id: str
    revision: str
    seg_id: str
    source_frame_index: int
    source_t_s: float
    world_state_schema_version: NotRequired[str]
    source_pts: NotRequired[float | int | None]
    timebase: NotRequired[str | None]
    cut_id: NotRequired[str | None]


class PresentationPolicy(TypedDict, total=False):
    mode: str
    max_arrows: int
    max_spaces: int
    max_trajectories: int
    max_insights: int


class EvidenceRef(TypedDict, total=False):
    id: str
    source: str
    uri: str
    kind: str
    confidence: float | None


class TacticalBoardState(TypedDict, total=False):
    schema_version: str
    run_id: str
    revision: str
    state_ref: StateRef
    status: str
    timestamp: float
    court: dict[str, Any]
    players: list[dict[str, Any]]
    officials: list[dict[str, Any]]
    ball: dict[str, Any]
    routes: list[dict[str, Any]]
    space_fields: list[dict[str, Any]]
    insights: list[dict[str, Any]]
    gravity: dict[str, Any]
    evidence: list[EvidenceRef]
    evidence_refs: list[str]
    presentation: PresentationPolicy
    focus_policy: str


__all__ = ["StateRef", "PresentationPolicy", "EvidenceRef", "TacticalBoardState"]
