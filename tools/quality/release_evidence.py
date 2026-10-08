"""Fail-closed release evidence checks for contract fixtures and AWS proof.

The CLI deliberately treats ``NOT_RUN`` as a successful command execution.
Callers must reduce the JSON ``status`` with the other quality phases; an exit
code of zero alone is never release approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Protocol, Sequence


ROOT = Path(__file__).resolve().parents[2]
REPORT_SCHEMA = "quality.release-evidence-report/v1"
MANIFEST_SCHEMA = "quality.release-evidence-manifest/v1"
FIXTURE_SCHEMA = "quality.contract-fixture/v1"
AWS_RECEIPT_SCHEMA = "quality.aws-tactical-gateway-receipt/v1"
MANIFEST_PATH = Path("quality/release_evidence.json")
FIXTURE_DIRECTORY = Path("tests/fixtures/quality")
CANONICAL_HASH_SCOPE = (
    "payload canonical JSON encoded as UTF-8 with sorted keys and compact separators"
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ARN_RE = re.compile(
    r"^arn:(?P<partition>aws(?:-us-gov|-cn)?):bedrock-agentcore:"
    r"(?P<region>[a-z0-9-]+):(?P<account>[0-9]{12}):(?P<resource>[^\s]+)$"
)
TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,255}$")
TACTICAL_TOOLS = {
    "get_pressure_timeline",
    "get_route_slice",
    "get_space_field",
    "get_tactical_state",
    "render_tactical_board",
}
AWS_UNAVAILABLE_CODES = {
    "AccessDenied",
    "AccessDeniedException",
    "ExpiredToken",
    "ExpiredTokenException",
    "InvalidClientTokenId",
    "NoCredentialsError",
    "PartialCredentialsError",
    "ResourceNotFoundException",
    "UnrecognizedClientException",
}


def _official_logs_endpoint(region: str) -> str:
    return f"https://logs.{region}.amazonaws.com"


class CloudWatchLogsPort(Protocol):
    """Minimal read-only port used by the live verifier and offline tests."""

    def filter_log_events(self, **kwargs: Any) -> Mapping[str, Any]:
        """Return one CloudWatch Logs ``FilterLogEvents`` page."""


class EvidenceFormatError(ValueError):
    """Evidence exists but violates its integrity contract."""


class EvidenceUnavailable(RuntimeError):
    """Evidence was not run or cannot be read with current AWS credentials."""


def canonical_sha256(value: Any) -> str:
    """Hash canonical JSON exactly as required by the fixture contract."""

    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise EvidenceFormatError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def _reject_non_finite(value: str) -> None:
    raise EvidenceFormatError(f"non-finite JSON number: {value}")


def _read_json(path: Path) -> Any:
    try:
        return json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except EvidenceFormatError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise EvidenceFormatError(f"{path.as_posix()} is unreadable JSON: {exc}") from exc


def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise EvidenceFormatError(f"{where} must be an object")
    return value


def _required_string(value: Mapping[str, Any], key: str, where: str) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item.strip():
        raise EvidenceFormatError(f"{where}.{key} must be a non-empty string")
    return item.strip()


def _required_int(value: Mapping[str, Any], key: str, where: str) -> int:
    item = value.get(key)
    if isinstance(item, bool) or not isinstance(item, int):
        raise EvidenceFormatError(f"{where}.{key} must be an integer")
    return item


def _exact_keys(
    value: Mapping[str, Any], required: set[str], optional: set[str], where: str
) -> None:
    missing = sorted(required - set(value))
    unknown = sorted(set(value) - required - optional)
    if missing:
        raise EvidenceFormatError(f"{where} missing fields: {', '.join(missing)}")
    if unknown:
        raise EvidenceFormatError(f"{where} has unknown fields: {', '.join(unknown)}")


def _valid_created_at(value: Any, where: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise EvidenceFormatError(f"{where}.created_at must be an ISO-8601 string")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise EvidenceFormatError(f"{where}.created_at is not ISO-8601") from exc


def _validate_limitations(value: Any, where: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise EvidenceFormatError(f"{where}.limitations must be a non-empty list")
    if any(not isinstance(item, str) or not item.strip() for item in value):
        raise EvidenceFormatError(f"{where}.limitations must contain non-empty strings")
    return [item.strip() for item in value]


def _validate_provenance(value: Any, payload: Mapping[str, Any], where: str) -> str:
    provenance = _mapping(value, where)
    required = {
        "authoring_method",
        "source_kind",
        "source_ref",
        "source_sha256",
        "hash_scope",
        "created_at",
        "limitations",
    }
    _exact_keys(provenance, required, {"oracle_independence"}, where)
    _required_string(provenance, "authoring_method", where)
    _required_string(provenance, "source_kind", where)
    if provenance.get("source_ref") is not None:
        raise EvidenceFormatError(f"{where}.source_ref must be null for synthetic fixtures")
    source_hash = _required_string(provenance, "source_sha256", where)
    if not SHA256_RE.fullmatch(source_hash):
        raise EvidenceFormatError(f"{where}.source_sha256 must be lowercase SHA-256")
    if provenance.get("hash_scope") != CANONICAL_HASH_SCOPE:
        raise EvidenceFormatError(f"{where}.hash_scope does not name the canonical payload")
    _valid_created_at(provenance.get("created_at"), where)
    if "oracle_independence" in provenance:
        _required_string(provenance, "oracle_independence", where)
    _validate_limitations(provenance.get("limitations"), where)
    if source_hash != canonical_sha256(payload):
        raise EvidenceFormatError(f"{where}.source_sha256 does not match canonical payload")
    return source_hash


def _validate_fixture(path: Path, root: Path) -> dict[str, Any]:
    value = _mapping(_read_json(path), path.as_posix())
    required = {
        "fixture_schema",
        "fixture_id",
        "revision",
        "classification",
        "derived_from_real_media",
        "gold_equivalent",
        "provenance",
        "payload",
    }
    _exact_keys(value, required, {"purpose"}, path.as_posix())
    if value.get("fixture_schema") != FIXTURE_SCHEMA:
        raise EvidenceFormatError(f"{path.as_posix()} has unsupported fixture_schema")
    fixture_id = _required_string(value, "fixture_id", path.as_posix())
    revision = _required_int(value, "revision", path.as_posix())
    if revision < 1:
        raise EvidenceFormatError(f"{path.as_posix()}.revision must be positive")
    if value.get("classification") != "synthetic_contract":
        raise EvidenceFormatError(f"{path.as_posix()}.classification must be synthetic_contract")
    if value.get("derived_from_real_media") is not False:
        raise EvidenceFormatError(f"{path.as_posix()}.derived_from_real_media must be false")
    if value.get("gold_equivalent") is not False:
        raise EvidenceFormatError(f"{path.as_posix()}.gold_equivalent must be false")
    payload = _mapping(value.get("payload"), f"{path.as_posix()}.payload")
    if not payload:
        raise EvidenceFormatError(f"{path.as_posix()}.payload must not be empty")
    source_hash = _validate_provenance(
        value.get("provenance"), payload, f"{path.as_posix()}.provenance"
    )
    return {
        "path": path.relative_to(root).as_posix(),
        "fixture_id": fixture_id,
        "revision": revision,
        "classification": "synthetic_contract",
        "payload_sha256": source_hash,
    }


def _manifest_path(value: Any, where: str) -> str:
    if not isinstance(value, str) or "\\" in value:
        raise EvidenceFormatError(f"{where}.path must use a repository-relative POSIX path")
    pure = PurePosixPath(value)
    if pure.is_absolute() or ".." in pure.parts:
        raise EvidenceFormatError(f"{where}.path must stay within the repository")
    if len(pure.parts) != 4 or pure.parts[:3] != ("tests", "fixtures", "quality"):
        raise EvidenceFormatError(f"{where}.path must be directly under tests/fixtures/quality")
    if pure.suffix != ".json":
        raise EvidenceFormatError(f"{where}.path must name a JSON fixture")
    return pure.as_posix()


def _required_fixture_specs(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw = manifest.get("required_fixtures")
    if not isinstance(raw, list) or not raw:
        raise EvidenceFormatError("manifest.required_fixtures must be a non-empty list")
    specs: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        where = f"manifest.required_fixtures[{index}]"
        spec = _mapping(item, where)
        _exact_keys(spec, {"path", "fixture_id", "revision"}, set(), where)
        revision = _required_int(spec, "revision", where)
        if revision < 1:
            raise EvidenceFormatError(f"{where}.revision must be positive")
        specs.append({
            "path": _manifest_path(spec.get("path"), where),
            "fixture_id": _required_string(spec, "fixture_id", where),
            "revision": revision,
        })
    paths = [item["path"] for item in specs]
    ids = [item["fixture_id"] for item in specs]
    if len(paths) != len(set(paths)) or len(ids) != len(set(ids)):
        raise EvidenceFormatError("manifest required fixture paths and IDs must be unique")
    return specs


def _fixture_completeness_errors(
    records: list[dict[str, Any]], specs: list[dict[str, Any]]
) -> list[str]:
    by_path = {item["path"]: item for item in records}
    errors: list[str] = []
    for spec in specs:
        actual = by_path.get(spec["path"])
        if actual is None:
            errors.append(f"required fixture is missing: {spec['path']}")
        elif actual["fixture_id"] != spec["fixture_id"]:
            errors.append(f"required fixture ID mismatch: {spec['path']}")
        elif actual["revision"] != spec["revision"]:
            errors.append(f"required fixture revision mismatch: {spec['path']}")
    return errors


def _base_fixture_result() -> dict[str, Any]:
    return {
        "status": "FAIL",
        "scope": "synthetic_contract_fixture_provenance_only",
        "fixture_directory": FIXTURE_DIRECTORY.as_posix(),
        "fixture_count": 0,
        "required_fixture_count": 0,
        "fixtures": [],
        "errors": [],
        "limitations": [
            "PASS certifies synthetic contract fixture envelopes only; it does not certify real-media gold.",
            "Real-gold integration skips remain an independent release blocker.",
        ],
    }


def check_fixture_provenance(
    root: Path, manifest: Mapping[str, Any] | None, manifest_error: str | None = None
) -> dict[str, Any]:
    """Validate every fixture and every required path/ID from the manifest."""

    result = _base_fixture_result()
    directory = root / FIXTURE_DIRECTORY
    files = sorted(directory.glob("*.json")) if directory.is_dir() else []
    if not files:
        result["errors"].append("tests/fixtures/quality contains no JSON fixtures")
    seen_ids: set[str] = set()
    for path in files:
        try:
            record = _validate_fixture(path, root)
            if record["fixture_id"] in seen_ids:
                raise EvidenceFormatError(f"duplicate fixture_id: {record['fixture_id']}")
            seen_ids.add(record["fixture_id"])
            result["fixtures"].append(record)
        except (EvidenceFormatError, ValueError) as exc:
            result["errors"].append(str(exc))
    result["fixture_count"] = len(files)
    if manifest_error:
        result["errors"].append(manifest_error)
    elif manifest is None:
        result["errors"].append("quality/release_evidence.json is required for fixture completeness")
    else:
        try:
            specs = _required_fixture_specs(manifest)
            result["required_fixture_count"] = len(specs)
            result["errors"].extend(_fixture_completeness_errors(result["fixtures"], specs))
        except EvidenceFormatError as exc:
            result["errors"].append(str(exc))
    result["status"] = "PASS" if not result["errors"] else "FAIL"
    return result


def _load_manifest(root: Path) -> tuple[Mapping[str, Any] | None, str | None, str | None]:
    path = root / MANIFEST_PATH
    if not path.is_file():
        return None, None, None
    try:
        value = _mapping(_read_json(path), MANIFEST_PATH.as_posix())
        _exact_keys(
            value,
            {"schema_version", "required_fixtures"},
            {"aws_tactical_gateway"},
            "manifest",
        )
        if value.get("schema_version") != MANIFEST_SCHEMA:
            raise EvidenceFormatError("manifest has unsupported schema_version")
        raw_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        return value, raw_hash, None
    except (EvidenceFormatError, OSError) as exc:
        return None, None, str(exc)


def _valid_sha(value: Mapping[str, Any], key: str, where: str) -> str:
    item = _required_string(value, key, where)
    if not SHA256_RE.fullmatch(item):
        raise EvidenceFormatError(f"{where}.{key} must be lowercase SHA-256")
    return item


def _valid_token(value: Mapping[str, Any], key: str, where: str) -> str:
    item = _required_string(value, key, where)
    if not TOKEN_RE.fullmatch(item):
        raise EvidenceFormatError(f"{where}.{key} contains unsupported characters")
    return item


def _valid_agentcore_arn(value: Any, kind: str, region: str) -> tuple[str, str]:
    if not isinstance(value, str):
        raise EvidenceFormatError(f"aws_tactical_gateway.{kind}_arn must be a string")
    match = ARN_RE.fullmatch(value)
    if match is None or kind not in match.group("resource").lower():
        raise EvidenceFormatError(f"aws_tactical_gateway.{kind}_arn is not an AgentCore {kind} ARN")
    if match.group("region") != region:
        raise EvidenceFormatError(f"aws_tactical_gateway.{kind}_arn region mismatch")
    return value, match.group("account")


def _validate_cloudwatch(value: Any) -> dict[str, Any]:
    where = "aws_tactical_gateway.cloudwatch"
    cloudwatch = _mapping(value, where)
    required = {
        "log_group",
        "log_stream",
        "event_id",
        "start_time_ms",
        "end_time_ms",
        "event_sha256",
    }
    _exact_keys(cloudwatch, required, set(), where)
    log_group = _required_string(cloudwatch, "log_group", where)
    if "://" in log_group or not log_group.startswith("/aws/bedrock-agentcore/"):
        raise EvidenceFormatError(f"{where}.log_group must be an AgentCore log group name, not a URL")
    start = _required_int(cloudwatch, "start_time_ms", where)
    end = _required_int(cloudwatch, "end_time_ms", where)
    if start < 0 or end <= start or end - start > 21_600_000:
        raise EvidenceFormatError(f"{where} time window must be positive and no longer than six hours")
    return {
        "log_group": log_group,
        "log_stream": _required_string(cloudwatch, "log_stream", where),
        "event_id": _required_string(cloudwatch, "event_id", where),
        "start_time_ms": start,
        "end_time_ms": end,
        "event_sha256": _valid_sha(cloudwatch, "event_sha256", where),
    }


def _validate_aws_evidence(value: Any) -> dict[str, Any]:
    where = "aws_tactical_gateway"
    evidence = _mapping(value, where)
    required = {
        "region",
        "run_id",
        "revision",
        "gateway_arn",
        "runtime_arn",
        "tool_name",
        "invocation_id",
        "request_sha256",
        "response_sha256",
        "cloudwatch",
    }
    _exact_keys(evidence, required, set(), where)
    region = _required_string(evidence, "region", where)
    if region != "us-east-1":
        raise EvidenceFormatError("aws_tactical_gateway.region must be us-east-1")
    gateway_arn, gateway_account = _valid_agentcore_arn(evidence.get("gateway_arn"), "gateway", region)
    runtime_arn, runtime_account = _valid_agentcore_arn(evidence.get("runtime_arn"), "runtime", region)
    if gateway_account != runtime_account:
        raise EvidenceFormatError("aws_tactical_gateway ARN account mismatch")
    tool_name = _required_string(evidence, "tool_name", where)
    if tool_name not in TACTICAL_TOOLS:
        raise EvidenceFormatError("aws_tactical_gateway.tool_name is not a tactical tool")
    return {
        "region": region,
        "run_id": _valid_token(evidence, "run_id", where),
        "revision": _valid_token(evidence, "revision", where),
        "gateway_arn": gateway_arn,
        "runtime_arn": runtime_arn,
        "tool_name": tool_name,
        "invocation_id": _valid_token(evidence, "invocation_id", where),
        "request_sha256": _valid_sha(evidence, "request_sha256", where),
        "response_sha256": _valid_sha(evidence, "response_sha256", where),
        "cloudwatch": _validate_cloudwatch(evidence.get("cloudwatch")),
    }


def _create_cloudwatch_logs_client(region: str) -> CloudWatchLogsPort:
    try:
        import boto3
    except ImportError as exc:
        raise EvidenceUnavailable("boto3 is unavailable; live CloudWatch verification was not run") from exc
    try:
        session = boto3.Session(region_name=region)
        if session.get_credentials() is None:
            raise EvidenceUnavailable("AWS credentials are unavailable; live CloudWatch verification was not run")
        client = session.client(
            "logs",
            region_name=region,
            endpoint_url=_official_logs_endpoint(region),
        )
        _assert_official_logs_client(client, region)
        return client
    except EvidenceUnavailable:
        raise
    except EvidenceFormatError:
        raise
    except Exception as exc:
        raise EvidenceUnavailable("AWS credentials could not be resolved; live CloudWatch verification was not run") from exc


def _assert_official_logs_client(client: Any, region: str) -> None:
    meta = getattr(client, "meta", None)
    endpoint = getattr(meta, "endpoint_url", None)
    if not isinstance(endpoint, str) or endpoint.rstrip("/") != _official_logs_endpoint(region):
        raise EvidenceFormatError("CloudWatch client endpoint is not the official regional AWS Logs endpoint")


def _query_cloudwatch(evidence: Mapping[str, Any], client: CloudWatchLogsPort) -> list[Mapping[str, Any]]:
    cloudwatch = _mapping(evidence["cloudwatch"], "aws_tactical_gateway.cloudwatch")
    kwargs: dict[str, Any] = {
        "logGroupName": cloudwatch["log_group"],
        "startTime": cloudwatch["start_time_ms"],
        "endTime": cloudwatch["end_time_ms"],
        "filterPattern": f'"{evidence["invocation_id"]}" "{evidence["run_id"]}"',
        "limit": 100,
    }
    events: list[Mapping[str, Any]] = []
    previous_token: str | None = None
    for _ in range(20):
        page = _mapping(client.filter_log_events(**kwargs), "CloudWatch response")
        raw_events = page.get("events", [])
        if not isinstance(raw_events, list):
            raise EvidenceFormatError("CloudWatch response.events must be a list")
        events.extend(_mapping(item, "CloudWatch event") for item in raw_events)
        token = page.get("nextToken")
        if not isinstance(token, str) or not token or token == previous_token:
            return events
        previous_token = token
        kwargs["nextToken"] = token
    raise EvidenceFormatError("CloudWatch pagination exceeded the 20-page evidence bound")


def _matching_cloudwatch_event(
    events: list[Mapping[str, Any]], cloudwatch: Mapping[str, Any]
) -> Mapping[str, Any]:
    if not events:
        raise EvidenceUnavailable("no matching live CloudWatch invocation event was found")
    matches = [item for item in events if item.get("eventId") == cloudwatch["event_id"]]
    if len(matches) != 1:
        raise EvidenceFormatError("CloudWatch event_id did not resolve to exactly one event")
    event = matches[0]
    if event.get("logStreamName") != cloudwatch["log_stream"]:
        raise EvidenceFormatError("CloudWatch log stream mismatch")
    timestamp = event.get("timestamp")
    if isinstance(timestamp, bool) or not isinstance(timestamp, int):
        raise EvidenceFormatError("CloudWatch event timestamp must be an integer")
    if not cloudwatch["start_time_ms"] <= timestamp <= cloudwatch["end_time_ms"]:
        raise EvidenceFormatError("CloudWatch event timestamp is outside the manifest window")
    return event


def _receipt_from_event(event: Mapping[str, Any]) -> Mapping[str, Any]:
    message = event.get("message")
    if not isinstance(message, str) or not message.strip():
        raise EvidenceFormatError("CloudWatch event message must contain a JSON receipt")
    try:
        value = json.loads(
            message,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_non_finite,
        )
    except EvidenceFormatError:
        raise
    except json.JSONDecodeError as exc:
        raise EvidenceFormatError("CloudWatch event message is not JSON") from exc
    return _mapping(value, "CloudWatch receipt")


def _validate_live_receipt(receipt: Mapping[str, Any], evidence: Mapping[str, Any]) -> None:
    fixed = {
        "schema_version": AWS_RECEIPT_SCHEMA,
        "event_type": "agentcore_gateway_tactical_invocation",
        "service": "bedrock-agentcore",
        "outcome": "SUCCESS",
    }
    for key, expected in fixed.items():
        if receipt.get(key) != expected:
            raise EvidenceFormatError(f"CloudWatch receipt {key} mismatch")
    correlated = (
        "region",
        "run_id",
        "revision",
        "gateway_arn",
        "runtime_arn",
        "tool_name",
        "invocation_id",
        "request_sha256",
        "response_sha256",
    )
    for key in correlated:
        if receipt.get(key) != evidence[key]:
            raise EvidenceFormatError(f"CloudWatch receipt {key} mismatch")


def verify_aws_evidence(value: Any, logs_client: CloudWatchLogsPort) -> dict[str, Any]:
    """Verify one receipt via a read-only Logs client; injectable for unit tests."""

    evidence = _validate_aws_evidence(value)
    cloudwatch = evidence["cloudwatch"]
    event = _matching_cloudwatch_event(_query_cloudwatch(evidence, logs_client), cloudwatch)
    receipt = _receipt_from_event(event)
    if canonical_sha256(receipt) != cloudwatch["event_sha256"]:
        raise EvidenceFormatError("CloudWatch receipt canonical SHA-256 mismatch")
    _validate_live_receipt(receipt, evidence)
    return {
        "status": "PASS",
        "verification": "live CloudWatch Logs filter_log_events receipt correlation",
        "region": evidence["region"],
        "run_id": evidence["run_id"],
        "revision": evidence["revision"],
        "tool_name": evidence["tool_name"],
        "gateway_arn": evidence["gateway_arn"],
        "runtime_arn": evidence["runtime_arn"],
        "invocation_id": evidence["invocation_id"],
        "request_sha256": evidence["request_sha256"],
        "response_sha256": evidence["response_sha256"],
        "cloudwatch": {
            "log_group": cloudwatch["log_group"],
            "log_stream": cloudwatch["log_stream"],
            "event_id": cloudwatch["event_id"],
            "event_sha256": cloudwatch["event_sha256"],
            "timestamp_ms": event["timestamp"],
        },
        "errors": [],
        "limitations": [
            "This receipt does not attest the deployed code_sha; code-version proof remains separate."
        ],
    }


def _aws_error_code(exc: Exception) -> str | None:
    response = getattr(exc, "response", None)
    if not isinstance(response, Mapping):
        return None
    error = response.get("Error")
    return error.get("Code") if isinstance(error, Mapping) and isinstance(error.get("Code"), str) else None


def _aws_unavailable(exc: Exception) -> bool:
    names = {
        "BotoCoreError",
        "ConnectTimeoutError",
        "CredentialRetrievalError",
        "EndpointConnectionError",
        "NoCredentialsError",
        "PartialCredentialsError",
        "ProfileNotFound",
        "ReadTimeoutError",
    }
    return type(exc).__name__ in names or _aws_error_code(exc) in AWS_UNAVAILABLE_CODES


def _base_aws_result() -> dict[str, Any]:
    return {
        "status": "NOT_RUN",
        "scope": "agentcore_tactical_gateway_live_invocation",
        "manifest": MANIFEST_PATH.as_posix(),
        "verification": "CloudWatch Logs filter_log_events (read only)",
        "errors": [],
        "limitations": [],
    }


def check_aws_tactical_gateway(
    manifest: Mapping[str, Any] | None, manifest_error: str | None = None
) -> dict[str, Any]:
    """Require live CloudWatch correlation; local manifest assertions never pass."""

    result = _base_aws_result()
    if manifest_error:
        result["status"] = "FAIL"
        result["errors"].append(manifest_error)
        return result
    if manifest is None:
        result["limitations"].append("release evidence manifest is absent; AWS proof was not run")
        return result
    raw = manifest.get("aws_tactical_gateway")
    if raw is None:
        result["limitations"].append("AWS tactical Gateway receipt is not recorded; live verification was not run")
        return result
    try:
        evidence = _validate_aws_evidence(raw)
        client = _create_cloudwatch_logs_client(evidence["region"])
        return verify_aws_evidence(evidence, client)
    except EvidenceUnavailable as exc:
        result["limitations"].append(str(exc))
    except EvidenceFormatError as exc:
        result["status"] = "FAIL"
        result["errors"].append(str(exc))
    except Exception as exc:
        if _aws_unavailable(exc):
            result["limitations"].append(
                "AWS credentials or CloudWatch endpoint are unavailable; live verification was not run"
            )
        else:
            result["status"] = "FAIL"
            result["errors"].append(f"live CloudWatch verification failed: {type(exc).__name__}")
    return result


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _overall_status(checks: Mapping[str, Mapping[str, Any]]) -> str:
    statuses = [item.get("status") for item in checks.values()]
    if any(status not in {"PASS", "FAIL", "NOT_RUN"} for status in statuses):
        return "FAIL"
    if "FAIL" in statuses:
        return "FAIL"
    return "PASS" if statuses and all(item == "PASS" for item in statuses) else "NOT_RUN"


def build_report(root: Path) -> dict[str, Any]:
    """Build a report without writing it."""

    resolved_root = root.resolve()
    manifest, manifest_hash, manifest_error = _load_manifest(resolved_root)
    checks = {
        "fixture_provenance": check_fixture_provenance(
            resolved_root, manifest, manifest_error
        ),
        "aws_tactical_gateway": check_aws_tactical_gateway(manifest, manifest_error),
    }
    errors = [
        f"{name}: {message}"
        for name, check in checks.items()
        for message in check.get("errors", [])
    ]
    limitations = [
        f"{name}: {message}"
        for name, check in checks.items()
        for message in check.get("limitations", [])
    ]
    return {
        "schema_version": REPORT_SCHEMA,
        "status": _overall_status(checks),
        "manifest": MANIFEST_PATH.as_posix(),
        "manifest_sha256": manifest_hash,
        "checks": checks,
        "errors": _unique(errors),
        "limitations": _unique(limitations),
    }


def _output_path(root: Path, output: Path) -> Path:
    return output if output.is_absolute() else root / output


def _write_json(path: Path, value: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run(root: Path, output: Path) -> dict[str, Any]:
    """Build and persist the release evidence report."""

    resolved_root = root.resolve()
    report = build_report(resolved_root)
    _write_json(_output_path(resolved_root, output), report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("artifacts/quality/release-evidence.json"),
    )
    args = parser.parse_args(argv)
    try:
        report = run(args.root, args.output)
        target = _output_path(args.root.resolve(), args.output)
    except (OSError, ValueError) as exc:
        print(json.dumps({"schema_version": REPORT_SCHEMA, "status": "FAIL", "error": str(exc)}))
        return 1
    print(json.dumps({
        "schema_version": report["schema_version"],
        "status": report["status"],
        "output": str(target),
        "checks": {name: item["status"] for name, item in report["checks"].items()},
        "errors": report["errors"],
        "limitations": report["limitations"],
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
