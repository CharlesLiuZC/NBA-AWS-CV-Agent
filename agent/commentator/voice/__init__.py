# -*- coding: utf-8 -*-
"""voice/ — 全双工语音（Nova Sonic 双向流）。开发期=mock，比赛日=Bedrock Sonic。

设计（详见 ARCHITECTURE.md §3）：
  - 解说流: narration → 字幕(WS) + Sonic 语音输出（说=字幕，专家核对友好）
  - 问答流: 评委语音 → Sonic 转写 → 内核(四工具) → 语音+字幕
  - 全双工: barge-in 打断为 Sonic 事件流原生行为，bridge 需在收到打断事件时
            停止当前 TTS 播放并让出话轮
  - 降级链: Sonic → Polly 句级合成 → 纯字幕（永不算失败）
"""
from .bridge import VoiceBridge
from .caption import CaptionSink
from .tts_fallback import PollyFallback

__all__ = ["VoiceBridge", "CaptionSink", "PollyFallback"]
