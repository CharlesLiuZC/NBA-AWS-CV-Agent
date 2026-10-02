# -*- coding: utf-8 -*-
"""Frame-record 数据契约（对齐 docs/DATA_CONTRACT.md §12）。

tracks.jsonl 每行 = 一个分析帧的记录。字段与既有 `_annot/work/tracks.jsonl`
（frame/t/players[id,bbox,conf,kpts17]）保持兼容，并扩展：
- seg_id: 镜头段命名空间（NFR-3 / 契约不变量 I-4：track_id 只在 segment 内有效）
- wall_ms: 帧从源取出的单调时钟（ms）—— freshness 计算基准
- state_age_ms: 该帧 capture→commit 的端到端处理时延（= 最新状态的 state age）
- stale: 本层恒 False（产出即最新；stale 语义由展示层消费 StateStore 时判定）
- cut: 该帧发生转场（segment 边界，track 已 reset）
- queue_dropped: 截至该帧的累计丢帧数（NFR-2 审计）
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import List, Optional

SCHEMA_VERSION = "0.1"


@dataclass
class PlayerState:
    """单个球员在某分析帧的状态。"""
    id: int                      # track_id（仅在 seg_id 命名空间内有效）
    bbox: List[float]            # [x1, y1, x2, y2] 像素
    conf: float                  # 检测置信度
    kpts17: Optional[List[List[float]]] = None   # COCO-17 [[x, y, c]×17]
    state_age_ms: Optional[int] = None
    stale: Optional[bool] = None


@dataclass
class FrameRecord:
    """tracks.jsonl 单行。"""
    frame: int
    t: float                     # 源视频时间轴（秒）
    seg_id: int = 0
    wall_ms: float = 0.0
    players: List[PlayerState] = field(default_factory=list)
    queue_dropped: int = 0
    cut: bool = False

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, separators=(",", ":"))


@dataclass
class RunMeta:
    """run 级元信息（写入 meta.json；DATA_CONTRACT §2.2 一等徽章）。"""
    run_id: str
    video_id: str
    video_path: str
    badge: str = "REHEARSAL"          # REHEARSAL | FINAL_ACCEPTANCE，无第三种状态
    online_first_pass: bool = True    # NFR-7：首次运行逐帧在线计算
    cache_bypass_reason: Optional[str] = None   # holdout 运行记 "competition_holdout"
    fps: float = 30.0
    analysis_hz: float = 10.0
    imgsz: int = 640
    stride: int = 3
    pacing: str = "asap"              # asap | realtime
    drop_policy: str = "drop_oldest"  # drop_oldest | block
    tracker: str = "bytetrack.yaml"
    model: str = ""
    device: str = "cpu"                # 实际推理设备（cpu / cuda:0 …）
    ultralytics_ver: str = ""
    scene_cut_impl: str = ""
    schema_version: str = SCHEMA_VERSION
    started_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return asdict(self)
