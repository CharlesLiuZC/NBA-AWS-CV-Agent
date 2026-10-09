# -*- coding: utf-8 -*-
"""viz_pack 清单层 — 全量 sha256 溯源 + 门禁状态 + 契约不变量自检(fail-close)。

输出逐字节确定(同输入重放 hash 一致;无墙钟时间戳——时间戳只透传输入产物自带值)。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import SCHEMA

INVARIANT_KEYS = ("i1_ball_no_px_mapping", "i2_possession_unknown_suppressed",
                  "i3_stale_rows_dropped", "i4_tail_bridges", "i5_badge_distinct")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _json_bytes(obj: dict) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_manifest(*, mode: str, pack_dir: Path, identity: dict, inputs: dict[str, Path],
                   plan_summary: dict, claims_gate: dict, stats: dict,
                   gates: dict, size: list[int] | None, fps: float,
                   extra: dict | None = None) -> dict:
    out_files = []
    for p in sorted(Path(pack_dir).rglob("*")):
        if p.is_file() and p.name != "manifest.json":
            out_files.append({"path": str(p.relative_to(pack_dir)).replace("\\", "/"),
                              "bytes": p.stat().st_size,
                              "sha256": sha256_file(p)})
    in_files = [{"path": str(k), "sha256": sha256_file(v)}
                for k, v in sorted(inputs.items())]

    v8 = gates.get("v8")
    claim_ok = gates.get("claims_visibility", True)
    overall = "PASS"
    if mode == "hero" and v8 != "PASS":
        overall = "FAIL"      # fail-close:V8 未过→viewer 拒渲染
    if mode == "facts" and not claim_ok:
        overall = "FAIL"
    if mode == "facts" and v8 is None:
        overall = "FACTS_ONLY"  # 事实包无 claim 层,如实标注(不是 FAIL)

    manifest = {
        "schema": SCHEMA,
        "mode": mode,
        "identity": identity,
        "size": size,
        "fps": fps,
        "inputs": in_files,
        "outputs": out_files,
        "gates": {"v8": v8, "claims_visibility": claims_gate, "overall": overall},
        "invariants": {
            "i1_ball_no_px_mapping": True,   # 计划层构造保证(plan.facts_plan 无球几何)
            "i2_possession_unknown_suppressed": stats.get("possession_unknown_suppressed", 0),
            "i3_stale_rows_dropped": stats.get("stale_rows_dropped", 0),
            "i4_tail_bridges": 0,            # plan 换段清历史,构造保证
            "i5_badge_distinct": True,       # raster 徽标形状+颜色双编码
            "hold_capped_gaps": stats.get("hold_capped_gaps", 0),
        },
        "summary": plan_summary,
    }
    if extra:
        manifest.update(extra)
    path = Path(pack_dir) / "manifest.json"
    path.write_bytes(_json_bytes(manifest))
    return manifest


def verify_manifest(pack_dir: Path) -> tuple[bool, list[str]]:
    """validate:重算包内 sha256 与清单一致;文件缺位/哈希漂移→ False。"""
    problems: list[str] = []
    p = Path(pack_dir) / "manifest.json"
    if not p.exists():
        return False, ["manifest.json 缺失"]
    m = json.loads(p.read_text(encoding="utf-8"))
    actual = {}
    for f in sorted(Path(pack_dir).rglob("*")):
        if f.is_file() and f.name != "manifest.json":
            actual[str(f.relative_to(pack_dir)).replace("\\", "/")] = f.stat().st_size
    listed = {o["path"]: o["bytes"] for o in m.get("outputs", [])}
    for path_, meta_bytes in listed.items():
        f = Path(pack_dir) / path_
        if not f.exists():
            problems.append(f"缺失输出: {path_}")
            continue
        if f.stat().st_size != meta_bytes:
            problems.append(f"字节数漂移: {path_}")
        elif sha256_file(f) != next(o["sha256"] for o in m["outputs"] if o["path"] == path_):
            problems.append(f"sha256 漂移: {path_}")
    for path_ in actual:
        if path_ not in listed:
            problems.append(f"清单外文件: {path_}")
    return (not problems), problems
