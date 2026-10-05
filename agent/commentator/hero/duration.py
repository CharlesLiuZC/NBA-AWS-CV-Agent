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
