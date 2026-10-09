# -*- coding: utf-8 -*-
"""viz_pack 输入契约层 — 只读装 WorldState / VisualSpec / claims / run meta。

红线:本模块(及整个 viz_pack)不出现任何原始观测文件名;事实唯一来源=
唯一 writer 产物 worldstate.jsonl 与其下游 claim/VisualSpec 编译产物。
"""
from __future__ import annotations

import json
from pathlib import Path


class ContractError(RuntimeError):
    """输入不满足合同(fail-close,不猜)。"""


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_meta(run_dir: Path) -> dict:
    p = Path(run_dir) / "meta.json"
    if not p.exists():
        raise ContractError(f"run 缺 meta.json: {p}")
    return load_json(p)


def load_worldstate(path: Path) -> list[dict]:
    """唯一事实源逐行装入(按 timestamp 升序);行内 stale 真值→丢弃(I-3)。"""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("stale"):
            continue  # I-3: 超龄/失效状态禁止进入展示
        rows.append(row)
    rows.sort(key=lambda r: (float(r["timestamp"]), int(r.get("frame_id", 0))))
    if not rows:
        raise ContractError(f"worldstate 无有效行: {path}")
    return rows


def load_team_map(run_dir: Path) -> dict[int, str]:
    p = Path(run_dir) / "team_map.json"
    if not p.exists():
        return {}
    try:
        data = load_json(p)
        return {int(k): str(v.get("team", "unknown"))
                for k, v in (data.get("tracks") or {}).items()}
    except (json.JSONDecodeError, ValueError, AttributeError):
        return {}


def load_claims(path: Path | None) -> dict | None:
    """claims 图(可选)。返回 {claim_id: claim};缺失= None(facts 模式常态)。"""
    if path is None or not Path(path).exists():
        return None
    return load_json(path)


def visible_claim_ids(graph: dict | None) -> tuple[set[str], int]:
    """(可见 claim_id 集, 被门控数)。门控=status!=active 或 display_policy=hide。"""
    if not graph:
        return set(), 0
    visible = {c["claim_id"] for c in graph.get("claims", [])
               if c.get("status") == "active" and c.get("display_policy") != "hide"}
    return visible, len(graph.get("claims", [])) - len(visible)


# ── FrameState 读取纪律(I-1/I-2) ────────────────────────────────────────────

def foot_px(player: dict) -> list[float] | None:
    """脚点 = 双踝中点(像素,WorldState pose);任一踝缺失/不可见→None(I-2 不猜)。"""
    pose = player.get("pose") or {}
    a, b = pose.get("ankle_l") or {}, pose.get("ankle_r") or {}
    pa, pb = a.get("xy"), b.get("xy")
    if not pa or not pb:
        return None
    if not (a.get("visible", True) and b.get("visible", True)):
        return None
    return [(pa[0] + pb[0]) / 2.0, (pa[1] + pb[1]) / 2.0]


def possessor_of(row: dict) -> str | None:
    """I-2 四态球权纪律:
    v2 ball.possession_state='controlled' 才高亮;unknown/loose/not_visible → None;
    v1 退化链:ball.possession 布尔 → 球员级 possession 布尔(恰好一人 True 才认,
    多人 True=证据冲突=不高亮)。unknown 一律不压成 false。"""
    ball = row.get("ball") or {}
    pid = ball.get("possessor")
    state = ball.get("possession_state")
    if pid:
        if state is not None:
            return pid if state == "controlled" else None
        bp = ball.get("possession")
        if bp is True:
            return pid
        if bp is False:
            return None
    owned = [p.get("player_id") for p in row.get("players") or []
             if p.get("possession") is True]
    return owned[0] if len(owned) == 1 else None


def seg_of(row: dict) -> tuple:
    """I-4 段键:v2 state_ref.seg_id;v1 退化为显式 seg 字段;都无=(row 序号由
    调用方按时间跳变切分,见 plan.facts_plan)。"""
    ref = row.get("state_ref") or {}
    if ref.get("seg_id") is not None:
        return ("v2", int(ref["seg_id"]))
    if row.get("seg_id") is not None:
        return ("v1", int(row["seg_id"]))
    return (None,)


def source_frame_index(row: dict, fps: float) -> int:
    """合成回源帧号:权威=state_ref.source_frame_index;v1 退化=round(t*fps)
    (仅展示时间轴换算,非事实重算)。"""
    ref = row.get("state_ref") or {}
    if ref.get("source_frame_index") is not None:
        return int(ref["source_frame_index"])
    return int(round(float(row["timestamp"]) * float(fps)))


# ── VisualSpec(renderer_contract.sole_input) ────────────────────────────────

def load_spec(path: Path) -> dict:
    spec = load_json(path)
    if spec.get("schema") != "visual_spec/v1":
        raise ContractError(f"visual_spec schema 非法: {spec.get('schema')}")
    gate = ((spec.get("gates") or {}).get("v8_validate_result") or {}).get("state")
    if gate != "PASS":
        # fail-close:V8 未过→照样装包,但 manifest.overall=FAIL,viewer 拒渲染
        spec["_v8_state"] = gate or "UNKNOWN"
    else:
        spec["_v8_state"] = "PASS"
    return spec
