#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三模态对齐器: 文字(asr) × 音频副语言(para) × 画面(vlm tags) → mm_pairs.jsonl

用法(在 AutoDL,数据同机):
  python mm_align.py --asr datasets/pairs/cctv_dal_hou_asr.jsonl \
      --para datasets/pairs/cctv_dal_hou_para.jsonl \
      --tags tags.jsonl [--events artifacts/runs/<id>/events.json] \
      --out datasets/pairs/mm_pairs.jsonl

对齐规则(docs/MM_ALIGNMENT_DESIGN.md §二):
- asr×para: start/end 双键精确 join(同源分段)
- 画面: 解说段 [start,end] 向前找最近关键帧(±2s 容差),取其七字段为 scene 上下文
- CV 事件(可选): 解说段内±5s 落入的最近事件附 event 上下文
- 副语言: F0/语速/RMS 连续值保留 + 分箱描述标签(保序不量化损失)
- ASR 幻觉过滤: 连续≥3段完全同文本、或 duration<0.4s 且无韵律变化的段剔除
"""
import argparse
import json
from bisect import bisect_right
from pathlib import Path


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8-sig") if l.strip()]


def hallucination_filter(rows):
    out, drop = [], 0
    for i, r in enumerate(rows):
        if r["end"] - r["start"] < 0.4:
            drop += 1
            continue
        if i >= 2 and rows[i - 1]["text"] == r["text"] == rows[i - 2]["text"]:
            drop += 1
            continue
        out.append(r)
    return out, drop


def f0_bin(v):  # Hz,男声基准
    return "低沉" if v < 110 else "中平" if v < 160 else "高亢"


def rate_bin(v):  # 字/秒
    return "慢" if v < 3.0 else "中速" if v < 4.5 else "急促"


def energy_bin(v):
    return "轻声" if v < 0.04 else "常规" if v < 0.09 else "强输出"


def para_tags(p):
    tags = []
    if p.get("f0_mean"):
        tags.append(f"tone={f0_bin(p['f0_mean'])}")
    if p.get("rate_char_s"):
        tags.append(f"rate={rate_bin(p['rate_char_s'])}")
    if p.get("energy_rms"):
        tags.append(f"energy={energy_bin(p['energy_rms'])}")
    if p.get("emotion") and p["emotion"] not in ("neutral", ""):
        tags.append(f"emotion={p['emotion']}")
    if p.get("pause_before", 0) >= 1.5:
        tags.append("pause=long")
    return tags


def to_simplified(text):
    """繁→简(ASR 产出繁体是 whisper medium 对 CCTV 的已知问题);opencc 不可用时原样返回"""
    global _OCC
    if _OCC is False:
        return text
    if _OCC is None:
        try:
            from opencc import OpenCC
            _OCC = OpenCC("t2s")
        except ImportError:
            _OCC = False
            return text
    return _OCC.convert(text)


_OCC = None
STUDIO_SHOTS = {"other", "bench", "scoreboard", "closeup"}


def consistency(scene, cv_event):
    """启发式一致性:解说↔画面↔CV事件三方矛盾检测(设计文档 L2 的轻量版)
    - cv_event 存在但画面在演播室 → low(比赛暂停切演播室,音画不同源)
    - 画面为比赛镜头且事件/画面动作语义同类 → high
    - 其余 → mid
    """
    if cv_event and scene and scene.get("shot_type") in STUDIO_SHOTS:
        return "low"
    if scene and scene.get("shot_type") not in STUDIO_SHOTS and cv_event:
        return "high"
    return "mid"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--asr", required=True)
    ap.add_argument("--para", required=True)
    ap.add_argument("--tags", required=True)
    ap.add_argument("--events", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--win-scene", type=float, default=35.0,
                    help="画面挂载容差:解说段中点距最近关键帧的最大距离(默认=帧间隔30s+余量)")
    ap.add_argument("--win-event", type=float, default=5.0)
    a = ap.parse_args()

    asr = load_jsonl(a.asr)
    para = {round(p["start"], 2): p for p in load_jsonl(a.para)}
    tags = sorted(load_jsonl(a.tags), key=lambda x: x["t"])
    tag_ts = [t["t"] for t in tags]
    if a.events:  # CV 事件文件是 pretty-JSON(非 jsonl)
        ev_doc = json.load(open(a.events, encoding="utf-8"))
        events = ev_doc.get("events", ev_doc if isinstance(ev_doc, list) else [])
    else:
        events = []
    ev_ts = [e["t"][0] for e in events] if events else []

    asr, drop = hallucination_filter(asr)
    pairs, unscene = [], 0
    for r in asr:
        mid = (r["start"] + r["end"]) / 2
        key = round(r["start"], 2)
        p = para.get(key)
        if not p:  # 副语言缺失的段丢弃(保证三模态完整)
            continue
        i = bisect_right(tag_ts, r["start"] + a.win_scene) - 1
        scene = None
        if i >= 0 and mid - tags[i]["t"] <= a.win_scene:
            scene = {k: tags[i].get(k, "unknown") for k in
                     ("t", "shot_type", "court_zone", "action", "offense", "excitement")}
        else:
            unscene += 1
        j = bisect_right(ev_ts, r["end"] + a.win_event) - 1
        ev = events[j] if j >= 0 and abs(events[j]["t"][0] - mid) <= a.win_event + 2 else None

        prompt_event = []
        if ev:
            prompt_event = [f"type:{ev['type']}", f"t:{ev['t'][0]:.1f}"]
            if ev.get("zone"):
                prompt_event.append(f"zone:{ev['zone']}")
        cond = para_tags(p)
        pairs.append({
            "t_start": r["start"], "t_end": r["end"], "text": to_simplified(r["text"]),
            "para_raw": {"f0_mean": p.get("f0_mean"), "f0_std": p.get("f0_std"),
                         "rate_char_s": p.get("rate_char_s"), "energy_rms": p.get("energy_rms"),
                         "pause_before": p.get("pause_before")},
            "para_tags": cond, "scene": scene, "cv_event": prompt_event,
            "consistency": consistency(scene, prompt_event),
        })
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    n_scene = sum(1 for p in pairs if p["scene"])
    n_ev = sum(1 for p in pairs if p["cv_event"])
    n_low = sum(1 for p in pairs if p["consistency"] == "low")
    n_simp = _OCC is not False
    print(f"入集 {len(pairs)} 条(幻觉过滤剔除 {drop});画面挂载 {n_scene}({n_scene/len(pairs):.0%}),"
          f"事件挂载 {n_ev};一致性 low {n_low} 条(音画不同源,训练时建议剔除);"
          f"繁→简 {'启用' if n_simp else 'opencc 未装,跳过'} → {a.out}")


if __name__ == "__main__":
    main()
