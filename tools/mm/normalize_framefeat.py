#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""framefeat 口径归一化器 —— 把三波标注的历史漂移统一到 kb.framefeat.v1 严格形态

背景(2026-10-06 口径体检, n=11131): 三波标注存在系统性漂移
  wave-A autodl-qwen3-vl-plus(10420帧): possession/formation = 纯字符串或字符串混自由文本
  wave-B hermes-qwen3-vl-plus(247+73帧): possession = "HOU（自由文本推理）"
  wave-C zcode-glm-5.3-flash(298帧): 严格 dict(合规基准形态)
  另: 球员 ID 越界 11998 处(不在 25-26 冻结号码表); 20 帧缺 schema 标记

归一规则(全部信息无损, 原值保留在 *_raw / raw_id):
  R1 possession 为字符串 → {team: HOU|DAL|unknown(正则提取), handler/side: unknown} + possession_raw=原串
     possession 为 dict 但 team 含自由文本 → 提取枚举, 原值进 team_raw
  R2 formation 同理: offense/defense 枚举词表内首个命中(transition_early|horns|isolation|
     motion|low_post_set / man|zone_2_3|switch_heavy|drop), 未命中→unknown; 原文进 *_raw
  R3 球员 id 越界(HOU_n/DAL_n 且 n∉冻结名单)或完全不符形态 → 降级 out_N(帧内顺延编号),
     原值保留 raw_id。**不猜名单**(禁把 #20 映射成某个 roster 球员), 终审权在人
  R4 缺 schema 标记 → 补 "kb.framefeat.v1"
  R5 小金标帧豁免: --exclude-glob 多次指定(gold 时点帧保持纯人工, ADR-0005)

用法:
  python normalize_framefeat.py                    # 全量 dry-run(默认), 出对账表
  python normalize_framefeat.py --dirs houdal_0201_sample gameday_20251207_full
  python normalize_framefeat.py --write            # 实写(改动前自动备份 _pre_normalize/)
  变更流水: --write 时逐条写 <root>/_normalize_log/<ts>.jsonl (供 GATE_LEDGER 对账)
幂等: 二次运行 0 变更。
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_ROOT = os.path.join(REPO, "knowledge_base", "processed", "frame_feats")

# 25-26 冻结号码表 (docs/FRAME_FEAT_SCHEMA.md §球员ID词汇)
ROSTER = {"HOU": {7, 28, 12, 10, 1, 17, 30, 8, 5, 15, 36, 31},
          "DAL": {32, 11, 2, 21, 25, 3, 16, 7, 0, 34}}
TEAM_RE = re.compile(r"HOU|DAL")
OFFENSE_VOCAB = ["transition_early", "horns", "isolation", "motion", "low_post_set"]
DEFENSE_VOCAB = ["man", "zone_2_3", "switch_heavy", "drop"]
ID_RE = re.compile(r"^(HOU|DAL)_(\d{1,2})$")


def extract_enum(text, vocab):
    """在自由文本中找词表命中, 返回首个命中枚举或 unknown"""
    if not isinstance(text, str):
        return "unknown"
    t = text.lower()
    for v in vocab:
        if v in t:
            return v
    return "unknown"


def norm_possession(j, ch):
    p = j.get("possession")
    if isinstance(p, str):
        team = "unknown"
        m = TEAM_RE.search(p)
        if m:
            team = m.group(0)
        j["possession"] = {"team": team, "handler": "unknown", "side": "unknown",
                           "possession_raw": p}
        ch.append({"field": "possession", "before": p, "after": team})
    elif isinstance(p, dict):
        t = p.get("team")
        if isinstance(t, str) and t not in ("HOU", "DAL", "unknown"):
            m = TEAM_RE.search(t)
            nt = m.group(0) if m else "unknown"
            p["team"] = nt
            p["team_raw"] = t
            ch.append({"field": "possession.team", "before": t, "after": nt})


def norm_formation(j, ch):
    f = j.get("formation")
    if isinstance(f, str):
        off = extract_enum(f, OFFENSE_VOCAB)
        dfn = extract_enum(f, DEFENSE_VOCAB)
        j["formation"] = {"offense": off, "defense": dfn, "formation_raw": f}
        ch.append({"field": "formation", "before": f[:60], "after": f"{off}/{dfn}"})
    elif isinstance(f, dict):
        for k, vocab in (("offense", OFFENSE_VOCAB), ("defense", DEFENSE_VOCAB)):
            v = f.get(k)
            if isinstance(v, str) and v not in vocab + ["unknown"]:
                nv = extract_enum(v, vocab)
                f[k] = nv
                f[k + "_raw"] = v
                ch.append({"field": f"formation.{k}", "before": v[:60], "after": nv})


def next_out_n(players):
    mx = 0
    for p in players:
        pid = p.get("id")
        if isinstance(pid, str):
            m = re.match(r"^out_(\d+)", pid)
            if m:
                mx = max(mx, int(m.group(1)))
    return mx + 1


def norm_players(j, ch):
    players = j.get("players")
    if not isinstance(players, list):
        return
    n = next_out_n(players)
    for p in players:
        if not isinstance(p, dict):
            continue
        pid = p.get("id")
        if not isinstance(pid, str):
            p["raw_id"] = repr(pid)
            p["id"] = f"out_{n}"
            ch.append({"field": "players.id", "before": repr(pid)[:60], "after": f"out_{n}"})
            n += 1
            continue
        m = ID_RE.match(pid)
        if m:
            if int(m.group(2)) in ROSTER[m.group(1)]:
                continue  # 合规
        elif pid.startswith("out_"):
            continue  # 合规
        # 越界/形态不符 → 降级 out_N, 保留 raw_id
        p["raw_id"] = pid
        p["id"] = f"out_{n}"
        ch.append({"field": "players.id", "before": pid, "after": f"out_{n}"})
        n += 1


def norm_one(path, do_write, backup_dir):
    try:
        j = json.load(open(path, encoding="utf-8"))
    except Exception as e:
        return None, [f"parse_error:{e!r:.60}"]
    if not isinstance(j, dict):
        return None, ["parse_error:not-object"]
    ch = []
    if j.get("schema") != "kb.framefeat.v1":
        ch.append({"field": "schema", "before": j.get("schema"), "after": "kb.framefeat.v1"})
        j["schema"] = "kb.framefeat.v1"
    norm_possession(j, ch)
    norm_formation(j, ch)
    norm_players(j, ch)
    if ch and do_write:
        rel = os.path.relpath(path, os.path.dirname(backup_dir))
        dst = os.path.join(backup_dir, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            shutil.copy2(path, dst)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(j, f, ensure_ascii=False, indent=1)
    return j, ch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--dirs", nargs="*", help="只处理指定子目录")
    ap.add_argument("--write", action="store_true", help="实写(默认 dry-run)")
    ap.add_argument("--exclude-glob", action="append", default=[],
                    help="小金标等豁免帧的 glob(可多次), 相对 root")
    args = ap.parse_args()
    root = args.root
    excl = set()
    for g in args.exclude_glob:
        excl.update(os.path.basename(p) for p in glob.glob(os.path.join(root, g)))

    dirs = sorted(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)))
    if args.dirs:
        dirs = [d for d in dirs if d in set(args.dirs)]

    ts = time.strftime("%Y%m%d-%H%M%S")
    backup_dir = os.path.join(root, "_pre_normalize", ts)
    log_path = os.path.join(root, "_normalize_log", f"{ts}.jsonl") if args.write else None
    if args.write:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        logf = open(log_path, "w", encoding="utf-8", newline="\n")
    else:
        logf = None

    total = {"files": 0, "changed": 0, "poss": 0, "form": 0, "id": 0, "sch": 0, "err": 0}
    print(f"模式: {'WRITE(已备份至 _pre_normalize/)' if args.write else 'DRY-RUN'}  豁免帧: {len(excl)}")
    print(f"{'目录':30s} {'帧':>6s} {'改动帧':>7s} {'possession':>11s} {'formation':>10s} {'id降级':>8s} {'schema补':>8s} {'错误':>5s}")
    for d in dirs:
        files = sorted(set(glob.glob(os.path.join(root, d, "frame_*.json"))
                           + glob.glob(os.path.join(root, d, "s_*.json"))))
        files = [f for f in files if os.path.basename(f) not in excl]
        st = {"files": len(files), "changed": 0, "poss": 0, "form": 0, "id": 0, "sch": 0, "err": 0}
        for f in files:
            j, ch = norm_one(f, args.write, backup_dir)
            if ch is None:
                st["err"] += 1
                continue
            hit = {"possession", "possession.team"}
            if ch:
                st["changed"] += 1
                for c in ch:
                    fld = c["field"]
                    if fld in hit:
                        st["poss"] += 1
                    elif fld.startswith("formation"):
                        st["form"] += 1
                    elif fld == "players.id":
                        st["id"] += 1
                    elif fld == "schema":
                        st["sch"] += 1
                if logf:
                    logf.write(json.dumps({"file": os.path.relpath(f, root), "changes": ch},
                                          ensure_ascii=False) + "\n")
        print(f"{d:30s} {st['files']:>6d} {st['changed']:>7d} {st['poss']:>11d} "
              f"{st['form']:>10d} {st['id']:>8d} {st['sch']:>8d} {st['err']:>5d}")
        for k in total:
            total[k] += st[k]
    if logf:
        logf.close()
    print("-" * 88)
    print(f"TOTAL files={total['files']} changed_frames={total['changed']} possession={total['poss']} "
          f"formation={total['form']} id_downgrade={total['id']} schema_backfill={total['sch']} errors={total['err']}")
    if not args.write:
        print("dry-run 未写盘。确认对账后加 --write 执行; 写后建议跑 validate_framefeat.py 复检。")
    else:
        print(f"备份: {backup_dir}\n流水: {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
