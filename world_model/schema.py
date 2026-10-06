#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorldState Schema v1 — 全系统唯一事实源(pydantic)
依 docs/WORLD_STATE_SCHEMA.md;生成器=state_builder.py;消费者=Agent/Counterfactual/Renderer/解说。
字段缺失纪律:CV 未接的字段=null(source=pending),禁止编造。"""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


class CameraState(BaseModel):
    homography_confidence: Optional[float] = None
    shot_type: Optional[str] = None  # broadcast_halfcourt / wide / closeup / replay ...


class GameState(BaseModel):
    quarter: Optional[int] = None
    game_clock: Optional[float] = None
    shot_clock: Optional[float] = None
    score_home: Optional[int] = None
    score_away: Optional[int] = None
    source: Literal["scoreboard_read", "official", "unknown"] = "unknown"


class BallState(BaseModel):
    xy: Optional[tuple[float, float]] = None      # 英尺(球场系)
    z_est: Optional[float] = None
    vx: Optional[float] = None
    vy: Optional[float] = None
    possessor: Optional[str] = None               # player_id
    source: str = "cv_track"


class PosePoint(BaseModel):
    xy: Optional[tuple[float, float]] = None      # 像素(画面系);球场系在 PlayerState.court_xy
    visible: bool = True


class PoseLite(BaseModel):
    """17 点 COCO 的分析子集(稳定优先于点数)"""
    ankle_l: PosePoint = PosePoint()
    ankle_r: PosePoint = PosePoint()
    hip_mid: PosePoint = PosePoint()
    shoulder_mid: PosePoint = PosePoint()
    nose: PosePoint = PosePoint()


class Orientation(BaseModel):
    body_heading: Optional[float] = None          # 度,球场系
    head_heading: Optional[float] = None
    confidence: Optional[float] = None


class AttentionCone(BaseModel):
    """Probabilistic Attention Cone——严禁对外称 eye tracking(纪律#6)"""
    center_deg: Optional[float] = None
    high: float = 35
    medium: float = 60
    peripheral: float = 90


class PressureState(BaseModel):
    nearest_defender: Optional[str] = None
    distance_ft: Optional[float] = None
    closing_speed: Optional[float] = None         # ft/s
    pressure_score: Optional[float] = None        # gravity_proxy 填充,勿用 distance 冒名(纪律#5)
    open_px: Optional[float] = None               # 离最近异队者像素距离(space_control 填充,value.py 消费)


class PlayerState(BaseModel):
    player_id: str                                 # "DAL_05" / "track_17" / "unknown_3"
    team: Literal["DAL", "HOU", "REF", "unknown"] = "unknown"
    track_id: Optional[int] = None
    court_xy: Optional[tuple[float, float]] = None  # 英尺;L2 单应不可用时 null
    velocity: Optional[tuple[float, float]] = None
    speed: Optional[float] = None
    pose: PoseLite = PoseLite()
    orientation: Orientation = Orientation()
    attention_cone: Optional[AttentionCone] = None
    pressure: PressureState = PressureState()
    possession: bool = False


class EventRecord(BaseModel):
    id: str
    type: str                                      # make/miss/shot/possession_change/screen_begin...
    t: float
    actors: list[str] = Field(default_factory=list)
    zone: Optional[str] = None
    conf: Optional[float] = None


class OfficialStats(BaseModel):
    """官方数据永远优先(source=official);本帧窗口内的最近值"""
    xfg_last_shot: Optional[float] = None
    gravity: Optional[dict[str, float]] = None
    source: Literal["official", "none"] = "none"


class FrameState(BaseModel):
    frame_id: int
    timestamp: float
    camera: CameraState = CameraState()
    game: GameState = GameState()
    ball: BallState = BallState()
    players: list[PlayerState] = Field(default_factory=list)
    space: dict = Field(default_factory=dict)      # space_control v0 待接
    official_stats: OfficialStats = OfficialStats()
    events: list[EventRecord] = Field(default_factory=list)
    phase_hint: Optional[str] = None  # game_action/game_transition/no_event_window  # ±2s 窗口事件
