# -*- coding: utf-8 -*-
"""L4 证据源一：姿态源 —— kpts17 几何出手检测（事件设计球无关）。

判定逻辑（COCO-17 关键点，纯几何，TECH_STACK §4"姿态"主源）：
- 投篮姿态：任一手腕（9/10）高于同侧肘 + 高于头顶（鼻子 y）→ "手臂上举"
- 起跳时序：髋（11/12）中点 y 在 ~0.4s 内先降后升幅 ≥ 阈值（屈膝→起跳）
- 出手事件 = 上举状态从 False→True 的边沿 + 其前 0.5s 内有起跳迹象（可选加分）
- 结束条件：手腕回落至肩线以下 → 状态复位（一次出手一个事件）

局限（如实）：
- 封盖/传球过头也会举臂 → 需要与"朝筐方向位移/距离篮筐距离"软校验（optional basket_px）
- 单目无球位 → "出手"非"传球"的区分交给投票器（比分牌/音轨源仲裁）
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

# COCO-17 索引
NOSE, L_SHO, R_SHO, L_ELB, R_ELB, L_WRI, R_WRI = 0, 5, 6, 7, 8, 9, 10
L_HIP, R_HIP = 11, 12
L_ANK, R_ANK = 15, 16

UP_HOLD_S = 0.15      # 上举需保持时长（防挥手误报）
JUMP_LOOKBACK_S = 0.6  # 起跳迹象回看窗
JUMP_MIN_FRAC = 0.04   # 髋部上升幅度 / 画面高（1080p ≈ 43px）


@dataclass
class PoseShotEvent:
    t: float                  # 出手时刻（上举边沿时刻）
    player_seg: int
    player_id: int
    conf: float
    jump_boost: bool = False  # 前窗内检测到起跳
    est_xfg_hint: Optional[float] = None  # 预留：由标定距离换算（本模块不填）
    foot_px: Optional[tuple] = None  # bbox 底中点 (x, y)——L2 投影/court 过滤用
    zone: str = ""            # 由标定层回填（court_model.zone_of 词表；无标定留空）


@dataclass
class _PlayerTrk:
    up_since: Optional[float] = None
    hip_y_hist: List = field(default_factory=list)   # [(t, y)]
    last_up_edge_t: float = -1e9


class PoseShotDetector:
    """逐帧喂入 tracks（rtchain FrameRecord.players），输出出手事件。"""

    def __init__(self, kpt_conf: float = 0.35, up_hold_s: float = UP_HOLD_S,
                 jump_lookback_s: float = JUMP_LOOKBACK_S,
                 jump_min_frac: float = JUMP_MIN_FRAC,
                 frame_h: float = 1080.0,
                 min_person_h: float = 130.0):
        """
        Args:
            min_person_h: bbox 高度下限（px）——剔除观众席/看台误报
                （features_all.csv 先验：场上球员 ph≈130-190 @1080p；
                实测不设限会把观众/啦啦队举臂全判成出手）。
        """
        self.kpt_conf = kpt_conf
        self.up_hold_s = up_hold_s
        self.jump_lookback_s = jump_lookback_s
        self.jump_min_frac = jump_min_frac * frame_h
        self.min_person_h = min_person_h
        self._trks: dict = {}          # (seg_id, id) -> _PlayerTrk
        self._events: List[PoseShotEvent] = []
        self._fired: set = set()       # (seg,id,round(t,1)) 防重

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _foot_px(p: dict) -> Optional[tuple]:
        """脚部像素：踝点中点优先（遮挡时 bbox 底边过高，会落在场地平面
        消失线上方 → 投影 w≤0 退化）；踝点缺失回退 bbox 底中点。"""
        k = p.get("kpts17")
        if k and len(k) == 17 and k[L_ANK][2] > 0.3 and k[R_ANK][2] > 0.3:
            return (round((k[L_ANK][0] + k[R_ANK][0]) / 2.0, 1),
                    round((k[L_ANK][1] + k[R_ANK][1]) / 2.0, 1))
        bbox = p.get("bbox")
        if bbox:
            return (round((bbox[0] + bbox[2]) / 2.0, 1), round(bbox[3], 1))
        return None

    @staticmethod
    def _arm_up(k: list) -> bool:
        """任一侧：腕高于肘 且 腕高于鼻（头顶方向）。关键点低置信按缺失。"""
        def conf(i):
            return k[i][2] if i < len(k) else 0.0

        def y(i):
            return k[i][1]
        ok_nose = conf(NOSE) > 0.3
        for wri, elb in ((L_WRI, L_ELB), (R_WRI, R_ELB)):
            if conf(wri) < 0.3 or conf(elb) < 0.3:
                continue
            above_elb = y(wri) < y(elb)
            above_head = (y(wri) < y(NOSE)) if ok_nose else True
            if above_elb and above_head:
                return True
        return False

    def _jump_seen(self, trk: _PlayerTrk, t: float) -> bool:
        """回看窗内：髋 y 先升（下蹲）后降（起跳）→ 上升幅度 ≥ 阈值。
        像素 y 向下为正：起跳 = y 减小。"""
        hist = [(tt, yy) for tt, yy in trk.hip_y_hist
                if t - self.jump_lookback_s <= tt <= t]
        if len(hist) < 3:
            return False
        ys = [yy for _, yy in hist]
        rise = max(ys) - min(ys)          # 下蹲到起跳的落差
        return rise >= self.jump_min_frac

    # ------------------------------------------------------------- process
    def process_frame(self, seg_id: int, t: float, players: list) -> List[PoseShotEvent]:
        out: List[PoseShotEvent] = []
        seen = set()
        for p in players:
            k = p.get("kpts17")
            if not k:
                continue
            bbox = p.get("bbox")
            if bbox and (bbox[3] - bbox[1]) < self.min_person_h:
                continue   # 观众席/看台（身高不足）
            key = (seg_id, p["id"])
            seen.add(key)
            trk = self._trks.setdefault(key, _PlayerTrk())
            up = self._arm_up(k)
            hips = [k[L_HIP], k[R_HIP]]
            hip_y = None
            if hips[0][2] > 0.3 and hips[1][2] > 0.3:
                hip_y = (hips[0][1] + hips[1][1]) / 2
                trk.hip_y_hist.append((t, hip_y))
                if len(trk.hip_y_hist) > 90:      # 3s@30fps 上限
                    trk.hip_y_hist.pop(0)
            now = trk.up_since
            if up and now is None:
                trk.up_since = t                   # 上举开始
            elif up and now is not None and (t - now) >= self.up_hold_s:
                fire_key = (seg_id, p["id"], round(t, 1))
                if fire_key not in self._fired and (t - trk.last_up_edge_t) > 1.0:
                    jump = self._jump_seen(trk, t)
                    conf = 0.62 + (0.13 if jump else 0.0)
                    foot = self._foot_px(p)
                    ev = PoseShotEvent(t=t, player_seg=seg_id, player_id=p["id"],
                                       conf=round(conf, 2), jump_boost=jump,
                                       foot_px=foot)
                    out.append(ev)
                    self._events.append(ev)
                    self._fired.add(fire_key)
                    trk.last_up_edge_t = t
                    trk.up_since = None            # 单次出手一个事件
            elif not up:
                trk.up_since = None
        # 消失的 track 清理（防泄漏）
        for key in list(self._trks):
            if key not in seen:
                # 保留 hist 以防短暂丢帧；由调用方在切镜时 reset()
                pass
        return out

    def reset_segment(self, seg_id: int) -> None:
        """NFR-3：切镜清空该 segment 的跟踪状态（I-4）。"""
        for key in [k for k in self._trks if k[0] == seg_id]:
            del self._trks[key]

    @property
    def events(self) -> List[PoseShotEvent]:
        return list(self._events)
