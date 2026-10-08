"""Pure input contracts shared by API and EventBridge handlers.

The API predates the run-bundle contract and only required ``job_id`` and an
S3 key.  The helpers below keep that call shape valid while carrying a small,
explicit provenance envelope through every asynchronous boundary.  They are
deliberately dependency-free so Lambda unit tests can load this module
directly.
"""
import hashlib
import json
import re
from typing import Any


JOB_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,80}")
RAW_KEY_PATTERN = re.compile(r"raw/([A-Za-z0-9_-]{1,80})\.mp4", re.IGNORECASE)
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}", re.IGNORECASE)
CODE_SHA_PATTERN = re.compile(r"[0-9a-f]{7,64}", re.IGNORECASE)
REVISION_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")


def canonical_input_key(job_id: str) -> str:
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValueError("job_id must match [A-Za-z0-9_-]{1,80}")
    return f"raw/{job_id}.mp4"


def validate_input_key(job_id: str, input_key: str | None) -> str:
    expected = canonical_input_key(job_id)
    if input_key is not None and input_key != expected:
        raise ValueError(f"input_key must equal {expected}")
    return expected


def job_id_from_raw_key(key: str) -> str | None:
    match = RAW_KEY_PATTERN.fullmatch(key) if isinstance(key, str) else None
    return match.group(1) if match else None


def _optional_string(value: Any, field: str, pattern: re.Pattern[str]) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError(f"{field} must be a hexadecimal hash")
    return value.lower()


def validate_sha256(value: Any, field: str = "sha256") -> str | None:
    """Validate an optional SHA-256 value without accepting an ETag."""

    return _optional_string(value, field, SHA256_PATTERN)


def validate_code_sha(value: Any) -> str | None:
    """Validate a commit SHA; short SHAs are accepted for readable manifests."""

    return _optional_string(value, "code_sha", CODE_SHA_PATTERN)


def validate_revision(value: Any, field: str = "revision") -> str:
    """Validate the immutable RunBundle revision carried by async jobs.

    ``r0001`` is the compatibility default for legacy submit/upload callers;
    callers creating a later bundle must pass its explicit revision.
    """

    if value is None or value == "":
        return "r0001"
    if isinstance(value, bool) or not isinstance(value, str) or not REVISION_PATTERN.fullmatch(value):
        raise ValueError(f"{field} must match [A-Za-z0-9_-]{{1,64}}")
    return value


def canonical_config_sha256(config: Any) -> str | None:
    """Hash JSON configuration deterministically, or return ``None``.

    Configuration is never forwarded to Step Functions.  Only this digest is
    carried, which keeps execution history small and avoids accidentally
    placing credentials or bulky settings in the job record.
    """

    if config is None:
        return None
    try:
        encoded = json.dumps(config, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("config must be JSON serializable") from exc
    return hashlib.sha256(encoded).hexdigest()


def run_context(
    *,
    job_id: str,
    run_id: Any = None,
    config_sha256: Any = None,
    config: Any = None,
    code_sha: Any = None,
    input_sha256: Any = None,
    revision: Any = None,
    expires_at: Any = None,
) -> dict[str, Any]:
    """Build the compatibility-preserving provenance envelope.

    ``run_id`` defaults to ``job_id`` so older callers and existing S3 paths
    remain valid.  Hash fields are nullable until the producer has the
    corresponding bytes; downstream stages preserve null rather than inventing
    a digest.
    """

    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValueError("job_id must match [A-Za-z0-9_-]{1,80}")
    resolved_run_id = run_id or job_id
    if not isinstance(resolved_run_id, str) or not JOB_ID_PATTERN.fullmatch(resolved_run_id):
        raise ValueError("run_id must match [A-Za-z0-9_-]{1,80}")
    digest = validate_sha256(config_sha256, "config_sha256")
    derived_digest = canonical_config_sha256(config)
    if digest and derived_digest and digest != derived_digest:
        raise ValueError("config_sha256 does not match canonical config")
    return {
        "job_id": job_id,
        "run_id": resolved_run_id,
        "revision": validate_revision(revision),
        "config_sha256": digest or derived_digest,
        "code_sha": validate_code_sha(code_sha),
        "input_sha256": validate_sha256(input_sha256, "input_sha256"),
        "expires_at": int(expires_at) if expires_at is not None else None,
    }


def context_from_payload(payload: dict[str, Any], *, job_id: str | None = None,
                         expires_at: Any = None) -> dict[str, Any]:
    """Parse a request/event payload while tolerating legacy missing fields."""

    resolved_job = job_id or payload.get("job_id")
    if not isinstance(resolved_job, str):
        raise ValueError("job_id required")
    return run_context(
        job_id=resolved_job,
        run_id=payload.get("run_id"),
        config_sha256=payload.get("config_sha256"),
        config=payload.get("config"),
        code_sha=payload.get("code_sha"),
        input_sha256=payload.get("input_sha256"),
        revision=payload.get("revision"),
        expires_at=payload.get("expires_at", expires_at),
    )
