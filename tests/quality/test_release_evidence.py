from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tools.quality import release_evidence


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def _fixture(fixture_id: str = "fixture-one", payload: dict[str, Any] | None = None) -> dict[str, Any]:
    body = payload or {"schema": "example/v1", "value": "合同"}
    return {
        "fixture_schema": release_evidence.FIXTURE_SCHEMA,
        "fixture_id": fixture_id,
        "revision": 1,
        "classification": "synthetic_contract",
        "derived_from_real_media": False,
        "gold_equivalent": False,
        "purpose": "Exercise a contract without claiming real-media gold.",
        "provenance": {
            "authoring_method": "hand_authored_boundary_fixture",
            "source_kind": "self_contained_synthetic_payload",
            "source_ref": None,
            "source_sha256": release_evidence.canonical_sha256(body),
            "hash_scope": release_evidence.CANONICAL_HASH_SCOPE,
            "created_at": "2026-10-08",
            "limitations": ["Synthetic contract fixture; not real-media gold."],
        },
        "payload": body,
    }


def _required(path: str = "tests/fixtures/quality/fixture.json", fixture_id: str = "fixture-one") -> dict[str, Any]:
    return {"path": path, "fixture_id": fixture_id, "revision": 1}


def _manifest(root: Path, required: list[dict[str, Any]], aws: Any = None) -> None:
    _write_json(root / release_evidence.MANIFEST_PATH, {
        "schema_version": release_evidence.MANIFEST_SCHEMA,
        "required_fixtures": required,
        "aws_tactical_gateway": aws,
    })


def _valid_fixture_root(tmp_path: Path) -> Path:
    path = tmp_path / "tests/fixtures/quality/fixture.json"
    _write_json(path, _fixture())
    _manifest(tmp_path, [_required()])
    return tmp_path


def test_fixture_gate_is_nonempty_hash_checked_and_scoped_to_synthetic_contracts(tmp_path: Path) -> None:
    report = release_evidence.build_report(_valid_fixture_root(tmp_path))

    check = report["checks"]["fixture_provenance"]
    assert check["status"] == "PASS"
    assert check["fixture_count"] == 1
    assert check["required_fixture_count"] == 1
    assert check["scope"] == "synthetic_contract_fixture_provenance_only"
    assert any("does not certify real-media gold" in item for item in check["limitations"])
    assert report["status"] == "NOT_RUN"
    assert report["checks"]["aws_tactical_gateway"]["status"] == "NOT_RUN"


def test_empty_fixture_directory_never_passes(tmp_path: Path) -> None:
    _manifest(tmp_path, [_required()])

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert report["checks"]["fixture_provenance"]["status"] == "FAIL"
    assert any("contains no JSON fixtures" in item for item in report["errors"])


def test_invalid_extra_fixture_is_checked_even_when_not_required(tmp_path: Path) -> None:
    _valid_fixture_root(tmp_path)
    broken = tmp_path / "tests/fixtures/quality/broken.json"
    broken.write_text("{broken", encoding="utf-8")

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert any("broken.json is unreadable JSON" in item for item in report["errors"])


def test_required_fixture_manifest_detects_a_missing_expected_contract(tmp_path: Path) -> None:
    _valid_fixture_root(tmp_path)
    required = [
        _required(),
        _required(
            "tests/fixtures/quality/commentary_plan_contract_v1.json",
            "commentary-plan-claimgate-v1",
        ),
    ]
    _manifest(tmp_path, required)

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert any("required fixture is missing" in item for item in report["errors"])


def test_fixture_payload_hash_mismatch_fails(tmp_path: Path) -> None:
    fixture = _fixture()
    fixture["provenance"]["source_sha256"] = "0" * 64
    _write_json(tmp_path / "tests/fixtures/quality/fixture.json", fixture)
    _manifest(tmp_path, [_required()])

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert any("does not match canonical payload" in item for item in report["errors"])


def test_optional_oracle_independence_must_be_nonempty(tmp_path: Path) -> None:
    fixture = _fixture()
    fixture["provenance"]["oracle_independence"] = ""
    _write_json(tmp_path / "tests/fixtures/quality/fixture.json", fixture)
    _manifest(tmp_path, [_required()])

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert any("oracle_independence must be a non-empty string" in item for item in report["errors"])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("classification", "gold"),
        ("derived_from_real_media", True),
        ("gold_equivalent", True),
    ],
)
def test_synthetic_fixture_cannot_claim_gold(tmp_path: Path, field: str, value: Any) -> None:
    fixture = _fixture()
    fixture[field] = value
    _write_json(tmp_path / "tests/fixtures/quality/fixture.json", fixture)
    _manifest(tmp_path, [_required()])

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert report["checks"]["fixture_provenance"]["status"] == "FAIL"


def test_self_reported_pass_and_arn_are_not_aws_proof(tmp_path: Path) -> None:
    _valid_fixture_root(tmp_path)
    _manifest(tmp_path, [_required()], {
        "status": "PASS",
        "gateway_arn": "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/fake",
        "cloudwatch_url": "https://console.aws.amazon.com/cloudwatch/home",
    })

    report = release_evidence.build_report(tmp_path)

    check = report["checks"]["aws_tactical_gateway"]
    assert report["status"] == "FAIL"
    assert check["status"] == "FAIL"
    assert any("missing fields" in item or "unknown fields" in item for item in check["errors"])


def _aws_evidence(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        "region": "us-east-1",
        "run_id": receipt["run_id"],
        "revision": receipt["revision"],
        "gateway_arn": receipt["gateway_arn"],
        "runtime_arn": receipt["runtime_arn"],
        "tool_name": receipt["tool_name"],
        "invocation_id": receipt["invocation_id"],
        "request_sha256": receipt["request_sha256"],
        "response_sha256": receipt["response_sha256"],
        "cloudwatch": {
            "log_group": "/aws/bedrock-agentcore/runtimes/rt-123",
            "log_stream": "runtime/2026/10/08/stream-1",
            "event_id": "event-123",
            "start_time_ms": 1_000,
            "end_time_ms": 2_000,
            "event_sha256": release_evidence.canonical_sha256(receipt),
        },
    }


def _receipt(run_id: str = "run-123") -> dict[str, Any]:
    return {
        "schema_version": release_evidence.AWS_RECEIPT_SCHEMA,
        "event_type": "agentcore_gateway_tactical_invocation",
        "service": "bedrock-agentcore",
        "outcome": "SUCCESS",
        "region": "us-east-1",
        "run_id": run_id,
        "revision": "rev-1",
        "gateway_arn": "arn:aws:bedrock-agentcore:us-east-1:123456789012:gateway/gw-123",
        "runtime_arn": "arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/rt-123",
        "tool_name": "get_tactical_state",
        "invocation_id": "invoke-123",
        "request_sha256": "a" * 64,
        "response_sha256": "b" * 64,
    }


class _FakeLogsClient:
    def __init__(self, events: list[dict[str, Any]]) -> None:
        self.events = events
        self.calls: list[dict[str, Any]] = []

    def filter_log_events(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return {"events": self.events}


class _ClientMeta:
    def __init__(self, endpoint_url: str) -> None:
        self.endpoint_url = endpoint_url


def test_formal_client_rejects_localstack_or_custom_endpoint() -> None:
    client = _FakeLogsClient([])
    client.meta = _ClientMeta("http://localhost:4566")

    with pytest.raises(release_evidence.EvidenceFormatError, match="official regional AWS"):
        release_evidence._assert_official_logs_client(client, "us-east-1")


def _event(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        "eventId": "event-123",
        "logStreamName": "runtime/2026/10/08/stream-1",
        "timestamp": 1_500,
        "message": json.dumps(receipt, ensure_ascii=False, sort_keys=True),
    }


def test_injected_read_only_port_verifies_correlated_cloudwatch_receipt() -> None:
    receipt = _receipt()
    evidence = _aws_evidence(receipt)
    client = _FakeLogsClient([_event(receipt)])

    result = release_evidence.verify_aws_evidence(evidence, client)

    assert result["status"] == "PASS"
    assert result["run_id"] == "run-123"
    assert client.calls == [{
        "logGroupName": "/aws/bedrock-agentcore/runtimes/rt-123",
        "startTime": 1_000,
        "endTime": 2_000,
        "filterPattern": '"invoke-123" "run-123"',
        "limit": 100,
    }]


def test_cloudwatch_receipt_run_mismatch_fails_even_with_matching_hash() -> None:
    manifest_receipt = _receipt("run-123")
    live_receipt = _receipt("run-other")
    evidence = _aws_evidence(manifest_receipt)
    evidence["cloudwatch"]["event_sha256"] = release_evidence.canonical_sha256(live_receipt)

    with pytest.raises(release_evidence.EvidenceFormatError, match="run_id mismatch"):
        release_evidence.verify_aws_evidence(
            evidence, _FakeLogsClient([_event(live_receipt)])
        )


def test_cloudwatch_receipt_hash_mismatch_fails() -> None:
    receipt = _receipt()
    evidence = _aws_evidence(receipt)
    evidence["cloudwatch"]["event_sha256"] = "0" * 64

    with pytest.raises(release_evidence.EvidenceFormatError, match="canonical SHA-256 mismatch"):
        release_evidence.verify_aws_evidence(evidence, _FakeLogsClient([_event(receipt)]))


def test_cloudwatch_console_url_cannot_replace_log_group(tmp_path: Path) -> None:
    _valid_fixture_root(tmp_path)
    receipt = _receipt()
    evidence = _aws_evidence(receipt)
    evidence["cloudwatch"]["log_group"] = "https://console.aws.amazon.com/cloudwatch/home"
    _manifest(tmp_path, [_required()], evidence)

    report = release_evidence.build_report(tmp_path)

    assert report["status"] == "FAIL"
    assert any("log group name, not a URL" in item for item in report["errors"])


def test_cli_returns_zero_for_not_run_and_one_for_integrity_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _valid_fixture_root(tmp_path)
    output = tmp_path / "report.json"

    assert release_evidence.main(["--root", str(tmp_path), "--output", str(output)]) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "NOT_RUN"
    assert json.loads(capsys.readouterr().out)["checks"]["aws_tactical_gateway"] == "NOT_RUN"

    fixture_path = tmp_path / "tests/fixtures/quality/fixture.json"
    fixture_path.write_text("not-json", encoding="utf-8")
    assert release_evidence.main(["--root", str(tmp_path), "--output", str(output)]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["status"] == "FAIL"


def test_unknown_check_status_fails_closed() -> None:
    assert release_evidence._overall_status({"fixture": {"status": "UNKNOWN"}}) == "FAIL"
    assert release_evidence._overall_status({"fixture": {}}) == "FAIL"
