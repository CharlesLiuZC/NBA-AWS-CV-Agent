"""QA and local-release manifests with explicit proof boundaries."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from .contracts import canonical_sha256, validate_graphics_spec
from .ledger import validate_render_ledger


QA_SCHEMA = "broadcast_graphics_qa/v1"
LOCAL_RELEASE_SCHEMA = "broadcast_graphics_local_release/v1"
_CHECK_STATES = {"PASS", "FAIL", "NOT_RUN", "UNVERIFIED", "NOT_AVAILABLE"}


def _external_check(value: Mapping[str, Any] | None, name: str) -> dict[str, Any]:
    if value is None:
        return {"name": name, "status": "NOT_RUN", "evidence_refs": []}
    status = value.get("status")
    if status not in _CHECK_STATES:
        raise ValueError(f"{name}.status is not allowed")
    refs = value.get("evidence_refs", [])
    if not isinstance(refs, list):
        raise ValueError(f"{name}.evidence_refs must be an array")
    if status == "PASS" and (not refs or any(not isinstance(ref, str) or not ref.strip() for ref in refs)):
        raise ValueError(f"{name} PASS requires inspectable evidence refs")
    result = {"name": name, "status": status, "evidence_refs": list(refs)}
    if value.get("limitations") is not None:
        if not isinstance(value["limitations"], list):
            raise ValueError(f"{name}.limitations must be an array")
        result["limitations"] = list(value["limitations"])
    return result


def build_qa_manifest(
    graphics_spec: Mapping[str, Any],
    *,
    render_ledger: Mapping[str, Any] | None = None,
    tracking_report: Mapping[str, Any] | None = None,
    mask_report: Mapping[str, Any] | None = None,
    visual_review: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Separate machine-contract success from unperformed visual checks."""

    validate_graphics_spec(graphics_spec)
    checks = [
        {
            "name": "metadata_contract",
            "status": "PASS",
            "evidence_refs": [f"graphics:{graphics_spec['hashes']['graphics_spec_sha256']}"],
        },
        _external_check(tracking_report, "automatic_tracking"),
        _external_check(mask_report, "mask_quality"),
        _external_check(visual_review, "visual_review"),
    ]
    render_status = "NOT_RUN"
    ledger_sha = None
    if render_ledger is not None:
        validate_render_ledger(render_ledger, graphics_spec)
        render_status = str(render_ledger["status"])
        ledger_sha = str(render_ledger["ledger_sha256"])
    qa: dict[str, Any] = {
        "schema_version": QA_SCHEMA,
        "run_id": graphics_spec["run_id"],
        "revision": graphics_spec["revision"],
        "state_ref": dict(graphics_spec["state_ref"]),
        "graphics_spec_sha256": graphics_spec["hashes"]["graphics_spec_sha256"],
        "metadata_contract_status": "PASS",
        "render_status": render_status,
        "render_ledger_sha256": ledger_sha,
        "checks": checks,
        "publication_eligible": False,
        "publication_status": graphics_spec["publication_status"],
        "proof_boundary": "metadata PASS does not prove tracking, masks, visual quality, or cloud publication",
        "services": {
            "s3": "UNVERIFIED",
            "cloudfront": "UNVERIFIED",
            "agentcore": "UNVERIFIED",
            "omni": "NOT_AVAILABLE",
        },
    }
    qa["qa_sha256"] = canonical_sha256(qa)
    return qa


def build_local_release_manifest(
    *,
    run_id: str,
    revision: str,
    artifacts: Mapping[str, bytes],
    qa_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Describe immutable local artifacts; never claim an S3 publication."""

    if not isinstance(artifacts, Mapping) or not artifacts:
        raise ValueError("artifacts must contain at least one local artifact")
    if qa_manifest.get("schema_version") != QA_SCHEMA:
        raise ValueError("qa_manifest schema is unsupported")
    if qa_manifest.get("run_id") != run_id or qa_manifest.get("revision") != revision:
        raise ValueError("qa_manifest identity mismatch")
    qa_payload = dict(qa_manifest)
    qa_hash = qa_payload.pop("qa_sha256", None)
    if qa_hash != canonical_sha256(qa_payload):
        raise ValueError("qa_manifest hash mismatch")
    if qa_manifest.get("publication_eligible") is not False or any(qa_manifest.get("services", {}).get(name) != "UNVERIFIED" for name in ("s3", "cloudfront", "agentcore")):
        raise ValueError("local QA cannot assert cloud publication")
    rows = []
    for name, body in sorted(artifacts.items()):
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in {".", ".."}:
            raise ValueError("artifact name must be a safe basename")
        if not isinstance(body, bytes):
            raise ValueError("artifact bodies must be bytes")
        rows.append({"name": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    release: dict[str, Any] = {
        "schema_version": LOCAL_RELEASE_SCHEMA,
        "run_id": run_id,
        "revision": revision,
        "immutable": True,
        "publication_status": "LOCAL_VALIDATION",
        "qa_sha256": qa_manifest.get("qa_sha256"),
        "objects": rows,
        "services": {
            "s3": "UNVERIFIED",
            "cloudfront": "UNVERIFIED",
            "agentcore": "UNVERIFIED",
            "omni": "NOT_AVAILABLE",
        },
    }
    release["release_sha256"] = canonical_sha256(release)
    return release


__all__ = [
    "LOCAL_RELEASE_SCHEMA",
    "QA_SCHEMA",
    "build_local_release_manifest",
    "build_qa_manifest",
]
