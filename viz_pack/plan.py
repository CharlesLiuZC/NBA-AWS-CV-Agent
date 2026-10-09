# -*- coding: utf-8 -*-
"""viz_pack 图层计划层 — WorldState/VisualSpec → 与像素无关的渲染计划。

计划即合同:同一份 plan 同时喂给
  · raster.py   → overlay RGBA PNG 序列(视频叠加器)
  · frontend.py → web/data.json + viewer(前端)
两层消费同一事实,杜绝"成片一套、前端一套"的口径分叉。

layer 通用字段: {kind, badge, claim_id, ...几何(px)};kind 白名单:
  marker/tail/event/caption/corridor/time_band/end_card(事实模式同屏 kind≤4,V8 口径)。
"""
from __future__ import annotations

from .contracts import (foot_px, possessor_of, seg_of, source_frame_index,
                        visible_claim_ids)

TAIL_SEC = 2.5          # 尾迹窗(秒),与 L8 v1 一致
TAIL_MAXPTS = 24
SEG_GAP_S = 1.0         # v1 无 seg 时,行距超过此值视为换段(I-4)
MAX_HOLD_S = 2.0        # 单状态最长驻留(防陈旧状态挂屏,I-3 的展示侧兜底)

EVENT_CN = {
    "make": "命中!", "shot": "出手", "miss": "未中",
    "possession_change": "球权转换", "screen_begin": "掩护", "screen_end": "掩护结束",
    "turnover": "失误", "rebound": "篮板", "foul": "犯规",
}


def _badge_of(kind_hint: str | None) -> str:
    return kind_hint if kind_hint in ("O", "D", "S", "F") else "O"


# ── 事实模式:worldstate → states ────────────────────────────────────────────

def facts_plan(rows: list[dict], team_map: dict[int, str], fps: float,
               width: int | None = None, height: int | None = None,
               claims: dict | None = None) -> dict:
    """唯一事实源 worldstate.jsonl → 逐行渲染计划。

    I-1: ball.xy(英尺)绝不映射像素——图层无球几何;
    I-2: possession 四态纪律(见 contracts.possessor_of);
    I-4: 尾迹按段隔离,不跨段连线。
    """
    visible, gated_claims = visible_claim_ids(claims)
    return _facts_impl(rows, team_map, fps, width, height, claims,
                       visible, gated_claims, [])


def _facts_impl(rows, team_map, fps, width, height, claims, visible, gated_claims, states):
    stats = {"stale_rows_dropped": 0, "possession_unknown_suppressed": 0,
             "tail_bridges": 0, "hold_capped_gaps": 0}
    # 段键与尾迹历史:pid → [(t, foot)]
    hist: dict[str, list[tuple[float, list[float]]]] = {}
    cur_seg: tuple = ()
    prev_t: float | None = None

    for i, row in enumerate(rows):
        t = float(row["timestamp"])
        seg = seg_of(row)
        if seg == (None,):
            seg = ("derived", 0) if prev_t is None or t - prev_t <= SEG_GAP_S else ("derived", id(row))
        if seg != cur_seg:
            hist.clear()          # I-4: 换段即清历史,尾迹绝不跨段
            cur_seg = seg
        prev_t = t

        layers = []
        players = {p["player_id"]: p for p in row.get("players") or []}
        possessor = possessor_of(row)
        if ball_state_unknown(row):
            stats["possession_unknown_suppressed"] += 1

        # L-tail:本帧在场球员的段内历史
        for pid, p in sorted(players.items()):
            foot = foot_px(p)
            if foot is None:
                continue
            hist.setdefault(pid, []).append((t, foot))
            pts = [xy for (tt, xy) in hist[pid] if t - tt <= TAIL_SEC][-TAIL_MAXPTS:]
            if len(pts) >= 3:
                layers.append({"kind": "tail", "badge": "O", "claim_id": None,
                               "pid": pid, "points_px": [[round(x, 2), round(y, 2)]
                                                         for x, y in pts]})

        # L-marker:脚点标记(possessor 加环,不算独立类别)
        for pid, p in sorted(players.items()):
            foot = foot_px(p)
            if foot is None:
                continue
            team = p.get("team") or team_map.get(p.get("track_id"), "unknown")
            layers.append({
                "kind": "marker", "badge": "O", "claim_id": None,
                "pid": pid, "team": team,
                "xy": [round(foot[0], 2), round(foot[1], 2)],
                "label": str(p.get("track_id", pid)),
                "possessor_ring": pid == possessor,
            })

        # L-event:as-of 挂载事件 → 金环(actors 脚点)+中文卡
        for ev in row.get("events") or []:
            etype = ev.get("type", "")
            for pid in ev.get("actors") or []:
                p = players.get(pid)
                foot = foot_px(p) if p else None
                if foot is None:
                    continue
                layers.append({"kind": "event", "badge": "O", "claim_id": None,
                               "pid": pid, "xy": [round(foot[0], 2), round(foot[1], 2)],
                               "etype": etype})
            text = EVENT_CN.get(etype, etype)
            if ev.get("zone"):
                text += f" · {ev['zone']}"
            if ev.get("conf") is not None:
                text += f"  conf={float(ev['conf']):.2f}"
            layers.append({"kind": "caption", "badge": "O", "claim_id": None,
                           "line": 1, "text": text, "tone": "gold" if etype == "make" else "white"})

        states.append({
            "state_id": f"f{i:04d}",
            "source_t": round(t, 3),
            "frame_index": source_frame_index(row, fps),
            "duration_s": None,   # 由收尾步按行距填
            "layers": layers,
        })

    # 驻留时长:下一行时刻差;>MAX_HOLD 截断(陈旧不挂屏)
    for i, st in enumerate(states):
        if i + 1 < len(states):
            dt = round(states[i + 1]["source_t"] - st["source_t"], 3)
        else:
            dt = 0.5
        if dt > MAX_HOLD_S:
            dt = 0.5
            stats["hold_capped_gaps"] += 1
        st["duration_s"] = max(dt, 1.0 / max(fps, 1.0))

    by_kind, by_badge = {}, {}
    for st in states:
        for l in st["layers"]:
            by_kind[l["kind"]] = by_kind.get(l["kind"], 0) + 1
            by_badge[str(l["badge"])] = by_badge.get(str(l["badge"]), 0) + 1
    return {
        "mode": "facts",
        "size": [width, height] if width and height else None,
        "fps": fps,
        "states": states,
        "claims_gate": {"total": (len(claims.get("claims", [])) if claims else 0),
                        "visible": len(visible) if claims else 0,
                        "gated": gated_claims if claims else 0},
        "stats": stats,
        "summary": {"state_count": len(states), "layers_by_kind": dict(sorted(by_kind.items())),
                    "layers_by_badge": dict(sorted(by_badge.items(), key=lambda kv: str(kv[0])))},
    }


def ball_state_unknown(row: dict) -> bool:
    """统计用:该行有 possessor 记录但按 I-2 四态纪律被抑制高亮。"""
    ball = row.get("ball") or {}
    return bool(ball.get("possessor")) and possessor_of(row) is None


# ── Hero 模式:visual_spec → states(唯一输入=spec,零事实重算) ───────────────

def spec_plan(spec: dict, claims: dict | None = None) -> dict:
    """renderer_contract.sole_input=visual_spec.json;本函数只做 spec layer →
    渲染 layer 的形态映射与门控,几何原样透传(px)。"""
    if claims is not None:
        visible, gated_claims = visible_claim_ids(claims)
    else:
        visible, gated_claims = None, 0   # 无 claims 图 → 信任 spec 自身门控
    gated_layers = 0
    states: list[dict] = []

    for occ in spec.get("occurrences") or []:
        oid = occ["occurrence_id"]
        pres0, pres1 = [float(v) for v in occ["presentation_t_range"]]
        if visible is not None:
            # claims 图在场:只放行 visible 集合(空集=全部门控,不因"无可见"而放行)
            layers_in = [l for l in (occ.get("layers") or [])
                         if l.get("claim_id") in visible]
        else:
            layers_in = list(occ.get("layers") or [])
        gated_layers += len(occ.get("layers") or []) - len(layers_in)
        # freeze 段按 beats 切分呈现状态;其余 occurrence 整段一状态
        cuts = [pres0] + [float(b["at_presentation_s"]) for b in (occ.get("beats") or [])
                          if pres0 < float(b["at_presentation_s"]) < pres1] + [pres1]
        cuts = sorted(set(cuts))
        for j, (a, b) in enumerate(zip(cuts, cuts[1:])):
            active_ids = set()
            for bi, beat in enumerate(occ.get("beats") or []):
                if abs(float(beat["at_presentation_s"]) - a) < 1e-6:
                    active_ids = set(beat.get("layers") or [])
            seg_layers = []
            for l in layers_in:
                if active_ids and l["layer_id"] not in active_ids:
                    continue
                mapped = _map_spec_layer(l)
                if mapped:
                    if isinstance(mapped, list):
                        seg_layers.extend(mapped)
                    else:
                        seg_layers.append(mapped)
            states.append({
                "state_id": f"{oid}-s{j}",
                "source_t": round(a, 3),
                "frame_index": None,
                "duration_s": round(b - a, 3),
                "layers": seg_layers,
            })

    end = spec.get("end_card")
    if end:
        r0, r1 = [float(v) for v in end["presentation_t_range"]]
        states.append({
            "state_id": "endcard",
            "source_t": r0,
            "frame_index": None,
            "duration_s": round(r1 - r0, 3),
            "layers": [{"kind": "end_card", "badge": None, "claim_id": None,
                        "product_line": end.get("product_line", ""),
                        "badges": end.get("badges") or {}}],
        })

    by_kind, by_badge = {}, {}
    for st in states:
        for l in st["layers"]:
            by_kind[l["kind"]] = by_kind.get(l["kind"], 0) + 1
            by_badge[str(l["badge"])] = by_badge.get(str(l["badge"]), 0) + 1
    return {
        "mode": "hero",
        "size": None,   # 由 CLI 参数/合成视频定
        "fps": 25.0,
        "states": states,
        "claims_gate": {"total": (len(claims.get("claims", [])) if claims else 0),
                        "visible": len(visible) if claims else 0,
                        "gated": gated_claims if claims else 0},
        "stats": {"stale_rows_dropped": 0, "possession_unknown_suppressed": 0,
                  "tail_bridges": 0, "hold_capped_gaps": 0, "gated_layers": gated_layers},
        "summary": {"state_count": len(states), "layers_by_kind": dict(sorted(by_kind.items())),
                    "layers_by_badge": dict(sorted(by_badge.items(), key=lambda kv: str(kv[0])))},
    }


def _map_spec_layer(l: dict) -> dict | None:
    """spec layer → 渲染 layer(几何透传,零重算)。"""
    t = l.get("type")
    badge = _badge_of(l.get("badge"))
    base = {"badge": badge, "claim_id": l.get("claim_id")}
    if t == "role_highlight":
        g = l.get("geometry") or {}
        out = []
        holder = g.get("holder") or {}
        if holder.get("foot_px"):
            out.append({"kind": "marker", "label": holder.get("label") or holder.get("track_id", ""),
                        "xy": holder["foot_px"], "possessor_ring": True,
                        "fade": l.get("fade"), **base})
        for d in g.get("defenders") or []:
            if d.get("foot_px"):
                out.append({"kind": "marker", "label": f"D{d.get('track_id', '')}",
                            "xy": d["foot_px"], "possessor_ring": False,
                            "distance_to_corridor_px": d.get("distance_to_corridor_px"), **base})
        receiver = g.get("receiver") or {}
        if receiver.get("foot_px"):
            out.append({"kind": "marker", "label": receiver.get("label") or "接应",
                        "xy": receiver["foot_px"], "possessor_ring": False, **base})
        anchors = l.get("anchors") or []
        if anchors:
            pts = [a["holder_foot_px"] for a in anchors if a.get("holder_foot_px")]
            trail = []
            for a in anchors:
                row_pts = []
                if a.get("holder_foot_px"):
                    row_pts.append(a["holder_foot_px"])
                for _, xy in sorted((a.get("defenders_foot_px") or {}).items()):
                    row_pts.append(xy)
                trail.append(row_pts)
            out.append({"kind": "tail", "points_px": pts, "anchor_trail": trail,
                        "anchor_t": [a.get("t_s") for a in anchors], **base})
        return out or None
    if t == "corridor":
        g = l.get("geometry") or {}
        return {"kind": "corridor", "points_px": g.get("points_px") or [],
                "half_width_px": float(g.get("half_width_px") or 40.0),
                "window_bracket": g.get("window_bracket"),
                "assumption_group": l.get("assumption_group"), **base}
    if t == "time_band":
        b = l.get("band") or {}
        return {"kind": "time_band", "band_kind": b.get("kind"),
                "range_s": b.get("range_s"), "zero_cross": b.get("zero_cross"),
                "basis": b.get("basis"), "ordering_claim": l.get("ordering_claim"), **base}
    if t == "caption":
        return {"kind": "caption", "text": l.get("text", ""), "line": int(l.get("line", 1)),
                "tone": "white", **base}
    return None
