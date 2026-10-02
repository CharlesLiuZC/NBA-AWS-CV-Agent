# -*- coding: utf-8 -*-
"""NFR-3 / 空间层 M0：切镜检测 —— 转场强制 track reset 的触发器。

主选：PySceneDetect ContentDetector(threshold=27)（docs/TECH_STACK.md §2.1）；
回退：HSV 直方图相关性（无 scenedetect 依赖时；阈值 0.5）。
两者都带冷却窗口（默认 0.5s），防转播渐变/pan 连续误触发。

切镜后的连锁动作在 pipeline 中执行：
tracker.reset() + state_store.reset_segment(seg_id) + seg_id += 1（I-4）。
"""
from __future__ import annotations

import cv2
import numpy as np


class SceneCutDetector:
    def __init__(self, threshold: float = 27.0, fallback_threshold: float = 0.5,
                 cooldown_s: float = 0.5, force: str = "auto"):
        """
        Args:
            threshold: ContentDetector 阈值（27 为 TECH_STACK §2.1 经验值）
            fallback_threshold: HSV 直方图相关性低于该值判为切镜
            cooldown_s: 两次切镜之间的最小间隔（秒）
            force: "auto"（scenedetect 可用则用）| "scenedetect" | "hist"
        """
        self.cooldown_s = float(cooldown_s)
        self.fallback_threshold = float(fallback_threshold)
        self._last_cut_t = -1e9
        self._frame_counter = 0
        self._prev_hist = None
        self._impl = force
        self._cd = None
        if force in ("auto", "scenedetect"):
            try:
                from scenedetect.detectors import ContentDetector
                self._cd = ContentDetector(threshold=threshold)
                self._impl = "scenedetect"
            except Exception:
                if force == "scenedetect":
                    raise
                self._impl = "hist"
        self.cuts = 0

    @property
    def impl(self) -> str:
        return self._impl

    def process(self, frame_bgr: np.ndarray, t_sec: float) -> bool:
        """处理一帧，返回 True 表示检测到切镜（已过冷却窗口）。"""
        self._frame_counter += 1
        hit = False
        if self._impl == "scenedetect":
            try:
                rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                cut_list = self._cd.process_frame(self._frame_counter - 1, rgb)
                hit = bool(cut_list)
            except Exception:
                # API 兼容性问题 → 永久回退直方图方案
                self._impl = "hist"
                self._prev_hist = None
                hit = False
        if self._impl == "hist":
            hit = self._hist_cut(frame_bgr)
        if hit and (t_sec - self._last_cut_t) >= self.cooldown_s:
            self._last_cut_t = t_sec
            self.cuts += 1
            return True
        return False

    def _hist_cut(self, frame_bgr: np.ndarray) -> bool:
        """回退方案：HSV 直方图相关性。抗 pan（内容渐变不触发）。"""
        small = cv2.resize(frame_bgr, (320, 180), interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [32, 32], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        if self._prev_hist is None:
            self._prev_hist = hist
            return False
        corr = cv2.compareHist(self._prev_hist, hist, cv2.HISTCMP_CORREL)
        self._prev_hist = hist
        return corr < self.fallback_threshold
