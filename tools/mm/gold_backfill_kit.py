#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""A-2 小金标人工回填套件 —— init / status / checklist 三命令

背景: A-2 九时点身份/球权回填是当前 P0 阻塞(ANNOTATION_STACK 第8/11轮仍未回填)。
本工具把"对着 JSON 手填"变成"照着工作单逐项打勾", 并随时可查进度、一键校验。

铁律(ADR-0005, validate_gold.py 强制):
  - 小金标纯人工: 禁模型预填确认; annotator 必须真人(校验器拒绝 bot/agent/gpt/qwen/glm)
  - jersey 只准纯号码或 unknown, 禁猜球员名
  - ball/possession 四态 controlled|loose|unknown|not_visible; 空中/手中球 ground_xy 必须 null
  - court_points ≥4 且键∈19 语义点词表; make/miss 正反例成对; role=demo_input|benchmark

用法:
  python gold_backfill_kit.py init --episode gold_ep_001 --sha <64hex> \
      --seg 3294.5,3317.0 --tp 3300.2,3302.5,3304.1,3306.0,3308.3,3310.5,3312.0,3314.2,3316.5 \
      --role demo_input --annotator 段老师 --out gold_ep_001.json
  python gold_backfill_kit.py status  gold_ep_001.json     # 回填进度表 + 校验器结果
  python gold_backfill_kit.py checklist gold_ep_001.json -o 回填工作单.md
"""
import argparse
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATOR = os.path.join(HERE, "validate_gold.py")

COURT_VOCAB_HINT = ("top, center, paint, left_corner, right_corner, left_wing, right_wing, "
                    "left_elbow_high, right_elbow_high, left_elbow_low, right_elbow_low, "
                    "left_ft, right_ft, left_hash, right_hash, left_baseline, right_baseline, "
                    "backboard, halfcourt_logo（或自定 pt_ 前缀点）")
STATES = "controlled | loose | unknown | not_visible"


def blank_frame(tp):
    return {
        "frame_file": None,          # 帧文件名, 如 frame_003300.jpg
        "court_points": {},          # {"paint": [x,y], ...} ≥4 个, 键用语义点词表
        "players": [],               # [{track_id, jersey, team, foot, occluded}]
        "ball": {"image_xy": None, "state": None, "ground_xy": None},
        "possession": {"holder": None, "state": None},
        "utterance_type": {},        # {"identity": "O", ...} 值∈O/D/S/F
    }


def cmd_init(a):
    if len(a.tp) != 9:
        sys.exit("需要恰好 9 个时点 --tp")
    tp = sorted(a.tp)
    if tp != a.tp:
        print("提示: --tp 已按时间排序")
    if len(set(a.tp)) != 9:
        sys.exit("时点必须唯一")
    if not all(a.seg[0] <= t <= a.seg[1] for t in tp):
        sys.exit("存在时点超出 seg 区间")
    if not re.match(r"^[0-9a-fA-F]{64}$", a.sha):
        sys.exit("video_sha256 必须 64 位 hex(取自 T0 manifest)")
    d = {
        "schema": "nba.gold_episode.v0",
        "episode_id": a.episode,
        "source": {"video_sha256": a.sha.lower(), "seg": [a.seg[0], a.seg[1]]},
        "timepoints": tp,
        "pairing": {"make": a.pairing_make, "miss": a.pairing_miss},
        "role": a.role,
        "annotator": a.annotator,
        "frames": {f"t={t}": blank_frame(t) for t in tp},
    }
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    print(f"OK 已生成空白模板: {a.out}\n下一步: checklist 生成工作单 → 人工回填 → status 查进度")


def frame_progress(fr):
    cp = fr.get("court_points") or {}
    players = fr.get("players") or []
    ball = fr.get("ball") or {}
    poss = fr.get("possession") or {}
    ut = fr.get("utterance_type") or {}
    done = []
    todo = []
    (done if fr.get("frame_file") else todo).append("frame_file")
    (done if len(cp) >= 4 else todo).append(f"court_points({len(cp)}/4)")
    (done if players else todo).append("players(0)")
    jersey_ok = sum(1 for p in players if p.get("jersey") not in (None, ""))
    (done if players and jersey_ok == len(players) else todo).append(f"jersey({jersey_ok}/{len(players)})")
    (done if ball.get("state") in ("controlled", "loose", "unknown", "not_visible") else todo).append("ball.state")
    (done if poss.get("state") else todo).append("possession.state")
    (done if ut else todo).append("utterance_type")
    return done, todo


def cmd_status(a):
    d = json.load(open(a.json, encoding="utf-8"))
    print(f"episode={d.get('episode_id')}  role={d.get('role')}  annotator={d.get('annotator')}")
    print(f"{'时点':>10s}  {'已完':>4s}  待回填项")
    total_todo = 0
    for t in d.get("timepoints", []):
        fr = (d.get("frames") or {}).get(f"t={t}")
        if fr is None:
            print(f"{t:>10.2f}  ----  [整帧缺失]")
            total_todo += 7
            continue
        done, todo = frame_progress(fr)
        total_todo += len(todo)
        mark = "✅" if not todo else "⬜"
        print(f"{t:>10.2f}  {mark}  {', '.join(todo) if todo else '(完成)'}")
    print(f"\n剩余待回填项: {total_todo}")
    print("\n--- validate_gold.py ---")
    r = subprocess.run([sys.executable, VALIDATOR, a.json], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    print((r.stdout or r.stderr).strip())
    print("PASS 后流程: 冻结进 GATE_LEDGER → 解锁 T1/V3")


def cmd_checklist(a):
    d = json.load(open(a.json, encoding="utf-8"))
    L = []
    L.append(f"# A-2 小金标人工回填工作单 —— {d.get('episode_id')}")
    L.append("")
    L.append(f"- 视频 SHA256: `{(d.get('source') or {}).get('video_sha256','')[:16]}…`（T0 manifest 锁定）")
    L.append(f"- 回合区间: {json.dumps((d.get('source') or {}).get('seg'))}  |  role: {d.get('role')}  |  标注人: {d.get('annotator')}")
    L.append("")
    L.append("## 红线（每帧通用）")
    L.append("1. 看不清 → 如实写 unknown / null，**禁止猜**；jersey 只准纯号码或 unknown，禁写球员名")
    L.append(f"2. ball/possession.state 四态：{STATES}；球在空中/手中时 ground_xy 必须 null")
    L.append("3. court_points 至少 4 个，键用语义点词表（见下）；foot 被遮挡 = null")
    L.append("4. 机器只能给 suggestion（track_id 等），**确认值必须由你改定**——本单所有值都是你写的")
    L.append("")
    L.append(f"**court 语义点词表**: {COURT_VOCAB_HINT}")
    L.append(f"**utterance_type 取值**: O=观点 / D=数据 / S=情景 / F=闲谈（每个 claim 字段标一类）")
    L.append("")
    for t in d.get("timepoints", []):
        fr = (d.get("frames") or {}).get(f"t={t}", {})
        players = fr.get("players") or []
        cp = fr.get("court_points") or {}
        L.append(f"## 时点 t={t}")
        L.append("")
        L.append(f"- [ ] frame_file：`{fr.get('frame_file') or '（填帧文件名）'}`")
        L.append(f"- [ ] court_points（已有 {len(cp)}/4）：逐点 `\"语义点\": [x, y]`，像素坐标 1280×720")
        L.append(f"- [ ] players（已有 {len(players)}）：每人填 track_id / jersey(号码或 unknown) / "
                 f"team(HOU|DAL|official|unknown) / foot([x,y] 或 null) / occluded(bool)")
        L.append(f"- [ ] ball：image_xy（[x,y] 或 null）；state（{STATES}）；"
                 f"ground_xy（仅 loose 且贴地时非 null）")
        L.append(f"- [ ] possession：holder（track_id 或 unknown）；state（四态，与 ball 一致）")
        L.append(f"- [ ] utterance_type：为每个 claim 字段标 O/D/S/F")
        L.append("")
    L.append("---")
    L.append("回填完成后运行: `python tools/mm/gold_backfill_kit.py status <本文件.json>` → PASS → 冻结入 GATE_LEDGER")
    out = a.out or "gold_backfill_checklist.md"
    open(out, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print(f"OK 工作单已生成: {out}（{len(d.get('timepoints', []))} 个时点）")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("init")
    p1.add_argument("--episode", required=True)
    p1.add_argument("--sha", required=True, help="源视频 SHA256(T0 manifest)")
    p1.add_argument("--seg", required=True, type=float, nargs=2, metavar=("T0", "T1"))
    p1.add_argument("--tp", required=True, type=float, nargs=9,
                    help="9 个时点(秒, 区间内单调递增)")
    p1.add_argument("--role", default="demo_input", choices=["demo_input", "benchmark"])
    p1.add_argument("--annotator", required=True, help="真人姓名(校验器拒绝机器名)")
    p1.add_argument("--pairing-make", required=True)
    p1.add_argument("--pairing-miss", required=True)
    p1.add_argument("--out", required=True)
    p1.set_defaults(fn=cmd_init)
    p2 = sub.add_parser("status")
    p2.add_argument("json")
    p2.set_defaults(fn=cmd_status)
    p3 = sub.add_parser("checklist")
    p3.add_argument("json")
    p3.add_argument("-o", "--out", default=None)
    p3.set_defaults(fn=cmd_checklist)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
