#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""T1 小金标校验器（DISPATCH 卡1 / 方案 §13 V3、§14.3 Done 定义）

Schema（v0, 2026-10-06）—— episode 级单文件 JSON：
{
  "schema": "nba.gold_episode.v0",
  "episode_id": "gold_ep_001",
  "source": {"video_sha256": "…", "seg": [t_start, t_end]},
  "timepoints": [t1..t9],                     # 恰好 9 个，单调递增，均在 seg 内
  "pairing": {"make": "gold_ep_001", "miss": "gold_ep_002"},  # 正反例成对
  "role": "demo_input",                        # demo_input|benchmark，禁同一 gold 自证
  "annotator": "<人名>",                       # 纯人工；机器不得当 annotator
  "frames": {
    "t=3359.36": {                             # 键=帧时刻（与 timepoints 一致）
      "frame_file": "frame_003359.jpg",
      "court_points": {"pt_key": [x, y], …},   # 可见语义点≥4；键∈COURT_VOCAB
      "players": [{
        "track_id": "track_46",                # CV 轨迹号（suggestion 可改）
        "jersey": "28"| "unknown",             # 不猜球员名！identity=号码+队
        "team": "HOU|DAL|official|unknown",
        "foot": [x, y] | null,                 # V2 脚点；遮挡=null
        "occluded": false
      }, …],
      "ball": {"image_xy": [x,y]|null, "state": "controlled|loose|unknown|not_visible",
               "ground_xy": [x,y]|null},       # 空中/手中 ground 必须 null
      "possession": {"holder": "track_46"|"unknown", "state": 同 ball.state 四态},
      "utterance_type": {"identity": "O", …}   # 任意 claim 字段须标 O/D/S/F 之一
    }, ×9
  }
}
硬规则：unknown 诚实不猜；track_id 可 suggestion 但 confirmed 由人改；禁模型当 annotator。
用法: python3 validate_gold.py <gold.json>  →  PASS/FAIL + 违规清单（exit 1）
"""
import json
import re
import sys

COURT_VOCAB = {"top", "center", "paint", "left_corner", "right_corner", "left_wing",
               "right_wing", "left_elbow_high", "right_elbow_high", "left_elbow_low",
               "right_elbow_low", "left_ft", "right_ft", "left_hash", "right_hash",
               "left_baseline", "right_baseline", "backboard", "halfcourt_logo"}


def court_key_ok(k):
    return k in COURT_VOCAB or k.startswith("pt_")
STATES = {"controlled", "loose", "unknown", "not_visible"}
TEAMS = {"HOU", "DAL", "official", "unknown"}
UTYPES = {"O", "D", "S", "F"}


def fail(msg, errs):
    errs.append(msg)


def main(path):
    errs = []
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        print(f"FAIL: 不可解析 {e}")
        return 1
    if d.get("schema") != "nba.gold_episode.v0":
        fail("schema 字段必须是 nba.gold_episode.v0", errs)
    if not d.get("episode_id"):
        fail("缺 episode_id", errs)
    src = d.get("source") or {}
    if not re.match(r"^[0-9a-f]{64}$", str(src.get("video_sha256", ""))):
        fail("source.video_sha256 必须 64 位 hex（T0 manifest 对齐）", errs)
    seg = src.get("seg")
    if not (isinstance(seg, list) and len(seg) == 2 and seg[0] < seg[1]):
        fail("source.seg 必须 [t_start,t_end] 且 start<end", errs)
    tp = d.get("timepoints")
    if not (isinstance(tp, list) and len(tp) == 9):
        fail(f"timepoints 必须 9 个（当前 {len(tp) if isinstance(tp,list) else 0}）", errs)
    elif tp != sorted(tp) or len(set(tp)) != 9:
        fail("timepoints 必须单调递增且唯一", errs)
    elif isinstance(seg, list) and len(seg) == 2:
        if not all(seg[0] <= t <= seg[1] for t in tp):
            fail("timepoints 必须全部落在 seg 内", errs)
    if d.get("role") not in ("demo_input", "benchmark"):
        fail("role 必须 demo_input|benchmark（禁同 gold 自证）", errs)
    ann = str(d.get("annotator", ""))
    if not ann or re.search(r"bot|agent|gpt|qwen|glm|claude|vl-", ann, re.I):
        fail(f"annotator 必须是真人（当前 '{ann}'）——小金标禁模型预填确认", errs)
    pairing = d.get("pairing")
    if not (isinstance(pairing, dict) and pairing.get("make") and pairing.get("miss")):
        fail("pairing 必须 make/miss 正反例成对（方案 §8）", errs)
    frames = d.get("frames") or {}
    missing = [str(t) for t in (tp or []) if f"t={t}" not in frames]
    if missing:
        fail(f"frames 缺时点: {missing}", errs)
    for key, fr in frames.items():
        cp = fr.get("court_points") or {}
        if len(cp) < 4 or not all(court_key_ok(k) for k in cp):
            fail(f"{key}: court_points ≥4 且键须语义点词表（当前 {len(cp)}）", errs)
        ball = fr.get("ball") or {}
        if ball.get("state") not in STATES:
            fail(f"{key}: ball.state 非四态", errs)
        if ball.get("state") in ("controlled", "loose") and ball.get("ground_xy") is not None \
                and ball.get("image_xy") is None:
            fail(f"{key}: 球在盘带/空中状态 ground_xy 必须 null（像素/地面混名红线）", errs)
        poss = fr.get("possession") or {}
        if poss.get("state") not in STATES:
            fail(f"{key}: possession.state 非四态", errs)
        if poss.get("state") == "controlled" and not poss.get("holder"):
            fail(f"{key}: controlled 必须 holder=track_id", errs)
        if poss.get("state") == "controlled" and ball.get("state") not in ("controlled",):
            fail(f"{key}: possession controlled 但 ball.state 矛盾", errs)
        for p in fr.get("players", []):
            if p.get("team") not in TEAMS:
                fail(f"{key}: player.team 非词表 {p.get('team')}", errs)
            j = str(p.get("jersey", ""))
            if j and j != "unknown" and not re.match(r"^\d{1,2}$", j):
                fail(f"{key}: jersey 必须纯号码或 unknown（禁猜球员名）: {j}", errs)
        ut = fr.get("utterance_type") or {}
        bad = [k for k, v in ut.items() if v not in UTYPES]
        if bad:
            fail(f"{key}: utterance_type 词值须 O/D/S/F: {bad}", errs)
    if errs:
        print(f"FAIL ({len(errs)} 项):")
        for e in errs:
            print(f"  - {e}")
        return 1
    print(f"PASS: {d.get('episode_id')} 9 时点完整, 球员 {sum(len(f.get('players',[])) for f in frames.values())} 条, "
          f"court 点 {sum(len(f.get('court_points',{})) for f in frames.values())}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
