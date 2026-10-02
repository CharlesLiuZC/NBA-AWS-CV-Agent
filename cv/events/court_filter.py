# -*- coding: utf-8 -*-
"""L4 court 过滤：L2 投影证据 → 姿态事件三道过滤（HANDOFF §7.2）。

过滤带（2026-10-02 快攻段实测校准——消失线附近投影在 w≤0 与数百英尺
爆炸值间震荡，场外距离本身可区分真实几何与外推失效）：
  1. off_court   —— 投影在场外 2~60ft（看台/替补席真实几何）→ 丢弃；
  2. blow_up     —— 场外 >60ft（消失线外推爆炸，非可信证据）→ 保留不滤、
     zone 留空（I-2：无证据不判；w≤0 退化同理）；
  3. implausible —— 场内但出手位置不合物理（dist>max_shot_dist 或出界
     >2ft）→ 丢弃（与 min_person_h 同类的物理先验，非猜测）；
  4. burst       —— 同镜段 burst_window_s 内的后续出手候选 → 丢弃
     （庆祝连发/同一投篮动作重复触发；两次真实出手间隔物理上 ≥1.5s）。

  双源 make 由融合层先行匹配——scoreboard 硬证据不受本过滤影响；
  本过滤只压姿态单源候选的误报。
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from .pose_shot_detector import PoseShotEvent

# 物理先验默认值（NBA 出手分布：>35ft heave 占比 <1%；底线外出手=违例）
MAX_SHOT_DIST_FT = 35.0
EDGE_FT = 2.0          # 线外 ≤2ft 视为压线（真实射手落点容差）
OFFCOURT_MAX_FT = 60.0  # 场外 >60ft = 单应外推爆炸区（无证据）
BURST_WINDOW_S = 1.5


def _beyond_ft(x: float, y: float) -> float:
    """点到位球场矩形外的最大越界距离（ft；场内为 0）。"""
    return max(-x, x - 50.0, -y, y - 47.0, 0.0)


def court_filter(pose_events: List[PoseShotEvent], timeline,
                  max_shot_dist_ft: float = MAX_SHOT_DIST_FT,
                  edge_ft: float = EDGE_FT,
                  offcourt_max_ft: float = OFFCOURT_MAX_FT,
                  burst_window_s: float = BURST_WINDOW_S) -> Tuple[List, dict]:
    """投影过滤 + zone/dist 回填。返回 (kept_events, stats)。"""
    kept: List[PoseShotEvent] = []
    dropped_off: List[dict] = []
    dropped_impl: List[dict] = []
    dropped_burst: List[dict] = []
    no_ev = 0
    last_kept_t: dict = {}          # seg_id -> 最近保留事件 t（burst 抑制用）

    for pe in pose_events:
        proj = None
        if timeline is not None and pe.foot_px is not None:
            proj = timeline.project(pe.t, pe.foot_px[0], pe.foot_px[1])
        if proj is not None:
            beyond = _beyond_ft(proj.x_ft, proj.y_ft)
            if beyond > offcourt_max_ft:
                no_ev += 1           # 外推爆炸：无证据（保留、zone 空）
            elif beyond > edge_ft:
                dropped_off.append(_detail(pe, proj))   # 看台/替补席
                continue
            elif proj.dist_to_basket_ft > max_shot_dist_ft:
                dropped_impl.append(_detail(pe, proj))  # heave/中圈
                continue
            else:
                pe.zone = proj.zone
        else:
            no_ev += 1               # 标定缺口/w 退化：无证据不判（I-2）
        # burst 抑制：同段窗口内已保留过更早候选 → 丢（含无证据事件——
        # 庆祝连发常发生在标定缺口附近；无证据保留权交给时间窗仲裁）
        lt = last_kept_t.get(pe.player_seg)
        if lt is not None and pe.t - lt < burst_window_s:
            dropped_burst.append(_detail(pe, proj))
            continue
        last_kept_t[pe.player_seg] = pe.t
        kept.append(pe)

    stats = {
        "total": len(pose_events), "kept": len(kept),
        "dropped_offcourt": len(dropped_off),
        "dropped_implausible": len(dropped_impl),
        "dropped_burst": len(dropped_burst),
        "no_calibration": no_ev,
        "dropped_offcourt_detail": dropped_off,
        "dropped_implausible_detail": dropped_impl,
        "dropped_burst_detail": dropped_burst,
        "calib_why_none": dict(timeline.why_counts) if timeline is not None else None,
    }
    return kept, stats


def _detail(pe: PoseShotEvent, proj: Optional[object]) -> dict:
    d = {"t": round(pe.t, 3), "seg": pe.player_seg, "id": pe.player_id}
    if proj is not None:
        d["xy_ft"] = [proj.x_ft, proj.y_ft]
        d["dist_ft"] = proj.dist_to_basket_ft
        d["zone"] = proj.zone
    return d
