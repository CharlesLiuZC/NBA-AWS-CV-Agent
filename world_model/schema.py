#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorldState Schema v1 — 全系统唯一事实源(pydantic)
依 docs/WORLD_STATE_SCHEMA.md;生成器=state_builder.py;消费者=Agent/Counterfactual/Renderer/解说。
字段缺失纪律:CV 未接的字段=null(source=pending),禁止编造。"""
from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# v2 shadow 增量(2026-10-06 卡5 BP5,主Agent 接管第①步;工程版 §7.2/§7.5)
# 读兼容纪律:v1 字段一律不动;新增字段全部可选默认 None → 旧 jsonl 可直接解析。
# v1 模式序列化由 state_builder 排除下列 v2-only 字段(state_ref/schema_version/
# possession_state/velocity_unit/speed_unit),保证 v1 输出零变化。
# ---------------------------------------------------------------------------


class StateRef(BaseModel):
    """v2 溯源引用(工程版 §7.2 StateRef 合同)。

    稳定 ID = run_id + seg_id + source_frame_index(§7.5);取代不稳定的
    frame_id=int(t*100)(t 网格抖动会漂移,源帧号才是回源锚点)。
    - source_t_s: 素材事实时间(原 t,保留 3 位小数),与展示时间 pts 分开存
      (§7.5: 不能用帧索引猜测展示时间);
    - pts: PTS 未接入 demux 前恒 null(不猜);
    - 同一 StateRef 可被 Claim/Renderer/Narrator 回源(§7.5)。
    """
    run_id: str                                 # artifacts/runs/<id>(meta.json run_id)
    seg_id: Optional[int] = None                # 输入缺段号=null(不猜;单段窗口 run=0)
    source_frame_index: Optional[int] = None    # 源视频帧号(tracks.frame);缺=null
    source_t_s: Optional[float] = None          # 原始 t,round(…,3)
    pts: Optional[float] = None                 # 展示时间戳,未接入=null
    builder_version: str                        # writer 版本(唯一 writer=state_builder)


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
    court_xy: Optional[tuple[float, float]] = None  # 英尺(court_xy_ft);L2 单应不可用时 null
    velocity: Optional[tuple[float, float]] = None  # 画面系像素速度 px/s(0.12s 差分窗;球场系 ft/s 待 L2 单应回填)
    speed: Optional[float] = None                   # |velocity|,单位同上(px/s)
    velocity_unit: Optional[str] = None             # v2: velocity 非 null 时="px/s"(§7.5 速度必须带单位)
    speed_unit: Optional[str] = None                # v2: speed 非 null 时="px/s"
    pose: PoseLite = PoseLite()
    orientation: Orientation = Orientation()
    attention_cone: Optional[AttentionCone] = None
    pressure: PressureState = PressureState()
    possession: bool = False                       # v1 遗留布尔(兼容旧消费者,继续写)
    possession_state: Optional[Literal[
        "controlled", "loose", "not_visible", "unknown"]] = None
    # v2 四态球权:controlled=确控 / loose=松散或争抢 / not_visible=画面无法判定球权归属
    # / unknown=无四态证据来源。None=该输出未做四态判定(v1 行)。
    # 纪律(§7.5 unknown 不压 false):四态证据缺失一律写 "unknown",
    # 严禁压平成 possession=false;v2 消费者优先读本字段,旧 possession 布尔仅作兼容。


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
    frame_id: int                                # v1 遗留帧号 int(t*100)(不稳定);v2 以 state_ref 为权威
    timestamp: float
    schema_version: Optional[Literal["framestate/v1", "framestate/v2"]] = None
    # v2: "framestate/v2";v1 输出不写该字段(=null,读兼容)
    state_ref: Optional[StateRef] = None         # v2 溯源引用(§7.2);v1 输出不含
    camera: CameraState = CameraState()
    game: GameState = GameState()
    ball: BallState = BallState()
    players: list[PlayerState] = Field(default_factory=list)
    space: dict = Field(default_factory=dict)      # space_control v0 待接
    official_stats: OfficialStats = OfficialStats()
    events: list[EventRecord] = Field(default_factory=list)
    phase_hint: Optional[str] = None  # game_action/game_transition/no_event_window  # ±2s 窗口事件
