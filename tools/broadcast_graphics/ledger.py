"""Evidence ledger helpers for native broadcast-graphics renders."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .contracts import GraphicsSpecValidationError, canonical_sha256, validate_graphics_spec


LEDGER_SCHEMA = "broadcast_graphics_render_ledger/v2"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class RenderLedgerError(ValueError):
    pass


def build_render_ledger(
    graphics_spec: Mapping[str, Any],
    *,
    rendered_layers: Sequence[Mapping[str, Any]],
    withheld_layers: Sequence[Mapping[str, Any]],
    output_sha256: str,
    renderer: str = "native_opencv",
    occlusion: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a content-addressed ledger without treating it as visual proof."""

    validate_graphics_spec(graphics_spec)
    if not isinstance(output_sha256, str) or not _SHA256.fullmatch(output_sha256):
        raise RenderLedgerError("output_sha256 must be a lowercase SHA-256")
    expected = {str(layer["layer_id"]): str(layer["kind"]) for layer in graphics_spec["layers"]}
    seen: set[str] = set()
    rendered: list[dict[str, Any]] = []
    for raw in rendered_layers:
        if not isinstance(raw, Mapping):
            raise RenderLedgerError("rendered layer records must be objects")
        layer_id = str(raw.get("layer_id") or "")
        if layer_id not in expected or layer_id in seen:
            raise RenderLedgerError("rendered layer is unknown or duplicated")
        if raw.get("kind") != expected[layer_id]:
            raise RenderLedgerError("rendered layer kind does not match GraphicsSpec")
        seen.add(layer_id)
        rendered.append({"layer_id": layer_id, "kind": expected[layer_id], "phase": str(raw.get("phase") or "unspecified")})
    withheld: list[dict[str, Any]] = []
    withheld_ids: set[str] = set()
    for raw in withheld_layers:
        if not isinstance(raw, Mapping) or not isinstance(raw.get("reason"), str):
            raise RenderLedgerError("withheld layer records require a reason")
        layer_id = raw.get("layer_id")
        if layer_id is not None and str(layer_id) in seen:
            raise RenderLedgerError("a layer cannot be both rendered and withheld")
        if layer_id is not None:
            layer_id = str(layer_id)
            if layer_id not in expected or layer_id in withheld_ids:
                raise RenderLedgerError("withheld layer is unknown or duplicated")
            withheld_ids.add(layer_id)
        withheld.append({"layer_id": None if layer_id is None else str(layer_id), "reason": raw["reason"][:240]})
    missing = sorted(set(expected) - seen - {row["layer_id"] for row in withheld if row["layer_id"]})
    withheld.extend({"layer_id": layer_id, "reason": "renderer_ledger_missing"} for layer_id in missing)
    status = "READY" if len(seen) == len(expected) else ("DEGRADED" if seen else "BLOCKED")
    ledger: dict[str, Any] = {
        "schema_version": LEDGER_SCHEMA,
        "status": status,
        "renderer": renderer,
        "run_id": graphics_spec["run_id"],
        "revision": graphics_spec["revision"],
        "state_ref": dict(graphics_spec["state_ref"]),
        "graphics_spec_sha256": graphics_spec["hashes"]["graphics_spec_sha256"],
        "rendered_layers": rendered,
        "withheld_layers": withheld,
        "occlusion": dict(occlusion or {"mode": "none", "approved_subject_refs": []}),
        "output_sha256": output_sha256,
        "publication_status": graphics_spec["publication_status"],
        "visual_review_status": "NOT_RUN",
    }
    ledger["ledger_sha256"] = canonical_sha256(ledger)
    return ledger


def validate_render_ledger(ledger: Mapping[str, Any], graphics_spec: Mapping[str, Any]) -> None:
    """Verify identity/hash linkage.  This does not certify visual quality."""

    validate_graphics_spec(graphics_spec)
    if not isinstance(ledger, Mapping) or ledger.get("schema_version") != LEDGER_SCHEMA:
        raise RenderLedgerError("unsupported render ledger schema")
    for key in ("run_id", "revision", "state_ref", "graphics_spec_sha256", "publication_status"):
        expected = graphics_spec["hashes"]["graphics_spec_sha256"] if key == "graphics_spec_sha256" else graphics_spec[key]
        if ledger.get(key) != expected:
            raise RenderLedgerError(f"ledger {key} does not match GraphicsSpec")
    if ledger.get("status") not in {"READY", "DEGRADED", "BLOCKED", "FAILED"}:
        raise RenderLedgerError("unsupported ledger status")
    expected = {str(layer["layer_id"]): str(layer["kind"]) for layer in graphics_spec["layers"]}
    rendered, withheld = ledger.get("rendered_layers"), ledger.get("withheld_layers")
    if not isinstance(rendered, list) or not isinstance(withheld, list):
        raise RenderLedgerError("ledger layer records must be arrays")
    seen: set[str] = set()
    for row in rendered:
        if not isinstance(row, Mapping) or row.get("layer_id") not in expected or row.get("layer_id") in seen or row.get("kind") != expected[row["layer_id"]]:
            raise RenderLedgerError("rendered layer is unknown, duplicated, or has wrong kind")
        seen.add(row["layer_id"])
    withheld_ids: set[str] = set()
    for row in withheld:
        if not isinstance(row, Mapping) or not isinstance(row.get("reason"), str):
            raise RenderLedgerError("withheld layer must have a reason")
        layer_id = row.get("layer_id")
        if layer_id is not None:
            if layer_id not in expected or layer_id in seen or layer_id in withheld_ids:
                raise RenderLedgerError("withheld layer is unknown or duplicated")
            withheld_ids.add(layer_id)
    if seen | withheld_ids != set(expected):
        raise RenderLedgerError("ledger does not account for every compiled layer")
    expected_status = "READY" if len(seen) == len(expected) else ("DEGRADED" if seen else "BLOCKED")
    if ledger["status"] != "FAILED" and ledger["status"] != expected_status:
        raise RenderLedgerError("ledger status does not match rendered layers")
    if not isinstance(ledger.get("output_sha256"), str) or not _SHA256.fullmatch(ledger["output_sha256"]):
        raise RenderLedgerError("ledger output hash is invalid")
    claimed = ledger.get("ledger_sha256")
    payload = dict(ledger)
    payload.pop("ledger_sha256", None)
    if claimed != canonical_sha256(payload):
        raise RenderLedgerError("ledger hash mismatch")


__all__ = ["LEDGER_SCHEMA", "RenderLedgerError", "build_render_ledger", "validate_render_ledger"]
