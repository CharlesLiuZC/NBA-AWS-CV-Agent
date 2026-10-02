# -*- coding: utf-8 -*-
"""NFR-1 生产者侧：视频文件源。

pacing:
- "asap":     尽快读帧（离线基准 / holdout 回放）
- "realtime": 按视频帧率节流释放（模拟直播源，供 soak 测试）

每帧产出 (frame_idx, t_sec, wall_ms, frame_bgr)：wall_ms 为取出时刻的
monotonic 毫秒，是整条链 freshness（state_age_ms）的计算基准。
"""
from __future__ import annotations

import hashlib
import os
import time
from typing import Iterator, Optional, Tuple

import cv2
import numpy as np

FrameItem = Tuple[int, float, float, np.ndarray]


class VideoFileSource:
    def __init__(self, path: str, start_seconds: float = 0.0):
        self.path = os.path.abspath(path)
        if not os.path.isfile(self.path):
            raise FileNotFoundError(self.path)
        self.cap = cv2.VideoCapture(self.path)
        if not self.cap.isOpened():
            raise IOError(f"cannot open video: {self.path}")
        raw_fps = self.cap.get(cv2.CAP_PROP_FPS)
        if not raw_fps or raw_fps <= 1.0 or raw_fps > 240.0:
            raw_fps = 30.0  # 个别封装错误的 fallback
        self.fps = float(raw_fps)
        self.n_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self.duration = (self.n_frames / self.fps) if self.fps else 0.0
        # 起始偏移：seek 到指定时刻（源时间轴仍为全视频绝对时间——
        # 时间线扫描/比分牌/事件检测都依赖绝对 t，不做局部归零）
        self.start_seconds = max(0.0, float(start_seconds))
        if self.start_seconds > 0:
            self.cap.set(cv2.CAP_PROP_POS_MSEC, self.start_seconds * 1000.0)
        self.video_id = self._video_id()

    def _video_id(self) -> str:
        st = os.stat(self.path)
        key = f"{os.path.basename(self.path)}:{st.st_size}:{int(st.st_mtime)}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]

    def frames(self, pacing: str = "asap",
               max_seconds: Optional[float] = None) -> Iterator[FrameItem]:
        idx = int(self.start_seconds * self.fps)
        end = None if max_seconds is None else idx + int(max_seconds * self.fps)
        next_release = time.monotonic()
        while True:
            ok, frame = self.cap.read()
            if not ok:
                break
            t = idx / self.fps
            if end is not None and idx >= end:
                break
            if pacing == "realtime":
                next_release += 1.0 / self.fps
                delay = next_release - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            yield idx, t, time.monotonic() * 1000.0, frame
            idx += 1

    def release(self) -> None:
        self.cap.release()

    def __enter__(self) -> "VideoFileSource":
        return self

    def __exit__(self, *exc) -> None:
        self.release()
