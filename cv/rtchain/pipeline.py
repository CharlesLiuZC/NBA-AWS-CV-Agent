# -*- coding: utf-8 -*-
"""实时链编排（第一阶段核心）：

    source →(生产者线程)→ BoundedQueue →(消费者)→ 切镜检测 → L1 感知
           → StateStore → FrameRecord → tracks.jsonl / 指标

不变量落点（docs/PRD.md §5）：
- NFR-1 播放/分析解耦：生产者只管取帧入队（直播路径永不阻塞），消费者独立节奏；
- NFR-2 有界队列丢旧帧：drop_frames=True 时满则丢最旧（直播）；
  holdout 逐帧回放用 push_block 背压（drop_frames=False，零丢帧，NFR-7）；
- NFR-3 转场 reset：切镜 → tracker.reset() + state_store.reset_segment() + seg_id++；
- NFR-5 freshness：每帧记录 capture→commit 的 state_age_ms。
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Optional

from .benchmark.metrics import MetricsCollector
from .contracts import FrameRecord, PlayerState
from .core.bounded_queue import BoundedQueue
from .core.segments import SceneCutDetector
from .core.state_store import StateStore
from .perception.tracker import UltralyticsPoseTracker
from .sources.video_file import VideoFileSource
from .writers.jsonl_writer import RunWriter

_EOF = object()  # 生产者结束哨兵（可能被 drop；消费端另有存活检查兜底）


class RealtimePipeline:
    def __init__(self, source: VideoFileSource, tracker: UltralyticsPoseTracker,
                 scene_cut: SceneCutDetector, state_store: StateStore,
                 writer: RunWriter, metrics: MetricsCollector,
                 bounded_queue: BoundedQueue, stride: int = 3,
                 max_seconds: Optional[float] = None, pacing: str = "asap",
                 drop_frames: bool = True, roi: Optional[dict] = None,
                 gc_interval: int = 100):
        """
        Args:
            stride: 分析网格（stride=3 且源 30fps → 10Hz；holdout 用 1 = 逐帧）
            roi: 观众席过滤（沿用 run_track.py 口径）：{y_min, y_max, h_min, h_max}
        """
        self.source = source
        self.tracker = tracker
        self.scene_cut = scene_cut
        self.state_store = state_store
        self.writer = writer
        self.metrics = metrics
        self.q = bounded_queue
        self.stride = max(1, int(stride))
        self.max_seconds = max_seconds
        self.pacing = pacing
        self.drop_frames = bool(drop_frames)
        self.roi = roi
        self.gc_interval = gc_interval
        self._stop = threading.Event()
        self._producer: Optional[threading.Thread] = None

    # ---------------------------------------------------------------- run
    def run(self) -> dict:
        # warmup：合成帧触发模型加载 + CUDA 上下文初始化，
        # 避免首帧 5s+ 的加载时间污染 state age 指标（基准观测正确性）
        import numpy as np
        self.tracker.step(np.zeros((720, 1280, 3), dtype=np.uint8))
        self.tracker.reset()

        t0 = time.monotonic()
        self._producer = threading.Thread(target=self._produce, name="producer", daemon=True)
        self._producer.start()
        try:
            self._consume()
        finally:
            self._stop.set()
            if self._producer is not None:
                self._producer.join(timeout=5.0)
            elapsed = time.monotonic() - t0
            summary = self.metrics.summary(elapsed, queue_stats=self.q.stats())
            self.writer.finalize(summary)
        return summary

    # ----------------------------------------------------------- producer
    def _produce(self) -> None:
        try:
            for idx, t, wall_ms, frame in self.source.frames(self.pacing, self.max_seconds):
                if self._stop.is_set():
                    break
                # stride 过滤在生产者侧：队列里只放分析网格帧，
                # 保证 drop_oldest 丢弃的是"旧分析帧"而非将被跳过的帧（NFR-2 语义正确性）
                if self.stride > 1 and (idx % self.stride) != 0:
                    continue
                if self.drop_frames:
                    self.q.push_drop_oldest((idx, t, wall_ms, frame))
                else:
                    self.q.push_block((idx, t, wall_ms, frame))
        finally:
            if self.drop_frames:
                self.q.push_drop_oldest(_EOF)
            else:
                self.q.push_block(_EOF)

    # ----------------------------------------------------------- consumer
    def _consume(self) -> None:
        seg_id = 0
        processed = 0
        while True:
            try:
                item = self.q.pop(timeout=2.0)
            except queue.Empty:
                if self._producer is None or not self._producer.is_alive():
                    break
                continue
            if item is _EOF:
                break
            idx, t, wall_ms, frame = item

            p0 = time.perf_counter()
            # NFR-3：切镜 → track reset + segment 命名空间切换
            cut = self.scene_cut.process(frame, t)
            if cut:
                self.tracker.reset()
                self.state_store.reset_segment(seg_id)
                seg_id += 1
            # L1 感知（检测+跟踪）
            players = self.tracker.step(frame)
            if self.roi is not None:
                players = [p for p in players if self._roi_keep(p)]
            # NFR-5：状态提交
            now_ms = time.monotonic() * 1000.0
            for p in players:
                self.state_store.update(seg_id, p["id"], bbox=p["bbox"],
                                        conf=p["conf"], kpts17=p["kpts17"],
                                        frame=idx, t=t)
            age_ms = int(max(0.0, now_ms - wall_ms))
            perceive_ms = (time.perf_counter() - p0) * 1000.0

            rec = FrameRecord(
                frame=idx, t=round(t, 3), seg_id=seg_id, wall_ms=round(wall_ms, 1),
                players=[PlayerState(id=p["id"], bbox=p["bbox"], conf=p["conf"],
                                     kpts17=p["kpts17"], state_age_ms=age_ms,
                                     stale=False) for p in players],
                queue_dropped=self.q.dropped, cut=cut)
            self.writer.write(rec)
            self.metrics.record_frame(idx, t, age_ms, perceive_ms, len(players), cut)
            processed += 1
            if processed % self.gc_interval == 0:
                self.state_store.gc()

    def _roi_keep(self, p: dict) -> bool:
        x1, y1, x2, y2 = p["bbox"]
        h = y2 - y1
        return (self.roi["y_min"] <= y2 <= self.roi["y_max"]
                and self.roi["h_min"] <= h <= self.roi["h_max"])
