# -*- coding: utf-8 -*-
"""NFR-2 有界队列单测：丢最旧、计数、高水位、背压零丢帧。"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rtchain.core.bounded_queue import BoundedQueue


def test_drop_oldest_keeps_newest():
    q = BoundedQueue(maxsize=3)
    for i in range(5):
        q.push_drop_oldest(i)
    assert q.qsize() == 3
    assert q.dropped == 2
    assert [q.pop(timeout=0.1) for _ in range(3)] == [2, 3, 4]
    s = q.stats()
    assert s["pushed"] == 5 and s["dropped"] == 2


def test_hwm_and_order():
    q = BoundedQueue(maxsize=2)
    q.push_drop_oldest("a")
    q.push_drop_oldest("b")
    q.push_drop_oldest("c")            # "a" 被丢
    assert q.stats()["high_water_mark"] == 2
    assert q.pop(timeout=0.1) == "b"   # 最旧的 a 已丢


def test_block_never_drops():
    """背压模式（holdout）：慢消费者场景零丢帧。"""
    q = BoundedQueue(maxsize=2)
    got = []

    def consumer():
        for _ in range(5):
            got.append(q.pop(timeout=5.0))
            time.sleep(0.01)

    t = threading.Thread(target=consumer, daemon=True)
    t.start()
    for i in range(5):                 # 生产快于消费 → 阻塞而非丢弃
        q.push_block(i)
    t.join(timeout=5.0)
    assert got == [0, 1, 2, 3, 4]
    assert q.dropped == 0


if __name__ == "__main__":
    test_drop_oldest_keeps_newest()
    test_hwm_and_order()
    test_block_never_drops()
    print("test_bounded_queue: ALL PASSED")
