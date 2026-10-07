#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pipeline_entry — WorldState 唯一构建入口(T2 切片1 no-bypass)

纪律(冠军产品架构令 §2.3 / 仓库架构审计 §4.1):FrameState 只能由
world_model/state_builder.py 这一个 writer 生成;任何调用方(tools/make_demo、
云 worker、脚本、测试)要生成 worldstate 都必须 import 本入口,不许各自读
tracks/events 拼 JSON(直读产物=旁路)。

本模块是薄封装:内部转发 state_builder.build——同一签名语义、同一 writer、
无第二实现,只提供"显式文件路径"形式方便进程内调用:

    from world_model.pipeline_entry import build_worldstate
    build_worldstate(tracks_jsonl, events_json, team_map_json, out_path)

时间纪律(方案 §2.2):严格 as-of,只挂 t_event <= t_frame 的过去事件
(asof_window_s 默认 2s 回看窗,可配);未来事件/真实结果严禁倒灌当前帧状态。
"""
from __future__ import annotations

from pathlib import Path

try:  # 正常路径:作为 world_model 包成员被 import(仓库根在 sys.path)
    from . import state_builder as _state_builder
except ImportError:  # 兜底:被当顶层模块 import(world_model 目录直接在 sys.path)
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import state_builder as _state_builder


def build_worldstate(tracks_jsonl, events_json, team_map_json, out_path,
                     t0=None, t1=None, asof_window_s: float = 2.0,
                     schema: str = "v1", run_id: str | None = None) -> Path:
    """唯一入口: run 产物(tracks/events/team_map) → worldstate.jsonl。

    参数均可为 str | Path;team_map_json 允许指向不存在的文件(等价无分队信息,
    内部按 unknown 处理,不编造)。t0/t1 可选时间窗过滤。返回输出文件 Path。
    schema="v2"(shadow,卡5 BP5): 透传给 state_builder——每帧写 state_ref
    (run_id/seg_id/source_frame_index/source_t_s/builder_version)+四态
    possession_state(无证据=unknown 不压 false)+速度单位;v1(默认)输出零变化。
    v2 显式路径模式 run_id 必给(无 run_dir 可推断,缺省会落 "unknown")。
    """
    return _state_builder.build(
        run_dir=None, t0=t0, t1=t1,
        tracks_jsonl=tracks_jsonl,
        events_json=events_json,
        team_map_json=team_map_json,
        out_path=out_path,
        asof_window_s=asof_window_s,
        schema=schema,
        run_id=run_id,
    )
