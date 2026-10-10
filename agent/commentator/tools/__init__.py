# -*- coding: utf-8 -*-
"""工具注册表：四个工具与 AgentCore Gateway MCP 规划同名同参（作战手册 §Agent 设计）。"""
from .official_metric import official_metric
from .query_events import query_events
from .replay_moment import replay_moment
from .similar_plays import similar_plays
from .repo_cognition import repo_cognition
from .official_digest import official_digest
from .frame_vision import frame_vision
from .broadcast_graphics import (
    inspect_render_report,
    list_visualizable_claims,
    plan_overlay,
    preview_overlay,
    render_approved_episode,
)
from .tactical_board import (
    get_pressure_timeline,
    get_route_slice,
    get_space_field,
    get_tactical_state,
    render_tactical_board,
)

TOOLS = [
    query_events,
    replay_moment,
    official_metric,
    similar_plays,
    repo_cognition,
    official_digest,
    frame_vision,
    # Tactical-board tools are read-only and require run_id + revision.  Keeping
    # them in the same registry makes the local Strands fallback and AgentCore
    # deployment expose the same tool surface.
    get_tactical_state,
    render_tactical_board,
    get_route_slice,
    get_space_field,
    get_pressure_timeline,
    list_visualizable_claims,
    plan_overlay,
    preview_overlay,
    render_approved_episode,
    inspect_render_report,
]
