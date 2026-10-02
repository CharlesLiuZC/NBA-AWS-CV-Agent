# -*- coding: utf-8 -*-
"""L2↔L4 集成：标定时间线 —— 把逐帧标定结果（H）按时间索引，供事件层投影。

职责（HANDOFF §7.2 / DATA_CONTRACT 置空规则）：
- 事件发生时找"同时镜段、时间最近"的有效 H，把球员 foot 像素投到半场英尺坐标；
- 场内判定（in_court，含 margin）：压掉看台近景举手等姿态源误报；
- zone 回填（court_model.zone_of 词表）+ 出手距离（篮筐欧氏距离，纯几何事实）；
- 找不到同时镜段有效 H → 返回 None（无证据不判——契约 I-2，事件保留不滤、zone 置空）；
- 切镜分段（cut 时间点分段，段内查找；跨段禁止外推——契约 I-4 的查找层对应物）。

用法（detect_events.py 内联标定路径）：
    tl = CalibrationTimeline()
    for rec in recs:
        if rec["cut"]: tl.cut(rec["t"]); calib.reset_carry()
        res = calib.process_frame(frame)
        if res.ok: tl.add(rec["t"], res)
    proj = tl.project(event_t, foot_x, foot_y)   # CourtProjection | None
"""
from __future__ import annotations

import bisect
import math
from collections import Counter
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from .court_model import BASKET, COURT_L, COURT_W, zone_of
from .calibrator import CalibrationResult

# 查找窗：分析网格 ~8.3Hz（帧距 0.12s），0.5s ≈ 4 格冗余。
# carry 帧龄由 CalibrationResult.quality（ecc_age 分级）把关，这里只管时间邻近。
MAX_DT_S = 0.5


@dataclass
class CourtProjection:
    """一次像素→半场投影的结果（事实层，不含猜测）。"""
    x_ft: float
    y_ft: float
    zone: str                    # zone_of 词表（paint/inner/midrange/three_out/…）
    dist_to_basket_ft: float
    in_court: bool               # 场内（含 margin）——姿态源误报过滤依据
    quality: str                 # ok / edge（carry 帧龄分级）
    method: str                  # keypoints / carry / ecc
    age_s: float                 # |事件 t - 所用标定帧 t|
    seg_id: int                  # 标定时间线段号（内部命名空间）


class CalibrationTimeline:
    """有效标定帧的按时间索引（切镜分段 + 段内最近邻查找）。"""

    def __init__(self, court_margin_ft: float = 6.0, max_dt_s: float = MAX_DT_S):
        """
        Args:
            court_margin_ft: 场内判定外扩裕量（英尺）。场边站人 0-6ft 属实，
                看台/特写观众投影通常远超 10ft——6ft 是"宽容保留"下限。
            max_dt_s: 事件时刻到最近有效标定帧的最大时距。
        """
        self.margin = float(court_margin_ft)
        self.max_dt_s = float(max_dt_s)
        self._cuts: List[float] = []            # 切镜时刻（升序）
        self._ts: List[float] = []              # 有效帧时刻（升序，与 _entries 对齐）
        self._entries: List[CalibrationResult] = []
        self._entry_segs: List[int] = []
        self._seg_frames: List[dict] = []       # 每段统计（含失败帧，供 segments 输出）
        self.why_counts: Counter = Counter()    # project 返回 None 的原因计数

    # ------------------------------------------------------------- 喂数据
    def cut(self, t: float) -> None:
        """切镜：此后 add 的帧归新段（先 cut 再 add 该帧）。"""
        self._cuts.append(t)
        self._seg_frames.append({"t0": t, "t1": t, "frames": 0, "ok": 0,
                                 "methods": {}})

    def add(self, t: float, res: CalibrationResult) -> None:
        """逐分析帧喂入标定结果（含失败帧——失败帧计入段统计但不入索引）。"""
        seg = len(self._cuts)
        if len(self._seg_frames) < seg + 1:
            self._seg_frames.append({"t0": t, "t1": t, "frames": 0, "ok": 0,
                                     "methods": {}})
        st = self._seg_frames[seg]
        st["t1"] = t
        st["frames"] += 1
        st["methods"][res.method] = st["methods"].get(res.method, 0) + 1
        if not res.ok:
            return
        st["ok"] += 1
        self._ts.append(t)
        self._entries.append(res)
        self._entry_segs.append(seg)

    # ------------------------------------------------------------- 投影
    def _seg_of(self, t: float) -> int:
        return bisect.bisect_right(self._cuts, t)

    def project(self, t: float, px: float, py: float) -> Optional[CourtProjection]:
        """事件时刻 t 的像素点 → 半场英尺。无同时镜段有效 H → None。
        失败原因累计到 self.why_counts（seg_no_entry / dt_exceeded / w_degenerate）。"""
        seg = self._seg_of(t)
        best_i, best_dt = None, 1e9
        for i in range(len(self._ts) - 1, -1, -1):     # 帧量小，倒序找段内最近
            if self._entry_segs[i] != seg:
                if best_i is not None:
                    break                                # 已离开命中区
                continue
            dt = abs(self._ts[i] - t)
            if dt < best_dt:
                best_i, best_dt = i, dt
            if best_dt == 0.0:
                break
        if best_i is None:
            self.why_counts["seg_no_entry"] += 1
            return None
        if best_dt > self.max_dt_s:
            self.why_counts["dt_exceeded"] += 1
            return None
        res = self._entries[best_i]
        v = res.h @ np.array([px, py, 1.0])
        if v[2] <= 1e-9:                # 相机后方/退化投影（w≤0）——不可信
            self.why_counts["w_degenerate"] += 1
            return None
        x, y = float(v[0] / v[2]), float(v[1] / v[2])
        in_court = (-self.margin <= x <= COURT_W + self.margin
                    and -self.margin <= y <= COURT_L + self.margin)
        return CourtProjection(
            x_ft=round(x, 2), y_ft=round(y, 2),
            zone=zone_of(x, y),
            dist_to_basket_ft=round(math.hypot(x - BASKET[0], y - BASKET[1]), 2),
            in_court=in_court,
            quality=res.quality, method=res.method,
            age_s=round(best_dt, 3), seg_id=seg,
        )

    # ------------------------------------------------------------- 段级输出
    def segments_summary(self) -> List[dict]:
        """段级标定摘要（events.json segments 段——calib_origin/coverage）。"""
        out = []
        for i, st in enumerate(self._seg_frames):
            n, ok = st["frames"], st["ok"]
            keyframe_methods = {k: v for k, v in st["methods"].items()
                                if k in ("keypoints", "manual")}
            out.append({
                "seg_id": i,
                "t": [round(st["t0"], 2), round(st["t1"], 2)],
                "frames": n,
                "valid_frames": ok,
                "coverage": round(ok / n, 3) if n else 0.0,
                # auto_motion 为主路径（v3.0 死守项）；manual 须显式 origin
                "calib_origin": ("manual" if "manual" in keyframe_methods
                                 else "auto_motion"),
                "method_hist": st["methods"],
            })
        return out
