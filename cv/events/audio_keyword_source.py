# -*- coding: utf-8 -*-
"""L4 证据源三：音轨词检 —— faster-whisper 词级时间戳 + 解说关键词窗口匹配。

TECH_STACK §4 口径：
- faster-whisper `word_timestamps=True`；"三分/for three"±1.5s 窗口；
- `initial_prompt` 注入两队球员名（Whisper Courtside 实证 WER 0.217→0.180）；
- 模型：large-v3 为 P0 下载项（~3GB）；本模块 model_size 参数化，
  开发期用 small/base 省时，比赛日切 large-v3（config 一键切换）。

输出：关键词命中时间戳列表（不含文案——解说词是 L6 的事，本源只做事件投票）。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

# 中文解说关键词 → 事件类型（受限词表，DATA_CONTRACT §6.2 对齐）
# 实测校准（2026-10-02，150s 腾讯中文解说）：ASR 将"打进"识别为"打劲"——
# 常见变体直接入表；中文解说无 "for three"，保留英文词为通用性。
KEYWORDS = {
    "shot": ["三分", "两分", "外线", "出手", "跳投", "中投", "投篮", "干拔",
             "后仰", "抛投", "上篮", "突破", "扣篮",
             "for three", "from downtown", "pull up", "shoots"],
    "make": ["命中", "打进", "打劲", "得分", "球进", "命中了", "三分命中",
             "打成", " counts", "it's in", "buckets"],
    "screen": ["挡拆", "掩护", "pick and roll", "screen"],
}

PLAYER_PROMPT = ("NBA 火箭独行侠 火箭 独行侠 杜兰特 申京 弗拉格 欧文 "
                 "Clarks" " Sengun Flagg Irving Durant Amen Thompson "
                 "for three")


@dataclass
class KeywordHit:
    t: float
    word: str
    ev_type: str       # shot | make | screen
    prob: float


class AudioKeywordSource:
    """离线批处理式词检（比赛日 48s 片段一次转写 ~10-20s @small）。"""

    def __init__(self, model_size: str = "small", device: str = "cpu",
                 window: float = 1.5, language: str = "zh",
                 compute_type: str = "int8"):
        from faster_whisper import WhisperModel
        self.window = window
        self.model = WhisperModel(model_size, device=device,
                                  compute_type=compute_type)
        self.language = language

    @staticmethod
    def _load_audio(audio_path: str) -> "np.ndarray":
        """ffmpeg 管道解码 → float32 mono 16k（绕开 av 版本兼容问题：
        av 19 移除了 faster-whisper 1.2.1 依赖的 metadata_errors 参数）。"""
        import subprocess
        import numpy as np
        proc = subprocess.run(
            ["ffmpeg", "-v", "quiet", "-i", audio_path,
             "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
            capture_output=True, check=True)
        return np.frombuffer(proc.stdout, dtype=np.float32)

    def transcribe_words(self, audio_path: str) -> List[dict]:
        """全段转写 → [{t0,t1,word}]（词级）。"""
        audio = self._load_audio(audio_path)
        segments, _info = self.model.transcribe(
            audio, language=self.language, word_timestamps=True,
            initial_prompt=PLAYER_PROMPT, vad_filter=True)
        words = []
        for seg in segments:
            for w in (seg.words or []):
                words.append({"t0": float(w.start), "t1": float(w.end),
                              "word": w.word.strip()})
        return words

    @staticmethod
    def match_keywords(words: List[dict]) -> List[KeywordHit]:
        """词表匹配（大小写/中英混合鲁棒）。"""
        hits = []
        for w in words:
            wl = w["word"].lower()
            for ev_type, kws in KEYWORDS.items():
                for kw in kws:
                    if kw.lower() in wl:
                        hits.append(KeywordHit(t=(w["t0"] + w["t1"]) / 2,
                                               word=w["word"], ev_type=ev_type,
                                               prob=0.7))
                        break
        return hits

    def shot_hits(self, audio_path: str) -> List[KeywordHit]:
        """一步到位：转写+匹配。"""
        return self.match_keywords(self.transcribe_words(audio_path))

    @staticmethod
    def hits_near(hits: List[KeywordHit], t: float,
                  window: Optional[float] = None) -> List[KeywordHit]:
        """取 t±window 内的命中（投票器用）。"""
        w = window if window is not None else 1.5
        return [h for h in hits if abs(h.t - t) <= w]
