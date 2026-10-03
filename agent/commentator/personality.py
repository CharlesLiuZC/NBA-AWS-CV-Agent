# -*- coding: utf-8 -*-
"""人格层装载：SOUL.md 基座 + styles/ 风格包（数据不进代码）。"""
import json
from pathlib import Path

_P = Path(__file__).resolve().parent.parent / "personality"   # agent/personality/


def list_styles() -> list:
    return sorted(p.stem for p in (_P / "styles").glob("*.md"))


def compose_system(style: str | None = None) -> str:
    """组装 system prompt：SOUL + 可选风格包（引用 knowledge 文件按需并入）。"""
    parts = [_P.joinpath("SOUL.md").read_text(encoding="utf-8")]
    if style:
        f = _P / "styles" / f"{style}.md"
        if not f.exists():
            raise ValueError(f"未知风格包: {style}（可用 {list_styles()}）")
        parts.append(f.read_text(encoding="utf-8"))
    return "\n\n".join(parts)


def voice_config(style: str) -> dict:
    """风格对应的声音参数（Nova Sonic 主 + Polly 兜底）。"""
    conf = json.loads((_P / "styles" / "_voice.json").read_text(encoding="utf-8"))
    return conf.get(style, {"polly": {"voiceId": "Zhiyu", "engine": "standard"}})
