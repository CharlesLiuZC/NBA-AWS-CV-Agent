# -*- coding: utf-8 -*-
"""TTS 时长实测 + Hero 15-25s 预算裁剪 — V7: 音画边界 p95 ≤200ms 的前置。

实测: edge-tts(真波形, 中文 zh-CN-XiaoxiaoNeural); 失败退字率估算
      (中文解说实测中位 4.5 字/s, 来自 cctv_dal_hou_para 全场 4,665 段)。
裁剪: 总时长>25s → 从尾部按句删(保留 verdict 主句); <15s → 报 UNDER
      (Hero 允许下探由导演侧决定; 本工具只报告)。
"""
import asyncio
import re
from pathlib import Path

RATE_FALLBACK = 4.5  # 字/s, cctv 副语言库实测中位
BUDGET = (15.0, 25.0)
TMP = Path(__file__).resolve().parent.parent.parent / "eval" / "fixtures" / "tts_tmp"


async def _synth_one(text: str, out_mp3: Path) -> float:
    import edge_tts
    from mutagen.mp3 import MP3  # 时长读波形; mutagen 缺失时退 -1
    communicate = edge_tts.Communicate(text, "zh-CN-XiaoxiaoNeural", rate="+8%")
    await communicate.save(str(out_mp3))
    try:
        return MP3(str(out_mp3)).info.length
    except Exception:
        return -1.0


def measure_duration(text: str, tag: str = "line") -> float:
    """单句时长(秒): edge-tts 真测; 异常退字率估算。"""
    han = len(re.findall(r"[\u4e00-\u9fff]", text)) or len(text)
    est = han / RATE_FALLBACK
    try:
        TMP.mkdir(parents=True, exist_ok=True)
        f = TMP / f"{tag}.mp3"
        return asyncio.run(_synth_one(text, f)) or est
    except Exception:
        return est


def measure_and_fit(lines, tag: str = "hero"):
    """整段 Hero 实测 + 预算裁剪。返回 (kept_lines, total_s, status)。"""
    durs = [measure_duration(ln.text, f"{tag}_{i}") for i, ln in enumerate(lines)]
    total = sum(durs)
    status = "OK" if BUDGET[0] <= total <= BUDGET[1] else (
        "OVER" if total > BUDGET[1] else "UNDER")
    kept = list(lines)
    kept_d = list(durs)
    while sum(kept_d) > BUDGET[1] and len(kept) > 2:
        # 从尾部删(保 verdict 主句 lines[1] 与开场句)
        kept.pop(); kept_d.pop()
        status = "TRIMMED"
    return kept, round(sum(kept_d), 2), status


def pick_by_budget(verdict: str, budget_s: float, prefer: str = "longest") -> int:
    """按时长预算选变体 idx(读实测表; 表缺失退 0)。
    prefer=longest: 预算内最长(信息最密); =shortest: 最短(保底赶时间)。"""
    import json
    tbl = Path(__file__).resolve().parent.parent / "eval" / "results" / "hero_variant_durations.json"
    if not tbl.exists():
        return 0
    rows = json.loads(tbl.read_text(encoding="utf-8")).get(verdict) or []
    fits = [r for r in rows if r["dur_s"] <= budget_s]
    if not fits:
        return min(rows, key=lambda r: r["dur_s"])["idx"] if rows else 0
    key = (lambda r: r["dur_s"]) if prefer == "shortest" else (lambda r: -r["dur_s"])
    return max(fits, key=key)["idx"]


CPS_ZHIYU = 5.8  # 字/s: Polly Zhiyu standard @115% E2E 实测(43字/7.5s); edge-tts 中位 4.5 见上


def _fit_text(text: str, budget_chars: int) -> str:
    """超预算时按分句边界截断（保标点收尾；≥12 字保底防语义粉碎）。"""
    if len(text) <= budget_chars:
        return text
    cut = max(text.rfind(p, 0, budget_chars) for p in ("。", "！", "？", "；", "，"))
    if cut < 8:
        cut = budget_chars - 1
    out = text[: cut + 1].rstrip("，；")
    return out if out.endswith(("。", "！", "？")) else out + "。"


def _est_chars(text: str) -> int:
    han = len(re.findall(r"[\u4e00-\u9fff]", text))
    return han or len(text) or 1


def serialize_by_budget(lines, durs=None, cps: float = CPS_ZHIYU, min_gap: float = 0.4,
                        tail_window: float = 12.0, trim: bool = True):
    """批量解说密集段时长预算（presentation 秒；复用 Hero 预算思路）。

    窗口=到下一条 t 的间隔(末条=tail_window)。两规则：
      1. 裁句(trim=True 且时长按字率估): est > 窗口 → 截断到 窗口×cps 字;
         已给实测 durs 时(trim=False)不裁(音频已合成, 裁字需重合成)。
      2. 排队: start = max(t, 上一条结束+min_gap) —— 消灭叠音, 顺序不乱。
    极端密集段(窗口连 12 字都放不下)排队仍会漂移, 根治需事件层并句(生成期), 见 SOUL。
    返回新 list: 带 start_t/est_dur_s/trimmed, 原 t 保留供证据回链。"""
    out, prev_end = [], None
    for i, ln in enumerate(lines):
        t = float(ln["t"])
        text = str(ln.get("text", ""))
        window = (float(lines[i + 1]["t"]) - t) if i + 1 < len(lines) else tail_window
        window = max(window, 0.8)
        measured = bool(durs) and durs[i] and durs[i] > 0
        est = float(durs[i]) if measured else _est_chars(text) / cps
        trimmed = False
        if trim and not measured and est > window:
            text2 = _fit_text(text, max(int(window * cps), 12))
            if len(text2) < len(text):
                text, est, trimmed = text2, _est_chars(text2) / cps, True
        start = t if prev_end is None else max(t, prev_end + min_gap)
        n2 = dict(ln)
        n2["text"] = text
        n2["start_t"] = round(start, 3)
        n2["est_dur_s"] = round(est, 2)
        if trimmed:
            n2["trimmed"] = True
        out.append(n2)
        prev_end = start + est
    return out
