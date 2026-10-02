# -*- coding: utf-8 -*-
"""NFR-2：有界帧队列 —— 满则丢最旧，永不阻塞生产者，永不 OOM。

对应 docs/PRD.md NFR-2 与 docs/DATA_CONTRACT.md 背景：实时链中
"播放/分析解耦"后，若分析慢于播放，直播路径唯一正确的背压策略是
**丢弃最旧帧**（保留最新状态），并暴露丢弃计数供审计。

holdout 逐帧回放路径（NFR-7）改用 push_block 背压：宁可慢、不可丢帧
——两者都满足「真实在线计算、禁缓存冒充」，由 meta.drop_policy 落档。
"""
from __future__ import annotations

import queue
import threading
from typing import Any


class BoundedQueue:
    """线程安全有界队列：直播路径 put 永不阻塞（满时先丢最旧再放新）。"""

    def __init__(self, maxsize: int = 8, name: str = "frameq"):
        if maxsize < 1:
            raise ValueError("maxsize must be >= 1")
        self.name = name
        self.maxsize = maxsize
        self._q: "queue.Queue[Any]" = queue.Queue(maxsize=maxsize)
        self._lock = threading.Lock()
        self.pushed = 0
        self.popped = 0
        self.dropped = 0
        self._hwm = 0  # 队列高水位（瞬时最大长度）

    def push_drop_oldest(self, item: Any) -> bool:
        """放入一个元素；队列满时丢弃最旧元素腾位。永不阻塞。"""
        while True:
            try:
                self._q.put_nowait(item)
                with self._lock:
                    self.pushed += 1
                    self._hwm = max(self._hwm, self._q.qsize())
                return True
            except queue.Full:
                try:
                    self._q.get_nowait()
                    with self._lock:
                        self.dropped += 1
                        self.popped += 1
                except queue.Empty:
                    continue  # 竞态：已被消费者取走，重试 put

    def push_block(self, item: Any) -> None:
        """背压模式（holdout 逐帧回放）：队列满时阻塞等待——零丢帧。"""
        self._q.put(item)
        with self._lock:
            self.pushed += 1
            self._hwm = max(self._hwm, self._q.qsize())

    def pop(self, timeout: float = 2.0) -> Any:
        """阻塞取出（超时抛 queue.Empty）。"""
        item = self._q.get(timeout=timeout)
        with self._lock:
            self.popped += 1
        return item

    def qsize(self) -> int:
        return self._q.qsize()

    def empty(self) -> bool:
        return self._q.empty()

    def stats(self) -> dict:
        with self._lock:
            return {
                "name": self.name,
                "maxsize": self.maxsize,
                "pushed": self.pushed,
                "popped": self.popped,
                "dropped": self.dropped,          # ← NFR-2 审计核心
                "high_water_mark": self._hwm,     # ← 队列行为观测
                "current": self._q.qsize(),
            }
