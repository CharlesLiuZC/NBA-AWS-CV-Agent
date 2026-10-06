# -*- coding: utf-8 -*-
"""工具注册表：四个工具与 AgentCore Gateway MCP 规划同名同参（作战手册 §Agent 设计）。"""
from .official_metric import official_metric
from .query_events import query_events
from .replay_moment import replay_moment
from .similar_plays import similar_plays
from .repo_cognition import repo_cognition

TOOLS = [query_events, replay_moment, official_metric, similar_plays, repo_cognition]
