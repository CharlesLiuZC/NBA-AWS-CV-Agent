# -*- coding: utf-8 -*-
"""viz_pack 字幕层 — 守门后解说 → SRT + WebVTT 双出口(技术路线全景 §210 口径)。

输入=narration_guarded.json(数字守门已过,make_demo --narrate 产物);
缺省输入→跳过(manifest 记录 captions=skipped,不编造)。
"""
from __future__ import annotations

import re
from pathlib import Path

SHOW_S = 4.0   # 与 L8 draw_narration 一致的驻留


def _clean(text: str) -> str:
    return re.sub(r"^\d+秒，", "", text or "").strip()


def _fmt_srt(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt(t: float) -> str:
    return _fmt_srt(t).replace(",", ".")


def write_captions(narration_path: Path, pack_dir: Path) -> dict:
    src = Path(narration_path)
    if not src.exists():
        return {"captions": "skipped", "reason": "narration_guarded 缺省(未跑 --narrate)"}
    import json
    items = json.loads(src.read_text(encoding="utf-8")).get("narration") or []
    caps = [(float(n.get("t", 0)), _clean(n.get("text", ""))) for n in items]
    caps = [(t, x) for t, x in caps if x]
    caps.sort()
    cap_dir = Path(pack_dir) / "captions"
    cap_dir.mkdir(parents=True, exist_ok=True)

    srt = []
    for i, (t, text) in enumerate(caps, 1):
        srt.append(str(i))
        srt.append(f"{_fmt_srt(t)} --> {_fmt_srt(t + SHOW_S)}")
        srt.append(text)
        srt.append("")
    (cap_dir / "captions.srt").write_text("\n".join(srt), encoding="utf-8")

    vtt = ["WEBVTT", ""]
    for t, text in caps:
        vtt.append(f"{_fmt_vtt(t)} --> {_fmt_vtt(t + SHOW_S)}")
        vtt.append(text)
        vtt.append("")
    (cap_dir / "captions.vtt").write_text("\n".join(vtt), encoding="utf-8")
    return {"captions": "ok", "count": len(caps)}
