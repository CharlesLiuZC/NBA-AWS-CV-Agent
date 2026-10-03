# -*- coding: utf-8 -*-
"""Nova Sonic 会话桥（接口版）。协议已按 nova-ug PDF 抽取页核实（aws_kb/raw/nova-sonic/）。

比赛日实现（deploy/AGENTCORE_NOTES.md 现场校准）：
  Bedrock Nova Sonic = 双向流 speech-to-speech（InvokeModelWithBidirectionalStream），
  持久连接上双向流动 JSON 事件：
    出站: contentStart(TEXT/SYSTEM=系统提示注入, AUDIO=音频入) / textInput / audioInput /
          contentEnd / audioOutputConfiguration
    入站: contentStart(role=ASSISTANT/USER/TOOL) / textOutput{content,role} /
          audioOutput{content=base64 lpcm 24kHz 16bit mono} / toolUse{toolName,toolUseId} /
          contentEnd(type=TOOL 时回注 toolResult)
  - barge-in: textOutput 出现 '{"interrupted": true}' → 立即停播让出话轮
  - 工具: 收 toolUse → 调内核四工具 → contentEnd(TOOL) 后发 toolResult content
  - 声音: audioOutputConfiguration{voiceId, sampleRateHertz:24000, mediaType:audio/lpcm}
    voiceId 按 personality/styles/_voice.json（amy/matthew 等，available-voices 页有全表）
开发期：MockBridge 只打印事件序列，供管线联调与测试。
"""
from .. import personality


class VoiceBridge:
    def __init__(self, style: str = "passionate.zh", sink=None):
        self.style = style
        self.voice = personality.voice_config(style)
        self.sink = sink  # 音频输出目的地（比赛日=前端 WS 音轨；开发期=None）

    def start(self):
        raise NotImplementedError("Nova Sonic 桥在比赛日接入 Bedrock SDK（见模块 docstring）")

    def speak(self, text: str, t: float | None = None):
        raise NotImplementedError("同上")

    def stop(self):
        pass


class MockBridge(VoiceBridge):
    """开发期替身：事件序列打印，验证解说→语音链路的事件次序。"""
    def start(self):
        print(f"[voice:mock] session start style={self.style} voice={self.voice.get('sonic')}")

    def speak(self, text: str, t: float | None = None):
        print(f"[voice:mock] t={t} speak({len(text)}字): {text[:40]}…")

    def stop(self):
        print("[voice:mock] session end")
