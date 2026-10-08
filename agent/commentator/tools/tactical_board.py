# -*- coding: utf-8 -*-
"""Read-only tactical-board tools for the commentary Agent.

The tools deliberately sit *after* WorldState/Claim/VisualSpec publication.  They
never read ``tracks.jsonl`` or the development annotation bus and never write a
rendered artifact.  Until a published RunBundle is configured, every operation
returns an explicit ``NOT_AVAILABLE`` response so the Agent cannot silently fall
back to demo coordinates.

The file is an integration seam rather than a storage implementation.  The
published bundle adapter can later be replaced by an S3/AgentCore Gateway client
without changing the tool names or their JSON contract.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any, Mapping

from ..compat import tool


TOOL_SCHEMA_VERSION = "tactical_board_tools.v1"
_SAFE_TOKEN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_.")


def _json(value: Mapping[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _clean_token(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    value = value.strip()
    if value in {".", ".."} or len(value) > 180 or any(ch not in _SAFE_TOKEN for ch in value):
        raise ValueError(f"{name} contains unsupported path characters")
    return value


def _source_time(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("source time must be a finite, non-negative number")
    if not math.isfinite(value) or value < 0:
        raise ValueError("source time must be a finite, non-negative number")
    return float(value)


def _valid_identity(value: Mapping[str, Any], run_id: str, revision: str, frame: int | None) -> bool:
    # The directory is not evidence: identities must come from the publisher.
    ref = value.get("state_ref")
    if value.get("schema_version") != "tactical_board.v1" or not isinstance(ref, Mapping):
        return False
    if any(record.get("run_id") != run_id or record.get("revision") != revision for record in (value, ref)):
        return False
    index = ref.get("source_frame_index")
    if isinstance(index, bool) or not isinstance(index, int) or index < 0:
        return False
    if not isinstance(ref.get("seg_id"), str) or not ref["seg_id"].strip():
        return False
    try:
        source_t = _source_time(ref.get("source_t_s"))
        if _source_time(value.get("timestamp")) != source_t:
            return False
    except ValueError:
        return False
    return frame is None or index == frame


def _not_available(reason: str, *, run_id: str | None = None, revision: str | None = None) -> str:
    return _json({
        "schema_version": TOOL_SCHEMA_VERSION,
        "status": "NOT_AVAILABLE",
        "reason": reason,
        "run_id": run_id,
        "revision": revision,
        "evidence_refs": [],
    })


def _error(message: str) -> str:
    return _json({
        "schema_version": TOOL_SCHEMA_VERSION,
        "status": "INVALID_REQUEST",
        "error": message,
        "evidence_refs": [],
    })


def _bundle_root() -> Path | None:
    """Return the explicitly configured published bundle root.

    ``NBAWS_PUBLISHED_ROOT`` is intentionally unset by default.  An empty default
    must not resolve to the repository or to ``artifacts/`` because those locations
    contain fixtures and staging material rather than a released run.
    """

    raw = os.environ.get("NBAWS_PUBLISHED_ROOT", "").strip()
    if not raw:
        return None
    root = Path(raw).expanduser()
    return root if root.is_dir() else None


def _candidate_paths(root: Path, run_id: str, revision: str, frame: int | None) -> list[Path]:
    base = root / run_id / revision
    paths = []
    if frame is not None:
        paths.extend([
            base / "tactical_board" / f"frame_{frame}.json",
            base / "tactical_board" / f"{frame}.json",
            base / "frames" / f"{frame}.json",
        ])
    paths.extend([base / "tactical_board.json", base / "tactical_board" / "state.json"])
    return paths


def _load_published_state(run_id: str, revision: str, frame: int | None) -> dict[str, Any] | None:
    root = _bundle_root()
    if root is None:
        return None
    for path in _candidate_paths(root, run_id, revision, frame):
        try:
            resolved = path.resolve()
            if root.resolve() not in resolved.parents:
                continue
            if not resolved.is_file():
                continue
            value = json.loads(resolved.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                # A bundle file is accepted only when its identity agrees with the
                # requested immutable view.  This prevents stale cross-run reads.
                if not _valid_identity(value, run_id, revision, frame):
                    continue
                return value
        except (OSError, ValueError, json.JSONDecodeError):
            continue
    return None


def _request_ids(run_id: str, revision: str, source_frame_index: int | None) -> tuple[str, str, int | None]:
    rid = _clean_token(run_id, "run_id")
    rev = _clean_token(revision, "revision")
    if source_frame_index is not None and (isinstance(source_frame_index, bool) or not isinstance(source_frame_index, int) or source_frame_index < 0):
        raise ValueError("source_frame_index must be a non-negative integer or null")
    return rid, rev, source_frame_index


@tool
def get_tactical_state(run_id: str, revision: str, source_frame_index: int | None = None) -> str:
    """Read one published TacticalBoardState by immutable run and revision."""

    try:
        rid, rev, frame = _request_ids(run_id, revision, source_frame_index)
    except ValueError as exc:
        return _error(str(exc))
    value = _load_published_state(rid, rev, frame)
    if value is None:
        return _not_available("published tactical board state is not configured or frame is absent", run_id=rid, revision=rev)
    return _json({
        "schema_version": TOOL_SCHEMA_VERSION,
        "status": "OK",
        "run_id": rid,
        "revision": rev,
        "state": value,
        "evidence_refs": value.get("evidence_refs", []),
    })


def _state_or_status(run_id: str, revision: str, source_frame_index: int | None) -> tuple[dict[str, Any] | None, str | None, str | None]:
    try:
        rid, rev, frame = _request_ids(run_id, revision, source_frame_index)
    except ValueError as exc:
        return None, None, str(exc)
    value = _load_published_state(rid, rev, frame)
    if value is None:
        return None, _not_available("published tactical board state is not configured or frame is absent", run_id=rid, revision=rev), None
    return value, None, None


@tool
def render_tactical_board(run_id: str, revision: str, source_frame_index: int | None = None, layers: str = "focus") -> str:
    """Render a published TacticalBoardState as SVG without writing files.

    ``layers`` is a presentation hint (``focus``/``all``/comma-separated names).
    It cannot make missing evidence appear and it cannot change WorldState.
    """

    state, unavailable, error = _state_or_status(run_id, revision, source_frame_index)
    if error:
        return _error(error)
    if unavailable:
        return unavailable
    try:
        # Rendering is owned by this agent package.  The top-level tools
        # package exposes a compatibility import, but application agents must
        # not depend on that orchestration layer.
        from .tactical_board_renderer import render_svg
        scene = dict(state or {})
        scene["presentation"] = dict(scene.get("presentation") or {})
        scene["presentation"]["mode"] = "focused" if layers.strip() in {"", "focus", "sparse"} else "full"
        svg = render_svg(scene)
    except Exception as exc:  # renderer errors must be visible to Agent, never hidden
        return _json({"schema_version": TOOL_SCHEMA_VERSION, "status": "DEGRADED", "reason": f"renderer_error:{exc}", "evidence_refs": state.get("evidence_refs", [])})
    return _json({
        "schema_version": TOOL_SCHEMA_VERSION,
        "status": "OK",
        "format": "svg",
        "run_id": state.get("run_id"),
        "revision": state.get("revision"),
        "layers": layers,
        "svg": svg,
        "evidence_refs": state.get("evidence_refs", []),
    })


def _slice_records(state: Mapping[str, Any], key: str, t0: float | None, t1: float | None, player_id: str | None = None) -> list[Any]:
    rows = state.get(key, [])
    if not isinstance(rows, list):
        return []
    out = []
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        if player_id and row.get("player_id", row.get("entity_id")) != player_id:
            continue
        # Untimed records must not silently pass every interval query.
        try:
            t = _source_time(row.get("source_t_s", row.get("timestamp", row.get("t"))))
        except ValueError:
            continue
        if t0 is not None and t < t0:
            continue
        if t1 is not None and t > t1:
            continue
        out.append(dict(row))
    return out


@tool
def get_route_slice(run_id: str, revision: str, t0: float, t1: float, player_id: str | None = None) -> str:
    """Read published route evidence for a source-time interval."""

    state, unavailable, error = _state_or_status(run_id, revision, None)
    if error:
        return _error(error)
    if unavailable:
        return unavailable
    try:
        start, end = _source_time(t0), _source_time(t1)
    except (TypeError, ValueError):
        return _error("t0 and t1 must be numbers")
    if end < start:
        return _error("t1 must be >= t0")
    return _json({"schema_version": TOOL_SCHEMA_VERSION, "status": "OK", "run_id": state.get("run_id"), "revision": state.get("revision"), "routes": _slice_records(state, "routes", start, end, player_id), "evidence_refs": state.get("evidence_refs", [])})


@tool
def get_space_field(run_id: str, revision: str, timestamp: float, team: str = "") -> str:
    """Read a published space field at source time; no local Gaussian is inferred."""

    try:
        requested_t = _source_time(timestamp)
    except ValueError as exc:
        return _error(str(exc))
    state, unavailable, error = _state_or_status(run_id, revision, None)
    if error:
        return _error(error)
    if unavailable:
        return unavailable
    # A snapshot cannot answer arbitrary times. No nearest-frame interpolation
    # is authorized here; a publisher must provide an explicit matching view.
    if state["state_ref"]["source_t_s"] != requested_t:
        return _not_available("published space field does not match requested source time", run_id=state["run_id"], revision=state["revision"])
    spaces = state.get("space_fields", state.get("spaces", []))
    if not isinstance(spaces, list):
        spaces = []
    if team:
        spaces = [s for s in spaces if isinstance(s, Mapping) and s.get("team") == team]
    return _json({"schema_version": TOOL_SCHEMA_VERSION, "status": "OK", "run_id": state.get("run_id"), "revision": state.get("revision"), "timestamp": timestamp, "space_fields": spaces, "evidence_refs": state.get("evidence_refs", [])})


@tool
def get_pressure_timeline(run_id: str, revision: str, t0: float, t1: float, player_id: str) -> str:
    """Read pressure/Gravity evidence; official and proxy values remain separate."""

    state, unavailable, error = _state_or_status(run_id, revision, None)
    if error:
        return _error(error)
    if unavailable:
        return unavailable
    try:
        start, end = _source_time(t0), _source_time(t1)
    except (TypeError, ValueError):
        return _error("t0 and t1 must be numbers")
    if end < start:
        return _error("t1 must be >= t0")
    rows = _slice_records(state, "pressure_timeline", start, end, player_id)
    # The summary is frame-level, not necessarily player-level or interval-level.
    # Player pressure is supplied only by explicitly scoped timeline records.
    gravity = None
    return _json({"schema_version": TOOL_SCHEMA_VERSION, "status": "OK", "run_id": state.get("run_id"), "revision": state.get("revision"), "player_id": player_id, "pressure": rows, "gravity": gravity, "evidence_refs": state.get("evidence_refs", [])})


TOOLS = [get_tactical_state, render_tactical_board, get_route_slice, get_space_field, get_pressure_timeline]
