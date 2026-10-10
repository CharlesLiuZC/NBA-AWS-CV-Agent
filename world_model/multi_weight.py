# -*- coding: utf-8 -*-
"""multi_weight — 多权重回合质量融合层(D派生层,2026-10-10 用户令)。

融合四源证据为一个 [0,1] 回合投篮/决策质量分,供解说与可视化消费:
  ① 官方 xFG 档案(O层, official_xfg digest: AVGSHOTQUALITY 该球员赛季出手质量)
  ② 高斯空间控制场(D层, world_model/gaussian_control: 出手点控制权重)
  ③ 球员档案(O层, digest players_base/shot_zones: 命中率与分区倾向)
  ④ 骨骼/姿态(D层, pose17 肩髋朝向一致性——出手姿态稳定度代理)

话语纪律:
  - 输出恒标 layer="D派生(多权重融合)"; 任何一源缺失→该项权重重归一,并在 missing 里列明;
  - 禁止输出 calibrated_probability;分数只用于排序/解说措辞,不冒充官方 xFG%。

用法:
  python world_model/multi_weight.py --digest <digest目录> --zh 申京 --court-x 3.2 --court-y 21.7 [--pose-conf 0.82] [--control 0.66]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

W = {"official_xfg": 0.40, "space_control": 0.30, "player_profile": 0.20, "pose": 0.10}


def _load_rows(digest_dir: Path, fname: str) -> list[dict]:
    fp = digest_dir / fname
    if not fp.exists():
        return []
    doc = json.loads(fp.read_text(encoding="utf-8"))
    rows = doc.get("rows")
    if rows is None:
        rows = []
        for t in doc.get("teams") or []:
            for p in t.get("players") or []:
                rows.append({"team": t.get("team"), **p})
    return rows


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fuse(digest_dir: str, zh: str, court_x: float = None, court_y: float = None,
         control: float = None, pose_conf: float = None) -> dict:
    d = Path(digest_dir)
    missing, parts = [], {}

    # ① 官方 xFG 档案: AVGSHOTQUALITY 通常 0~1(eFG 期望),缺省 0.5 中性
    xq = None
    for r in _load_rows(d, "official_xfg.json"):
        if zh in json.dumps(r, ensure_ascii=False):
            xq = _num(r.get("AVGSHOTQUALITY"))
            break
    if xq is None:
        missing.append("official_xfg")
        xq = 0.5
    parts["official_xfg"] = max(0.0, min(1.0, xq))

    # ② 空间控制: 优先显式 control(gaussian_control 输出),否则按坐标距篮粗估
    if control is None:
        if court_x is not None and court_y is not None:
            import math
            hoop = (5.25, 25.0)  # 半场坐标系(英尺)左篮
            dist = math.hypot(court_x - hoop[0], court_y - hoop[1])
            control = max(0.0, min(1.0, 1 - dist / 30.0))
        else:
            control = None
    if control is None:
        missing.append("space_control")
        control = 0.5
    parts["space_control"] = float(control)

    # ③ 球员档案: FG_PCT 或 Corner3/整体命中率
    pp = None
    for r in _load_rows(d, "players_base.json"):
        if zh in json.dumps(r, ensure_ascii=False):
            pp = _num(r.get("FG_PCT"))
            break
    if pp is None:
        for r in _load_rows(d, "shot_zones.json"):
            if zh in json.dumps(r, ensure_ascii=False):
                pp = _num(r.get("FG_PCT"))
                break
    if pp is None:
        missing.append("player_profile")
        pp = 0.45
    parts["player_profile"] = max(0.0, min(1.0, pp))

    # ④ 姿态稳定度(pose17 肩髋置信代理)
    if pose_conf is None:
        missing.append("pose")
        pose_conf = 0.5
    parts["pose"] = max(0.0, min(1.0, float(pose_conf)))

    live = {k: v for k, v in W.items() if k not in missing}
    tw = sum(live.values()) or 1.0
    score = sum(parts[k] * live.get(k, 0) for k in parts) / tw
    band = "高" if score >= 0.62 else ("中" if score >= 0.48 else "低")

    return {
        "layer": "D派生(多权重融合)",
        "player": zh,
        "quality_score": round(score, 4),
        "band": f"{band}质量回合",
        "components": {k: round(v, 4) for k, v in parts.items()},
        "weights_used": {k: round(v / tw, 3) for k, v in live.items()},
        "missing": missing,
        "note": "分数仅用于排序与解说措辞;不是官方xFG%,不输出校准概率",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--digest", required=True)
    ap.add_argument("--zh", required=True)
    ap.add_argument("--court-x", type=float, default=None)
    ap.add_argument("--court-y", type=float, default=None)
    ap.add_argument("--control", type=float, default=None, help="gaussian_control 该点控制权重 0~1")
    ap.add_argument("--pose-conf", type=float, default=None, help="pose17 该球员置信 0~1")
    a = ap.parse_args()
    print(json.dumps(fuse(a.digest, a.zh, a.court_x, a.court_y, a.control, a.pose_conf),
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
