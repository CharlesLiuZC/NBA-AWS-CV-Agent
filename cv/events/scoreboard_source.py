# -*- coding: utf-8 -*-
"""L4 证据源二：比分牌源 —— 底部 ESPN 比分条分数带突变检测（make 硬证据）。

本工作区实测定位（2026-10-02，t=3300/3310 实战帧，DATA_ASSETS_AUDIT §3.1）：
- 1080P 下 ESPN 比分条 y≈967–1042，x≈460–1460；静态布局：
  [ESPN logo][DAL <分数>][HOU <分数>][1ST <时钟>][19]
- 比分数字区 x 位置全场景固定（转播图形静态）→ **band-diff**：
  监控 away/home 两个分数带的白像素量，突变（≥阈值+连续确认）= 得分变化。

工程决策（12h 原则）：不做逐字 OCR——通用字符分割在紧密排版下脆弱；
分数**值**由官方数据适配器（api.nba.cn 逐投序列对齐）回填，本源只提供
「哪队何时得分」的硬证据（比分变化必然改数字，像素不会撒谎）。
两源互补：band-diff（何时）+ official align（几分/谁投）——契约 I-2 不猜值。
"""
from __future__ import annotations

import cv2
import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Tuple

# 1080P ESPN 底部比分条（全帧比例）：x0,y0,x1,y1
ROI_FRAC = (0.24, 0.895, 0.76, 0.965)
# ROI 内部分数带（比例）：away=DAL 分数区，home=HOU 分数区（静态布局实测）
AWAY_BAND = (0.205, 0.08, 0.245, 0.70)
HOME_BAND = (0.375, 0.08, 0.425, 0.70)


@dataclass
class ScoreboardReading:
    t: float
    away_band_px: int            # away 分数带白像素量
    home_band_px: int
    changed: Optional[str]       # 'away' | 'home' | None（连续确认后的判定）
    ok: bool                     # 比分条可见（白像素总量达标）


class ScoreboardSource:
    """底部比分条 band-diff 读取器（make 硬证据源）。"""

    def __init__(self, roi_frac: Tuple = ROI_FRAC,
                 away_band: Tuple = AWAY_BAND, home_band: Tuple = HOME_BAND,
                 frame_size=(1920, 1080), min_white_px: int = 4000,
                 change_frac: float = 0.25, change_min_px: int = 120,
                 confirm_frames: int = 2):
        """
        Args:
            change_frac: band 白像素相对变化阈值（0.25 = ±25%）
            change_min_px: 绝对最小变化像素（防噪声）
            confirm_frames: 连续 N 帧确认（防战报条/高亮闪烁）
        """
        self.roi_frac = roi_frac
        self.away_band = away_band
        self.home_band = home_band
        self.w, self.h = frame_size
        self.min_white_px = min_white_px
        self.change_frac = change_frac
        self.change_min_px = change_min_px
        self.confirm_frames = confirm_frames
        self._prev: Optional[Tuple[int, int]] = None   # 稳定基准 (away,home)
        self._cand_team: Optional[str] = None
        self._cand_streak = 0

    # ------------------------------------------------------------- helpers
    def _crop(self, frame: np.ndarray) -> np.ndarray:
        x0, y0, x1, y1 = self.roi_frac
        H, W = frame.shape[:2]
        return frame[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)]

    @staticmethod
    def _white_mask(roi_bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2HSV)
        m = ((hsv[..., 2] > 190) & (hsv[..., 1] < 90)).astype(np.uint8) * 255
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((2, 2), np.uint8))
        return m

    def _band_px(self, mask: np.ndarray, band: Tuple) -> int:
        x0, y0, x1, y1 = band
        h, w = mask.shape
        sub = mask[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        return int((sub > 0).sum())

    # --------------------------------------------------------------- read
    def read(self, frame: np.ndarray, t: float) -> ScoreboardReading:
        """读一帧：band 白像素 + 突变判定。

        状态机关键：**基准只在稳定时更新**（|Δ| < 阈值才刷新 _prev）。
        原因：ESPN 比分变化带翻牌动画——若每帧刷新基准，渐进变化每帧增量
        都小于阈值，永远无法触发（实测漏报 2/3 得分）。基准冻结后，动画
        期间累计差持续超阈值 → 动画完成即触发。"""
        roi = self._crop(frame)
        mask = self._white_mask(roi)
        total = int((mask > 0).sum())
        away_px = self._band_px(mask, self.away_band)
        home_px = self._band_px(mask, self.home_band)
        ok = total >= self.min_white_px
        changed = None
        if ok and self._prev is not None:
            pa, ph = self._prev
            da, dh = away_px - pa, home_px - ph
            # 取变化更大的队作为候选（同一时刻一般只有一队得分）
            team, delta, base = (("away", da, pa) if abs(da) >= abs(dh)
                                 else ("home", dh, ph))
            thr = max(self.change_min_px, self.change_frac * max(base, 1))
            if abs(delta) >= thr:
                if self._cand_team == team:
                    self._cand_streak += 1
                else:
                    self._cand_team, self._cand_streak = team, 1
                if self._cand_streak >= self.confirm_frames and delta > 0:
                    changed = team                 # 只报增加（得分）
                    self._prev = (away_px, home_px)  # 吸收新状态
                    self._cand_team, self._cand_streak = None, 0
                # delta<0（样式收缩）到确认也不报；基准保持冻结等稳定
            else:
                self._cand_team, self._cand_streak = None, 0
                self._prev = (away_px, home_px)    # 稳定 → 更新基准
        elif ok:
            self._prev = (away_px, home_px)
        return ScoreboardReading(t, away_px, home_px, changed, ok)

    # ------------------------------------------------------- 比分差分事件
    def feed(self, reading: ScoreboardReading) -> List[dict]:
        """reading.changed → make 事件（delta 值未知=1，粒度由官方数据对齐）。"""
        if reading.changed in ("away", "home"):
            return [{"team": reading.changed, "delta": 1, "t": reading.t,
                     "type": "make", "value_known": False}]
        return []

    def reset(self) -> None:
        """切镜/新段：清基准（转场样式可能切换）。"""
        self._prev = None
        self._cand_team, self._cand_streak = None, 0
