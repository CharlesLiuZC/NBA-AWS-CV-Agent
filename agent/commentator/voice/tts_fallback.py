# -*- coding: utf-8 -*-
"""Polly 降级链②：解说文本 → Polly 句级合成（作战手册：Zhiyu Neural 状态待现场确认，Standard 兜底）。"""
from .. import personality


class PollyFallback:
    def __init__(self, style: str = "passionate.zh"):
        self.conf = personality.voice_config(style).get("polly", {})
        self._client = None

    def _boto(self):
        if self._client is None:
            import boto3
            self._client = boto3.client("polly", region_name="us-east-1")
        return self._client

    def synth(self, text: str) -> bytes:
        """文本 → MP3 字节。比赛日在 us-east-1 调用；开发期抛错提示未配置。"""
        try:
            resp = self._boto().synthesize_speech(
                VoiceId=self.conf.get("voiceId", "Zhiyu"),
                Engine=self.conf.get("engine", "standard"),
                OutputFormat="mp3", Text=text, TextType="text")
            return resp["AudioStream"].read()
        except Exception as e:
            raise RuntimeError(f"Polly 不可用（走字幕保底）: {e}") from e
