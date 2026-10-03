# -*- coding: utf-8 -*-
"""字幕汇：任何语音链路失败时的保底输出（WebSocket 推前端 / 落盘）。"""
import json


class CaptionSink:
    def __init__(self):
        self.items = []

    def push(self, t: float, text: str):
        self.items.append({"t": t, "text": text})

    def dump(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"captions": self.items}, f, ensure_ascii=False, indent=1)
