"""Offline contracts for finalize's provenance and DynamoDB boundaries."""

from __future__ import annotations

import importlib
import math
import sys
from decimal import Decimal

import pytest


@pytest.fixture(scope="module")
def finalize(monkeypatch_module):
    monkeypatch_module.setenv("JOBS_TABLE", "offline-jobs")
    monkeypatch_module.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch_module.setenv("AWS_EC2_METADATA_DISABLED", "true")
    sys.path.insert(0, "aws/api-lambdas")
    try:
        return importlib.import_module("finalize")
    finally:
        sys.path.pop(0)


@pytest.fixture(scope="module")
def monkeypatch_module():
    from _pytest.monkeypatch import MonkeyPatch

    patch = MonkeyPatch()
    yield patch
    patch.undo()


def test_ddb_safe_converts_finite_float_and_rejects_non_finite(finalize):
    value = finalize._ddb_safe({"ratio": 1.25, "nested": [2.0, "ok"]})
    assert value == {"ratio": Decimal("1.25"), "nested": [Decimal("2.0"), "ok"]}
    with pytest.raises(ValueError, match="non-finite"):
        finalize._ddb_safe([math.nan])


def test_resolve_release_rejects_cross_run_prefix_before_s3_access(finalize):
    prefix, reason = finalize._resolve_release(
        "offline-bucket", "run-a", "r0001", "awsbatch/runs/run-b/r0001"
    )
    assert prefix is None
    assert "release_prefix" in reason


def test_maybe_switch_pointer_rejects_release_identity_mismatch(finalize, monkeypatch):
    monkeypatch.setattr(
        finalize,
        "_resolve_release",
        lambda *args, **kwargs: (
            "awsbatch/runs/run-a/r0001",
            {
                "claim_gate": {"state": "PASS"},
                "run_id": "run-b",
                "revision": "r0001",
                "artifact_prefix": "awsbatch/runs/run-a/r0001",
                "manifest_sha256": "a" * 64,
            },
        ),
    )
    result = finalize._maybe_switch_pointer("offline-bucket", "run-a", "r0001")
    assert result["pointer_switched"] is False
    assert "run_id" in result["reason"]
