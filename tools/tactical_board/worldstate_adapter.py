"""Read-only adapters from canonical WorldState to tactical-board scenes.

The tactical-board renderer is intentionally a presentation component.  This
module is the narrow boundary in front of it: it accepts a ``FrameState`` (or
its JSON mapping), carries the stable ``StateRef`` into the scene, and only
exposes a court point when the producer supplied explicit projection
provenance.  In particular, a legacy ``ball.xy`` from an image-space producer
is never silently interpreted as a court coordinate.

The adapter does not write WorldState, infer team sides from colors, calculate
Gravity, or manufacture routes/spaces.  Those operations belong to upstream
producers or to the Claim/VisualSpec compilation step.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping, Sequence
from typing import Any


TACTICAL_SCHEMA_VERSION = "tactical_board.v1"
WORLD_SCHEMA_VERSION = "world_state.v1"
COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 47.0
METERS_TO_FEET = 3.280839895013123

_VALID_PROJECTION_STATUS = {"ok", "valid", "observed", "derived", "projected"}
_UNKNOWN_PROJECTION_STATUS = {
    "unknown",
    "null",
    "none",
    "invalid",
    "unavailable",
    "not_projected",
    "not-projected",
    "quarantined",
    "stale",
}
_COURT_SPACES = {
    "court",
    "court_xy",
    "court_xy_ft",
    "court_ft",
    "court_xy_m",
    "court_m",
    "feet",
    "ft",
    "meters",
    "meter",
    "m",
}
_UNIT_TO_FT = {
    "ft": 1.0,
    "feet": 1.0,
    "foot": 1.0,
    "court_ft": 1.0,
    "court_xy_ft": 1.0,
    "m": METERS_TO_FEET,
    "meter": METERS_TO_FEET,
    "meters": METERS_TO_FEET,
    "court_m": METERS_TO_FEET,
    "court_xy_m": METERS_TO_FEET,
}


class TacticalBoardAdapterError(ValueError):
    """Raised when the immutable state identity or adapter contract is invalid."""


def _dump(value: Any) -> Any:
    """Convert a Pydantic/dataclass-like object to JSON-like values."""

    if isinstance(value, Mapping):
        return {str(key): _dump(item) for key, item in value.items()}
    model_dump = getattr(value, "model_dump", None)
    if callable(model_dump):
        return _dump(model_dump(mode="python", exclude_none=False))
    as_dict = getattr(value, "dict", None)
    if callable(as_dict) and not isinstance(value, type):
        try:
            return _dump(as_dict())
        except TypeError:
            pass
    if isinstance(value, tuple):
        return [_dump(item) for item in value]
    if isinstance(value, list):
        return [_dump(item) for item in value]
    return value


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _refs(*values: Any) -> list[str]:
    """Collect explicit evidence ids without inventing one for a missing ref."""

    result: list[str] = []
    seen: set[str] = set()

    def add(value: Any) -> None:
        if isinstance(value, str):
            text = value.strip()
            if text and text not in seen:
                seen.add(text)
                result.append(text)
        elif isinstance(value, Mapping):
            for key in ("id", "ref", "evidence_ref", "observation_ref"):
                if value.get(key) is not None:
                    add(value[key])
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            for item in value:
                add(item)

    for value in values:
        add(value)
    return result


def _state_ref(
    state_ref: Mapping[str, Any],
    *,
    run_id: str,
    revision: str,
) -> dict[str, Any]:
    if not isinstance(state_ref, Mapping):
        raise TacticalBoardAdapterError("state_ref must be an explicit mapping")
    required = ("run_id", "revision", "seg_id", "source_frame_index", "source_t_s")
    missing = [key for key in required if state_ref.get(key) is None]
    if missing:
        raise TacticalBoardAdapterError(
            "state_ref is missing required fields: " + ", ".join(missing)
        )
    ref_run = _string(state_ref.get("run_id"))
    ref_revision = _string(state_ref.get("revision"))
    if ref_run != run_id or ref_revision != revision:
        raise TacticalBoardAdapterError(
            "state_ref run_id/revision must match adapter arguments"
        )
    frame_index_number = _finite_number(state_ref.get("source_frame_index"))
    source_t = _finite_number(state_ref.get("source_t_s"))
    if (
        frame_index_number is None
        or frame_index_number < 0
        or int(frame_index_number) != frame_index_number
        or source_t is None
        or source_t < 0
    ):
        raise TacticalBoardAdapterError(
            "state_ref source_frame_index/source_t_s must be finite and non-negative"
        )
    out = dict(_dump(state_ref))
    out["run_id"] = run_id
    out["revision"] = revision
    out["seg_id"] = str(state_ref["seg_id"])
    out["source_frame_index"] = int(frame_index_number)
    out["source_t_s"] = source_t
    out.setdefault("world_state_schema_version", WORLD_SCHEMA_VERSION)
    return out


def _provenance_candidates(
    record: Mapping[str, Any],
    *,
    point_kind: str,
    entity_key: str | None,
    coordinate_provenance: Mapping[str, Any] | None,
) -> list[Any]:
    if point_kind == "ball":
        keys = (
            "court_xy_provenance",
            "ground_xy_provenance",
            "projected_xy_provenance",
            "xy_provenance",
            "position_provenance",
            "projection",
        )
    elif point_kind == "space":
        keys = (
            "center_provenance",
            "anchor_provenance",
            "position_provenance",
            "projection",
        )
    else:
        keys = (
            "court_xy_provenance",
            "position_provenance",
            "footpoint_provenance",
            "projection",
        )
    values = [record[key] for key in keys if key in record]
    if coordinate_provenance and entity_key:
        override = coordinate_provenance.get(entity_key)
        if override is None:
            # Accept common aliases while keeping the override table explicit
            # and caller-owned.  No alias is synthesized into an EntityRef.
            aliases = [entity_key.rsplit("/", 1)[-1]]
            for alias in (
                record.get("player_id"),
                record.get("id"),
                record.get("track_id"),
                f"track_{record.get('track_id')}" if record.get("track_id") is not None else None,
            ):
                if alias is not None:
                    aliases.append(str(alias))
            override = next(
                (coordinate_provenance.get(alias) for alias in aliases if alias in coordinate_provenance),
                None,
            )
        if override is not None:
            values.insert(0, override)
    # A producer may use separate, explicit space/unit fields.  They are only
    # combined here when both are present; no default unit is assumed.
    if record.get("coordinate_space") is not None or record.get("coordinate_unit") is not None:
        values.append(
            {
                "space": record.get("coordinate_space"),
                "unit": record.get("coordinate_unit"),
                "status": record.get("projection_status", "unknown"),
                "source": record.get("coordinate_source"),
                "confidence": record.get("coordinate_confidence"),
                "evidence_refs": record.get("evidence_refs"),
            }
        )
    return values


def _normalise_provenance(value: Any) -> dict[str, Any] | None:
    if isinstance(value, str):
        token = value.strip().lower()
        if token in _UNKNOWN_PROJECTION_STATUS:
            return {"status": "unknown", "source": token, "reason": "projection_unavailable"}
        if token in _UNIT_TO_FT and token not in {"ft", "m", "feet", "meters"}:
            unit = "m" if token.endswith("_m") or token in {"court_m", "court_xy_m"} else "ft"
            return {"status": "valid", "space": "court", "unit": unit, "source": token}
        # A bare homography label is not enough: its target space and unit are
        # still required to prevent image pixels from entering the board.
        return {"status": "unknown", "source": token, "reason": "space_or_unit_missing"}
    if not isinstance(value, Mapping):
        return None
    data = dict(_dump(value))
    status = _string(data.get("status", data.get("state", data.get("validity"))))
    if data.get("valid") is False:
        status = "invalid"
    elif data.get("valid") is True and status is None:
        status = "valid"
    status = (status or "unknown").lower()
    space = _string(
        data.get("space", data.get("coordinate_space", data.get("source_space")))
    )
    unit = _string(data.get("unit", data.get("coordinate_unit")))
    source = _string(data.get("source", data.get("method", data.get("producer"))))
    confidence = _finite_number(data.get("confidence", data.get("score")))
    result = {
        "status": status,
        "space": space,
        "unit": unit,
        "source": source or "unknown",
        "confidence": confidence,
        "evidence_refs": _refs(data.get("evidence_refs"), data.get("evidence")),
    }
    for key in ("valid_interval", "reason", "quality", "model_ref", "calibration_ref"):
        if data.get(key) is not None:
            result[key] = _dump(data[key])
    return result


def _point_value(value: Any) -> tuple[float, float] | None:
    if isinstance(value, Mapping):
        for key in ("court_xy_ft", "court_xy_m", "ground_xy_ft", "ground_xy_m", "projected_xy_ft", "projected_xy_m", "xy", "point", "position"):
            if key in value:
                return _point_value(value[key])
        if "x" in value and "y" in value:
            x, y = _finite_number(value.get("x")), _finite_number(value.get("y"))
            return (x, y) if x is not None and y is not None else None
        return None
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)) and len(value) >= 2:
        x, y = _finite_number(value[0]), _finite_number(value[1])
        return (x, y) if x is not None and y is not None else None
    return None


def _coordinate(
    record: Mapping[str, Any],
    *,
    point_kind: str,
    entity_key: str | None,
    coordinate_provenance: Mapping[str, Any] | None,
) -> tuple[list[float] | None, dict[str, Any]]:
    """Return a court-feet point and an auditable projection status."""

    if point_kind == "ball":
        keys = (
            "court_xy_ft",
            "ground_xy_ft",
            "projected_xy_ft",
            "court_xy_m",
            "ground_xy_m",
            "projected_xy_m",
            "court_xy",
            "xy",
            "position",
        )
    elif point_kind == "space":
        # Insight anchors use ``anchor`` while Gaussian fields use ``center``;
        # both are explicit court points and must pass the same provenance gate.
        keys = ("center", "mu", "position", "point", "anchor")
    else:
        keys = ("court_xy_ft", "court_xy_m", "court_xy", "position", "xy")
    key = next((candidate for candidate in keys if candidate in record), None)
    raw = record.get(key) if key is not None else None
    provenance = None
    for candidate in _provenance_candidates(
        record,
        point_kind=point_kind,
        entity_key=entity_key,
        coordinate_provenance=coordinate_provenance,
    ):
        provenance = _normalise_provenance(candidate)
        if provenance is not None:
            break
    if provenance is None:
        provenance = {
            "status": "unknown",
            "space": None,
            "unit": None,
            "source": "unknown",
            "confidence": None,
            "evidence_refs": [],
            "reason": "projection_provenance_missing",
        }
    status = str(provenance.get("status") or "unknown").lower()
    space = str(provenance.get("space") or "").lower()
    unit = str(provenance.get("unit") or "").lower()
    multiplier = _UNIT_TO_FT.get(unit)
    if space not in _COURT_SPACES or multiplier is None or status not in _VALID_PROJECTION_STATUS:
        if "reason" not in provenance:
            provenance["reason"] = (
                "projection_not_valid" if status in _UNKNOWN_PROJECTION_STATUS else "court_space_or_unit_missing"
            )
        provenance["status"] = "unknown"
        return None, provenance
    point = _point_value(raw)
    if point is None:
        provenance["status"] = "unknown"
        provenance["reason"] = "point_missing_or_non_finite"
        return None, provenance
    x, y = point[0] * multiplier, point[1] * multiplier
    if not (-1e-9 <= x <= COURT_WIDTH_FT + 1e-9 and -1e-9 <= y <= COURT_LENGTH_FT + 1e-9):
        provenance["status"] = "unknown"
        provenance["reason"] = "point_outside_half_court"
        return None, provenance
    provenance["status"] = status
    provenance["space"] = "court"
    provenance["unit"] = "ft"
    provenance["value_source_key"] = key
    return [round(x, 6), round(y, 6)], provenance


def _entity_key(record: Mapping[str, Any], index: int, run_id: str, seg_id: str) -> str:
    track = record.get("track_id")
    if track is not None:
        return f"{run_id}/{seg_id}/track_{track}"
    player_id = _string(record.get("player_id", record.get("id")))
    return f"{run_id}/{seg_id}/{player_id or f'entity_{index + 1}'}"


def _label(record: Mapping[str, Any], fallback: str) -> str:
    for key in ("label", "jersey", "number", "name", "player_id", "id", "track_id"):
        value = _string(record.get(key))
        if value:
            return value
    return fallback


def _team(record: Mapping[str, Any]) -> str:
    value = _string(record.get("team", record.get("team_id")))
    if not value:
        return "unknown"
    upper = value.upper()
    if upper in {"HOU", "DAL", "REF", "UNKNOWN"}:
        return upper
    if upper in {"OFFENSE", "DEFENSE"}:
        return upper.lower()
    return value


def _metric(value: Any, *, default_source: str, default_unit: str | None = None) -> dict[str, Any] | None:
    if isinstance(value, Mapping):
        number = value.get("value", value.get("score", value.get("metric")))
        source = _string(value.get("source", value.get("provenance"))) or default_source
        unit = _string(value.get("unit")) or default_unit
        confidence = _finite_number(value.get("confidence"))
        result: dict[str, Any] = {"value": number, "source": source}
        if unit is not None:
            result["unit"] = unit
        if confidence is not None:
            result["confidence"] = confidence
        refs = _refs(value.get("evidence_refs"), value.get("evidence"))
        if refs:
            result["evidence_refs"] = refs
        return result
    number = _finite_number(value)
    if number is None:
        return None
    result = {"value": number, "source": default_source}
    if default_unit is not None:
        result["unit"] = default_unit
    return result


def _safe_status(value: Any, *, fallback: str = "unknown") -> str:
    """Map producer-specific states to the small public board status enum."""

    status = (_string(value) or fallback).lower()
    if status in {"ok", "valid"}:
        return "valid"
    if status in {"observed", "derived", "projected", "unknown", "invalid", "stale"}:
        return status
    # quarantined/not_visible/not_detected/ambiguous and arbitrary producer
    # labels are intentionally fail-closed for the presentation contract.
    return "unknown"


def _explicit_history(
    record: Mapping[str, Any],
    *,
    entity_key: str,
    coordinate_provenance: Mapping[str, Any] | None,
) -> list[Any]:
    raw = record.get("trajectory", record.get("history"))
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    common = record.get("history_provenance")
    result: list[Any] = []
    for item in raw:
        if isinstance(item, Mapping):
            point_record = dict(item)
            if common is not None and not any(
                key in point_record
                for key in ("court_xy_provenance", "position_provenance", "projection")
            ):
                point_record["position_provenance"] = common
        else:
            point_record = {"position": item, "position_provenance": common}
        point, _ = _coordinate(
            point_record,
            point_kind="player",
            entity_key=entity_key,
            coordinate_provenance=coordinate_provenance,
        )
        result.append(point)
    return result


def _normalise_entity(
    record: Mapping[str, Any],
    *,
    index: int,
    run_id: str,
    seg_id: str,
    coordinate_provenance: Mapping[str, Any] | None,
) -> dict[str, Any]:
    key = _entity_key(record, index, run_id, seg_id)
    point, projection = _coordinate(
        record,
        point_kind="player",
        entity_key=key,
        coordinate_provenance=coordinate_provenance,
    )
    player_id = _string(record.get("player_id", record.get("id"))) or key.rsplit("/", 1)[-1]
    team = _team(record)
    refs = _refs(record.get("evidence_refs"), record.get("sources"), projection.get("evidence_refs"))
    status = _safe_status(
        record.get("status") if point is not None else "unknown",
        fallback=projection["status"] if point is not None else "unknown",
    )
    entity = {
        "id": player_id,
        "entity_ref": key,
        "track_ref": {
            "run_id": run_id,
            "seg_id": seg_id,
            "track_id": record.get("track_id"),
        },
        "team": team,
        "entity_type": "referee" if team == "REF" or str(record.get("entity_type", record.get("role", ""))).lower() in {"ref", "referee", "official"} else "player",
        "kind": "referee" if team == "REF" or str(record.get("entity_type", record.get("role", ""))).lower() in {"ref", "referee", "official"} else "player",
        "label": _label(record, player_id),
        "position": point,
        "xy": point,
        "court_xy_ft": point,
        "position_provenance": projection,
        "status": status,
        "confidence": projection.get("confidence"),
        "evidence_refs": refs,
    }
    history = _explicit_history(
        record,
        entity_key=key,
        coordinate_provenance=coordinate_provenance,
    )
    if history:
        entity["history"] = history
        entity["trajectory"] = history
    if record.get("possession") is not None:
        entity["possession"] = record.get("possession")
        if record.get("possession") is True:
            entity["active"] = True
    if isinstance(record.get("pose"), Mapping):
        entity["pose"] = _dump(record["pose"])
    if isinstance(record.get("orientation"), Mapping):
        entity["orientation"] = _dump(record["orientation"])
    pressure = record.get("pressure")
    if isinstance(pressure, Mapping):
        pressure_proxy = pressure.get("gravity_proxy", pressure.get("pressure_score"))
        metric = _metric(pressure_proxy, default_source="derived_proxy", default_unit="normalized")
        if metric is not None:
            entity["gravity_proxy"] = metric
            entity["pressure_proxy"] = metric
        entity["pressure"] = _dump(pressure)
    explicit_proxy = record.get("gravity_proxy")
    metric = _metric(explicit_proxy, default_source="derived_proxy", default_unit="normalized")
    if metric is not None:
        entity["gravity_proxy"] = metric
        entity["pressure_proxy"] = metric
    return entity


def _find_possessor(players: Sequence[Mapping[str, Any]], ball: Mapping[str, Any]) -> str | None:
    possessor = _string(ball.get("possessor"))
    if possessor:
        for player in players:
            if possessor in {
                _string(player.get("player_id")),
                _string(player.get("id")),
                _string(player.get("track_id")),
                f"track_{player.get('track_id')}" if player.get("track_id") is not None else None,
            }:
                return _string(player.get("player_id", player.get("id")))
    holders = [
        _string(player.get("player_id", player.get("id")))
        for player in players
        if player.get("possession") is True
    ]
    return holders[0] if len(holders) == 1 else None


def _normalise_ball(
    ball: Mapping[str, Any],
    *,
    run_id: str,
    seg_id: str,
    coordinate_provenance: Mapping[str, Any] | None,
) -> dict[str, Any]:
    point, projection = _coordinate(
        ball,
        point_kind="ball",
        entity_key=f"{run_id}/{seg_id}/ball",
        coordinate_provenance=coordinate_provenance,
    )
    refs = _refs(ball.get("evidence_refs"), ball.get("sources"), projection.get("evidence_refs"))
    result: dict[str, Any] = {
        "id": _string(ball.get("id")) or "ball",
        "kind": "ball",
        "entity_type": "ball",
        "position": point,
        "xy": point,
        "court_xy_ft": point,
        "position_provenance": projection,
        "status": _safe_status(
            ball.get("status") if point is not None else "unknown",
            fallback=projection["status"] if point is not None else "unknown",
        ),
        "confidence": projection.get("confidence", _finite_number(ball.get("confidence"))),
        "evidence_refs": refs,
        "possessor": ball.get("possessor"),
        "source": ball.get("source", "unknown"),
    }
    if "image_xy_px" in ball:
        result["image_xy_px"] = _dump(ball["image_xy_px"])
    return result


def _normalise_spaces(
    space: Any,
    *,
    run_id: str,
    seg_id: str,
    coordinate_provenance: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    if not isinstance(space, Mapping):
        return []
    candidates: list[Any] = []
    for key in ("fields", "space_fields", "zones", "spaces"):
        value = space.get(key)
        if isinstance(value, Mapping):
            candidates.extend(value.values())
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            candidates.extend(value)
    if not candidates and any(key in space for key in ("center", "mu", "position")):
        candidates = [space]
    result: list[dict[str, Any]] = []
    for index, value in enumerate(candidates):
        if not isinstance(value, Mapping):
            continue
        item = dict(_dump(value))
        key = f"{run_id}/{seg_id}/space_{index + 1}"
        point, projection = _coordinate(
            item,
            point_kind="space",
            entity_key=key,
            coordinate_provenance=coordinate_provenance,
        )
        out = {
            "id": _string(item.get("id")) or f"space_{index + 1}",
            "kind": item.get("kind", item.get("type", "offense")),
            "center": point,
            "position": point,
            "center_provenance": projection,
            "status": _safe_status(
                item.get("status") if point is not None else "unknown",
                fallback=projection["status"] if point is not None else "unknown",
            ),
            "label": item.get("label", "space"),
            "evidence_refs": _refs(item.get("evidence_refs"), projection.get("evidence_refs")),
        }
        for key_name in ("rx", "ry", "sigma", "radius", "angle_deg", "theta_deg", "opacity", "priority", "active"):
            if key_name in item:
                out[key_name] = _dump(item[key_name])
        result.append(out)
    return result


def _normalise_routes(frame: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw: list[Any] = []
    for key in ("routes", "arrows", "actions"):
        value = frame.get(key)
        if isinstance(value, Mapping):
            raw.extend(value.values())
        elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
            raw.extend(value)
    result: list[dict[str, Any]] = []
    for value in raw:
        if not isinstance(value, Mapping):
            continue
        item = dict(_dump(value))
        # Geometry remains producer-owned.  The renderer will withhold an arrow
        # whose endpoints are unknown; no event label is turned into a route.
        out = {
            key: item[key]
            for key in ("id", "kind", "type", "from", "to", "start", "end", "source", "target", "label", "curve", "priority", "active", "evidence_refs")
            if key in item
        }
        if "evidence_refs" in out:
            out["evidence_refs"] = _refs(out["evidence_refs"])
        result.append(out)
    return result


def _normalise_insights(
    frame: Mapping[str, Any],
    *,
    ball: Mapping[str, Any],
    coordinate_provenance: Mapping[str, Any] | None,
    run_id: str,
    seg_id: str,
) -> list[dict[str, Any]]:
    raw = frame.get("insights", frame.get("hud", []))
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        raw = []
    result: list[dict[str, Any]] = []
    for index, value in enumerate(raw):
        if not isinstance(value, Mapping):
            continue
        item = dict(_dump(value))
        out = {key: item[key] for key in ("id", "kind", "type", "label", "value", "unit", "source", "confidence", "evidence_refs") if key in item}
        anchor, projection = _coordinate(
            item,
            point_kind="space",
            entity_key=f"{run_id}/{seg_id}/insight_{index + 1}",
            coordinate_provenance=coordinate_provenance,
        )
        if anchor is not None:
            out["anchor"] = anchor
            out["anchor_provenance"] = projection
        elif any(key in item for key in ("anchor", "position", "center", "point")):
            out["anchor"] = None
            out["anchor_provenance"] = projection
        if "evidence_refs" in out:
            out["evidence_refs"] = _refs(out["evidence_refs"])
        result.append(out)
    stats = frame.get("official_stats")
    if isinstance(stats, Mapping) and stats.get("source") == "official":
        xfg = _metric(stats.get("xfg_last_shot"), default_source="official", default_unit="normalized")
        if xfg is not None:
            out = {"kind": "shot_q", "label": "SHOT_Q", "value": xfg["value"], "source": xfg["source"], "unit": xfg.get("unit", "normalized")}
            if xfg.get("confidence") is not None:
                out["confidence"] = xfg["confidence"]
            if xfg.get("evidence_refs"):
                out["evidence_refs"] = xfg["evidence_refs"]
            ball_point = ball.get("position")
            if ball_point is not None:
                out["anchor"] = ball_point
            result.append(out)
    return result


def _normalise_gravity(frame: Mapping[str, Any]) -> dict[str, Any]:
    stats = frame.get("official_stats")
    gravity: dict[str, Any] = {}
    if isinstance(stats, Mapping) and stats.get("source") == "official" and isinstance(stats.get("gravity"), Mapping):
        source = "official"
        raw = stats["gravity"]
        for key in ("expected", "actual"):
            if key in raw:
                metric = _metric(raw[key], default_source=source)
                if metric is not None:
                    gravity[key] = metric
    # A proxy is accepted only when a producer names it explicitly.  It is not
    # computed from pressure_score here.
    explicit = frame.get("gravity_proxy")
    if explicit is None and isinstance(frame.get("space"), Mapping):
        explicit = frame["space"].get("gravity_proxy")
    metric = _metric(explicit, default_source="derived_proxy", default_unit="normalized")
    if metric is not None:
        gravity["proxy"] = metric
    if gravity:
        gravity["note"] = "Official metrics and gravity_proxy are separate supplied fields"
    return gravity


def _evidence_records(frame: Mapping[str, Any], entities: Sequence[Mapping[str, Any]], ball: Mapping[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(ref: Any, source: str = "world_state") -> None:
        if isinstance(ref, Mapping):
            identifier = _string(ref.get("id", ref.get("ref", ref.get("evidence_ref"))))
            if identifier is None:
                return
            record = dict(_dump(ref))
            record.setdefault("id", identifier)
        else:
            identifier = _string(ref)
            if identifier is None:
                return
            record = {"id": identifier, "source": source}
        if identifier in seen:
            return
        seen.add(identifier)
        record.setdefault("source", source)
        result.append(record)

    raw = frame.get("evidence", frame.get("evidence_refs", []))
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        for item in raw:
            add(item)
    elif raw:
        add(raw)
    for entity in list(entities) + [ball]:
        source = str((entity.get("position_provenance") or {}).get("source", "world_state"))
        for ref in entity.get("evidence_refs", []):
            add(ref, source)
    return result


def frame_state_to_tactical_scene(
    frame_state: Any,
    *,
    run_id: str,
    revision: str,
    state_ref: Mapping[str, Any],
    focus_policy: str = "sparse",
    coordinate_provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Compile one immutable FrameState into a renderer-compatible scene.

    ``state_ref`` is deliberately mandatory.  A legacy ``frame_id`` or a
    timestamp cannot stand in for ``source_frame_index`` because it loses the
    run/segment namespace required for replay and evidence lookup.
    """

    frame = _dump(frame_state)
    if not isinstance(frame, Mapping):
        raise TacticalBoardAdapterError("frame_state must be a FrameState or mapping")
    frame = dict(frame)
    ref = _state_ref(state_ref, run_id=run_id, revision=revision)
    seg_id = ref["seg_id"]

    raw_players = frame.get("players", [])
    if isinstance(raw_players, Mapping):
        raw_players = list(raw_players.values())
    if not isinstance(raw_players, Sequence) or isinstance(raw_players, (str, bytes)):
        raw_players = []
    normalised_players: list[dict[str, Any]] = []
    normalised_officials: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    for index, value in enumerate(raw_players):
        if not isinstance(value, Mapping):
            continue
        entity = _normalise_entity(
            value,
            index=index,
            run_id=run_id,
            seg_id=seg_id,
            coordinate_provenance=coordinate_provenance,
        )
        count = seen_ids.get(entity["id"], 0)
        seen_ids[entity["id"]] = count + 1
        if count:
            entity["id"] = f"{entity['id']}#{count + 1}"
        if entity["entity_type"] == "referee":
            normalised_officials.append(entity)
        else:
            normalised_players.append(entity)

    # Some producers keep officials outside players.  They are accepted only as
    # explicit records and go through the exact same projection checks.
    raw_officials = frame.get("officials", frame.get("referees", []))
    if isinstance(raw_officials, Mapping):
        raw_officials = list(raw_officials.values())
    if isinstance(raw_officials, Sequence) and not isinstance(raw_officials, (str, bytes)):
        for index, value in enumerate(raw_officials):
            if isinstance(value, Mapping):
                record = dict(value)
                record.setdefault("team", "REF")
                normalised_officials.append(
                    _normalise_entity(
                        record,
                        index=index,
                        run_id=run_id,
                        seg_id=seg_id,
                        coordinate_provenance=coordinate_provenance,
                    )
                )

    raw_ball = frame.get("ball")
    ball_record = dict(raw_ball) if isinstance(raw_ball, Mapping) else {}
    ball = _normalise_ball(
        ball_record,
        run_id=run_id,
        seg_id=seg_id,
        coordinate_provenance=coordinate_provenance,
    )
    possessor = _find_possessor(raw_players, ball_record)
    if possessor is not None:
        ball["possessor"] = possessor

    explicit_offense = _string(frame.get("offense_team", frame.get("possession_team")))
    if explicit_offense is None and possessor is not None:
        for player in normalised_players:
            if player["id"] == possessor or player.get("entity_ref", "").endswith(f"/{possessor}"):
                if player["team"] not in {"unknown", "REF"}:
                    explicit_offense = player["team"]
                    break
    teams = {player["team"] for player in normalised_players if player["team"] not in {"unknown", "REF", "offense", "defense"}}
    explicit_defense = _string(frame.get("defense_team"))
    if explicit_defense is None and explicit_offense and len(teams) == 2:
        remaining = teams - {explicit_offense}
        if len(remaining) == 1:
            explicit_defense = next(iter(remaining))

    game = frame.get("game") if isinstance(frame.get("game"), Mapping) else {}
    camera = frame.get("camera") if isinstance(frame.get("camera"), Mapping) else {}
    timestamp = _finite_number(frame.get("timestamp"))
    if timestamp is None:
        timestamp = ref["source_t_s"]
    quarter = game.get("quarter")
    game_clock = game.get("game_clock")
    shot_clock = game.get("shot_clock")
    court_conf = _finite_number(camera.get("homography_confidence"))
    spaces = _normalise_spaces(
        frame.get("space"),
        run_id=run_id,
        seg_id=seg_id,
        coordinate_provenance=coordinate_provenance,
    )
    routes = _normalise_routes(frame)
    insights = _normalise_insights(
        frame,
        ball=ball,
        coordinate_provenance=coordinate_provenance,
        run_id=run_id,
        seg_id=seg_id,
    )
    gravity = _normalise_gravity(frame)
    evidence = _evidence_records(frame, normalised_players + normalised_officials, ball)
    unknown_entities = sum(entity.get("position") is None for entity in normalised_players + normalised_officials)
    if ball.get("position") is None:
        unknown_entities += 1
    status = "DEGRADED" if unknown_entities else "OK"
    presentation_mode = "focused" if focus_policy.lower() in {"sparse", "focused", "focus", "minimal"} else "full"
    scene: dict[str, Any] = {
        "schema_version": TACTICAL_SCHEMA_VERSION,
        "run_id": run_id,
        "revision": revision,
        "state_ref": ref,
        "world_state_schema_version": ref.get("world_state_schema_version", WORLD_SCHEMA_VERSION),
        "status": status,
        "degraded_reasons": (["one_or_more_projection_points_unavailable"] if unknown_entities else []),
        "timestamp": timestamp,
        "quarter": quarter,
        "game_clock": game_clock,
        "shot_clock": shot_clock,
        "offense_team": explicit_offense,
        "defense_team": explicit_defense,
        "title": "NBA half-court tactical board",
        "subtitle": f"{run_id} · {seg_id} · source frame {ref['source_frame_index']}",
        "theme": "plain",
        "focus_policy": focus_policy,
        "presentation": {
            "mode": presentation_mode,
            "max_arrows": 1 if presentation_mode == "focused" else 999,
            "max_spaces": 2 if presentation_mode == "focused" else 999,
            "max_trajectories": 1 if presentation_mode == "focused" else 999,
        },
        # Keep the policy as a first-class field for downstream validators and
        # AgentCore callers; ``presentation.mode`` remains the renderer-facing
        # compatibility field.
        "focus_policy": presentation_mode,
        "court": {
            "projection": "court_xy_ft",
            "units": "ft",
            "width_ft": COURT_WIDTH_FT,
            "length_ft": COURT_LENGTH_FT,
            "origin": "baseline_left",
            "orientation": "toward_half_court",
            "source": "court_model.v3",
            "status": "declared",
            "confidence": court_conf,
        },
        "players": normalised_players,
        "officials": normalised_officials,
        "ball": ball,
        "routes": routes,
        "arrows": routes,
        "space_fields": spaces,
        "spaces": spaces,
        "insights": insights,
        "gravity": gravity,
        "evidence": evidence,
        "evidence_refs": [record["id"] for record in evidence if record.get("id")],
        "source": {
            "adapter": "worldstate_adapter",
            "world_state_schema_version": ref.get("world_state_schema_version", WORLD_SCHEMA_VERSION),
            "state_ref": ref,
        },
    }
    return scene


def visual_spec_to_tactical_scene(
    visual_spec: Any,
    world_state: Any,
    *,
    run_id: str,
    revision: str,
    state_ref: Mapping[str, Any],
    focus_policy: str = "sparse",
    coordinate_provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Overlay explicit, already-gated VisualSpec layers onto a board scene.

    The repository does not currently ship a runtime VisualSpec compiler.  This
    reserved adapter accepts its future JSON shape without making the tactical
    board depend on a concrete implementation: only named renderer fields are
    copied, while the WorldState remains the source for entities and identity.
    """

    spec = _dump(visual_spec)
    if not isinstance(spec, Mapping):
        raise TacticalBoardAdapterError("visual_spec must be a mapping")
    scene = frame_state_to_tactical_scene(
        world_state,
        run_id=run_id,
        revision=revision,
        state_ref=state_ref,
        focus_policy=focus_policy,
        coordinate_provenance=coordinate_provenance,
    )
    layers = spec.get("renderer_contract", spec.get("layers", spec))
    if isinstance(layers, Mapping):
        for key in ("routes", "arrows", "spaces", "space_fields", "insights", "gravity"):
            if key in layers:
                scene[key] = copy.deepcopy(layers[key])
        if "routes" in layers:
            scene["arrows"] = copy.deepcopy(layers["routes"])
        elif "arrows" in layers:
            scene["routes"] = copy.deepcopy(layers["arrows"])
        if "space_fields" in layers:
            scene["spaces"] = copy.deepcopy(layers["space_fields"])
        elif "spaces" in layers:
            scene["space_fields"] = copy.deepcopy(layers["spaces"])
        refs = _refs(spec.get("evidence_refs"), spec.get("evidence"))
        if refs:
            existing = {record.get("id") for record in scene["evidence"]}
            for ref in refs:
                if ref not in existing:
                    scene["evidence"].append({"id": ref, "source": "visual_spec"})
            scene["evidence_refs"] = [record["id"] for record in scene["evidence"] if record.get("id")]
        if spec.get("spec_id") is not None:
            scene["visual_spec_ref"] = {
                "spec_id": spec["spec_id"],
                "revision": spec.get("revision", revision),
            }
    return scene


__all__ = [
    "TACTICAL_SCHEMA_VERSION",
    "WORLD_SCHEMA_VERSION",
    "TacticalBoardAdapterError",
    "frame_state_to_tactical_scene",
    "build_tactical_board_state",
    "visual_spec_to_tactical_scene",
]

# Explicit compatibility name used by AgentCore/tool registration drafts.
build_tactical_board_state = frame_state_to_tactical_scene
