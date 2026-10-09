# -*- coding: utf-8 -*-
"""Five native, evidence-bound broadcast-graphics Agent tools."""

from __future__ import annotations

import json
from typing import Any, Mapping

from tools.broadcast_graphics.agent_tools import (
    inspect_render_report as _inspect_render_report,
    list_visualizable_claims as _list_visualizable_claims,
    plan_overlay as _plan_overlay,
    preview_overlay as _preview_overlay,
    render_approved_episode as _render_approved_episode,
)

from ..compat import tool


def _json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


@tool
def list_visualizable_claims(run_id: str, revision: str, occurrence_id: str = "") -> str:
    """List released displayable claims by immutable run/revision and optional occurrence."""

    return _json(_list_visualizable_claims(run_id, revision, occurrence_id))


@tool
def plan_overlay(
    run_id: str,
    revision: str,
    occurrence_id: str,
    plan_mode: str = "evidence_first",
) -> str:
    """Create a claim-only overlay plan; plan_mode is an allowlisted presentation enum."""

    return _json(_plan_overlay(run_id, revision, occurrence_id, plan_mode))


@tool
def preview_overlay(
    run_id: str,
    revision: str,
    plan_id: str,
    source_frame_index: int,
    preview_mode: str = "metadata",
) -> str:
    """Compile one exact released frame and return contract metadata, without publishing."""

    return _json(_preview_overlay(run_id, revision, plan_id, source_frame_index, preview_mode))


@tool
def render_approved_episode(
    run_id: str,
    revision: str,
    plan_id: str,
    render_profile: str = "broadcast_clean",
) -> str:
    """Queue an approved plan on the process-configured asynchronous RenderWorker."""

    return _json(_render_approved_episode(run_id, revision, plan_id, render_profile))


@tool
def inspect_render_report(run_id: str, revision: str, job_id: str) -> str:
    """Inspect a real RenderWorker job by immutable run/revision and job reference."""

    return _json(_inspect_render_report(run_id, revision, job_id))


TOOLS = [
    list_visualizable_claims,
    plan_overlay,
    preview_overlay,
    render_approved_episode,
    inspect_render_report,
]


__all__ = [
    "TOOLS", "inspect_render_report", "list_visualizable_claims", "plan_overlay",
    "preview_overlay", "render_approved_episode",
]
