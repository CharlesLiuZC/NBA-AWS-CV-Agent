# -*- coding: utf-8 -*-
"""L4 融合投票器：多源证据 → events[]（DATA_CONTRACT §6 契约输出）。

投票规则（TECH_STACK §4）：
- 三选二起判：pose / scoreboard / audio 中 ≥2 源支持 → narrate 候选；
- conf < 0.6 → 只叠加不解说（narrate=False）；
- scoreboard 的 make 是硬证据（比分差分不可能撒谎）；
- 融合产物 = DATA_CONTRACT events[]：{id,type,t,actors,zone,conf,verify,narrate}；
- 永不猜：无证据链的候选丢弃（宁缺勿滥——I-2）。
"""
from __future__ import annotations

import uuid
from typing import Dict, List, Optional

from .pose_shot_detector import PoseShotEvent

# 权重：scoreboard make 是硬证据
W = {"pose": 0.45, "scoreboard": 0.55, "audio": 0.30}
NARRATE_MIN_CONF = 0.6
MATCH_WINDOW_S = 3.0     # 出手事件与证据源的时间匹配窗


class EventFusionVoter:
    def __init__(self, match_window_s: float = MATCH_WINDOW_S,
                 make_window_s: float = 5.0):
        self.match_window = match_window_s
        self.make_window = make_window_s

    # ---------------------------------------------------------------- fuse
    def fuse(self, pose_events: List[PoseShotEvent],
             make_events: List[dict],
             audio_hits: Optional[List] = None) -> List[dict]:
        """三源融合 → DATA_CONTRACT events[]（type=shot/make/miss）。

        Args:
            pose_events: 姿态源出手事件（时间序）
            make_events: 比分牌差分 [{team,delta,t,type:'make'}]
            audio_hits: 词检命中 [{t, ev_type, prob}]（KeywordHit 或 dict）
        """
        audio_hits = audio_hits or []
        events: List[dict] = []
        used_makes = set()

        for pe in pose_events:
            # 姿态为基础源（verify 首位）
            verify = ["pose"]
            conf = W["pose"]
            # 音轨：出手词命中（±match_window）
            a = self._nearest_audio(audio_hits, pe.t, "shot")
            if a is not None:
                verify.append("audio")
                conf += W["audio"]
            # 比分牌：出手后 make_window 内有 make → shot+make；否则 miss 候选
            mk = self._nearest_make(make_events, pe.t, used_makes)
            if mk is not None:
                verify.append("scoreboard")
                conf += W["scoreboard"]
                used_makes.add(id(mk))
                etype = "make"
                conf = min(1.0, max(conf, 0.75))       # 硬证据抬底
            else:
                etype = "shot"
            conf = min(1.0, conf)
            events.append({
                "id": f"e{uuid.uuid4().hex[:6]}",
                "type": etype,
                "t": [round(pe.t, 3), round(pe.t + 0.3, 3)],
                "actors": [[pe.player_seg, pe.player_id]],
                "zone": getattr(pe, "zone", "") or "",   # L2 回填（court_model 词表）
                "conf": round(conf, 2),
                "verify": "+".join(verify),
                "narrate": bool(conf >= NARRATE_MIN_CONF and len(verify) >= 2),
                "make": etype == "make",
            })
        # 未匹配 pose 的孤立 make（比分变了但姿态没抓到——漏检补偿）
        for mk in make_events:
            if id(mk) in used_makes:
                continue
            events.append({
                "id": f"e{uuid.uuid4().hex[:6]}",
                "type": "make", "t": [round(mk["t"], 3), round(mk["t"], 3)],
                "actors": [], "zone": "",
                "conf": 0.75, "verify": "scoreboard",
                "narrate": False,       # 单源 → 只叠加
                "make": True,
            })
        events.sort(key=lambda e: e["t"][0])
        return events

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _nearest_audio(hits, t, ev_type):
        best, bd = None, 1e9
        for h in hits:
            if getattr(h, "ev_type", None) != ev_type and \
                    not (isinstance(h, dict) and h.get("ev_type") == ev_type):
                continue
            ht = h.t if hasattr(h, "t") else h["t"]
            d = abs(ht - t)
            if d < bd:
                bd, best = d, h
        return best if bd <= MATCH_WINDOW_S else None

    def _nearest_make(self, makes, t, used):
        best, bd = None, 1e9
        for m in makes:
            if id(m) in used:
                continue
            d = m["t"] - t          # make 在出手之后
            if -1.0 <= d <= self.make_window and d < bd:
                bd, best = d, m
        return best
