from __future__ import annotations

import copy

import pytest

from tests.broadcast_graphics.test_contracts import valid_spec
from tools.broadcast_graphics.contracts import canonical_sha256
from tools.broadcast_graphics.ledger import RenderLedgerError, build_render_ledger, validate_render_ledger
from tools.broadcast_graphics.quality import build_local_release_manifest, build_qa_manifest


def test_contract_pass_does_not_invent_visual_or_cloud_proof():
    spec = valid_spec()
    qa = build_qa_manifest(spec)
    assert qa["metadata_contract_status"] == "PASS"
    assert qa["render_status"] == "NOT_RUN"
    assert qa["publication_eligible"] is False
    assert all(check["status"] == "NOT_RUN" for check in qa["checks"][1:])
    assert qa["services"] == {"s3": "UNVERIFIED", "cloudfront": "UNVERIFIED", "agentcore": "UNVERIFIED", "omni": "NOT_AVAILABLE"}
    release = build_local_release_manifest(run_id="run-a", revision="rev-1", artifacts={"spec.json": b"actual artifact bytes"}, qa_manifest=qa)
    assert release["publication_status"] == "LOCAL_VALIDATION"
    assert release["qa_sha256"] == qa["qa_sha256"]


def test_real_layer_ledger_and_output_hash_bind_qa():
    spec = valid_spec()
    ledger = build_render_ledger(spec, rendered_layers=[{"layer_id": "caption-1", "kind": "caption"}], withheld_layers=[], output_sha256="9" * 64)
    validate_render_ledger(ledger, spec)
    qa = build_qa_manifest(spec, render_ledger=ledger)
    assert qa["render_status"] == "READY"
    assert qa["render_ledger_sha256"] == ledger["ledger_sha256"]
    altered = copy.deepcopy(ledger)
    altered["state_ref"]["source_frame_index"] = 999
    with pytest.raises(RenderLedgerError):
        build_qa_manifest(spec, render_ledger=altered)


def test_qa_cannot_assert_external_pass_without_inspectable_evidence():
    spec = valid_spec()
    with pytest.raises(ValueError, match="evidence"):
        build_qa_manifest(spec, visual_review={"status": "PASS", "evidence_refs": []})
    qa = build_qa_manifest(spec)
    altered = copy.deepcopy(qa)
    altered["services"]["s3"] = "PASS"
    with pytest.raises(ValueError, match="hash"):
        build_local_release_manifest(run_id="run-a", revision="rev-1", artifacts={"x": b"x"}, qa_manifest=altered)


def test_rehashed_local_qa_cannot_claim_cloud_publication():
    qa = build_qa_manifest(valid_spec())
    qa["services"]["cloudfront"] = "PASS"
    qa.pop("qa_sha256")
    qa["qa_sha256"] = canonical_sha256(qa)
    with pytest.raises(ValueError, match="cloud"):
        build_local_release_manifest(run_id="run-a", revision="rev-1", artifacts={"x": b"x"}, qa_manifest=qa)


def test_rehashed_ledger_cannot_exchange_or_drop_rendered_layers():
    spec = valid_spec()
    original = build_render_ledger(spec, rendered_layers=[{"layer_id": "caption-1", "kind": "caption"}], withheld_layers=[], output_sha256="9" * 64)
    for records in ([{"layer_id": "not-approved", "kind": "caption"}], []):
        changed = copy.deepcopy(original)
        changed["rendered_layers"] = records
        changed.pop("ledger_sha256")
        changed["ledger_sha256"] = canonical_sha256(changed)
        with pytest.raises(RenderLedgerError):
            validate_render_ledger(changed, spec)
