"""Offline contract tests for immutable RunBundle and S3 pointer publication.

The in-memory S3 double verifies request shape and failure semantics only.  It
does not represent an AWS deployment, account call, or runtime proof.
"""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import json
import sys
import types
from datetime import datetime as DateTime, timezone as DateTimezone
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from publish import assemble  # noqa: E402
from publish import pointer  # noqa: E402


BUCKET = "offline-contract-bucket"
PREFIX = "awsbatch/runs/run-1/r0001"


def _json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _tuple(data: bytes, declared_sha: str | None = None) -> tuple[bytes, str]:
    return data, declared_sha or assemble.sha256_bytes(data)


def make_bundle(*, claim_status: str = "active", display_policy: str = "show",
                empty: bool = False, plan_gate_state: str = "PASS",
                plan_problems: list | None = None) -> dict:
    manifest = _json_bytes({"schema": "episode_manifest/v1", "run_id": "run-1"})
    envelopes = [] if empty else [{"envelope_id": "env-1", "verdict": "indeterminate"}]
    window = _json_bytes({"schema": "window_race/v1", "envelopes": envelopes})
    claims_list = [] if empty else [{
        "claim_id": "claim-1",
        "status": claim_status,
        "display_policy": display_policy,
        "kind": "scenario",
    }]
    claims = _json_bytes({
        "schema": "claim_graph/v1",
        "state": "PASS",
        "claims": claims_list,
        "summary": {"envelope_count": len(envelopes)},
    })
    visual_refs = [] if empty else [{
        "occurrence_id": "occ-1",
        "layers": [{"layer_id": "layer-1", "claim_id": "claim-1"}],
    }]
    visual = _json_bytes({
        "schema": "visual_spec/v1",
        "episode_ref": {"manifest_sha256": assemble.sha256_bytes(manifest)},
        "sources": {
            "claims_sha256": assemble.sha256_bytes(claims),
            "window_race_sha256": assemble.sha256_bytes(window),
        },
        "primary_claim": {} if empty else {"claim_id": "claim-1"},
        "occurrences": visual_refs,
    })
    lines = [] if empty else [{
        "plan_id": "line-1", "claim_id": "claim-1", "status": claim_status,
    }]
    plan = _json_bytes({
        "schema": "commentary_plan/v1",
        "episode_ref": {"manifest_sha256": assemble.sha256_bytes(manifest)},
        "sources": {
            "claims_sha256": assemble.sha256_bytes(claims),
            "visual_spec_sha256": assemble.sha256_bytes(visual),
            "window_race_sha256": assemble.sha256_bytes(window),
        },
        "lines": lines,
        "gates": {"claimgate_validate_result": {
            "state": plan_gate_state,
            "problems": [] if plan_problems is None else plan_problems,
        }},
    })
    return {
        "manifest.json": _tuple(manifest),
        "window_race.json": _tuple(window),
        "claims.json": _tuple(claims),
        "visual_spec.json": _tuple(visual),
        "commentary_plan.json": _tuple(plan),
    }


class FakeS3:
    """Request-contract double for the small subset of S3 used by publish."""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.etags: dict[str, str] = {}
        self.put_calls: list[dict] = []
        self.get_calls: list[dict] = []
        self.put_failures: dict[str, BaseException] = {}
        self.put_after_write_failures: dict[str, BaseException] = {}
        self.get_failures: dict[str, BaseException] = {}
        self.exceptions = types.SimpleNamespace(ClientError=ClientError)

    @staticmethod
    def error(code: str, operation: str = "PutObject") -> ClientError:
        return ClientError({"Error": {"Code": code, "Message": code}}, operation)

    @staticmethod
    def _etag(data: bytes) -> str:
        return '"' + hashlib.md5(data).hexdigest() + '"'

    def seed(self, key: str, data: bytes) -> None:
        self.objects[key] = bytes(data)
        self.etags[key] = self._etag(bytes(data))

    def put_object(self, **params):
        self.put_calls.append(dict(params))
        key = params["Key"]
        failure = self.put_failures.pop(key, None)
        if failure is not None:
            raise failure
        if params.get("IfNoneMatch") == "*" and key in self.objects:
            raise self.error("PreconditionFailed")
        if "IfMatch" in params:
            if key not in self.objects:
                raise self.error("404")
            if self.etags[key] != params["IfMatch"]:
                raise self.error("PreconditionFailed")
        data = bytes(params["Body"])
        self.seed(key, data)
        failure = self.put_after_write_failures.pop(key, None)
        if failure is not None:
            raise failure
        return {"ETag": self.etags[key]}

    def get_object(self, **params):
        self.get_calls.append(dict(params))
        key = params["Key"]
        failure = self.get_failures.get(key)
        if failure is not None:
            raise failure
        if key not in self.objects:
            raise self.error("NoSuchKey", "GetObject")
        return {
            "ETag": self.etags[key],
            "Body": types.SimpleNamespace(read=lambda: self.objects[key]),
        }


class FakeCloudFront:
    def __init__(self):
        self.calls = []

    def create_invalidation(self, **params):
        self.calls.append(params)
        return {"Invalidation": {"Id": "INV-OFFLINE-1"}}


class FakeSession:
    def __init__(self, s3: FakeS3, cloudfront: FakeCloudFront | None = None):
        self.s3 = s3
        self.cloudfront = cloudfront or FakeCloudFront()

    def client(self, name: str):
        if name == "s3":
            return self.s3
        if name == "cloudfront":
            return self.cloudfront
        raise AssertionError(f"unexpected offline client: {name}")


def seed_release(s3: FakeS3, bundle: dict, *, run_id: str = "run-1",
                 revision: str = "r0001", prefix: str = PREFIX) -> dict:
    release_body, gate = assemble.build_release(run_id, revision, prefix, bundle)
    assert gate["state"] == "PASS", gate["checks"]
    for name, (data, _declared) in bundle.items():
        s3.seed(f"{prefix}/{name}", data)
    s3.seed(f"{prefix}/release.json", release_body)
    return json.loads(release_body)


def _args(**overrides):
    values = {
        "bucket": BUCKET,
        "profile": None,
        "run_id": None,
        "revision": None,
        "artifact_prefix": None,
        "manifest_sha256": None,
        "release_prefix": None,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _install_s3(monkeypatch, s3: FakeS3):
    monkeypatch.setattr(boto3.session, "Session", lambda **_kw: FakeSession(s3))


def test_claim_gate_rejects_empty_and_nonvisible_consumer_refs():
    assert assemble.claim_gate(make_bundle())["state"] == "PASS"

    empty_gate = assemble.claim_gate(make_bundle(empty=True))
    assert empty_gate["state"] == "FAIL"
    failed = {check["check"] for check in empty_gate["checks"] if not check["pass"]}
    assert {"claim_count_positive", "envelope_count_positive",
            "visible_claim_count_positive"} <= failed

    hidden_gate = assemble.claim_gate(
        make_bundle(claim_status="withdrawn", display_policy="hide")
    )
    assert hidden_gate["state"] == "FAIL"
    failed = {check["check"] for check in hidden_gate["checks"] if not check["pass"]}
    assert {"visual_claim_refs_visible", "commentary_claim_refs_visible"} <= failed

    invalid_plan_gate = assemble.claim_gate(
        make_bundle(plan_gate_state="FAIL", plan_problems=["synthetic failure"])
    )
    assert invalid_plan_gate["state"] == "FAIL"


def test_claim_gate_rejects_duplicate_and_unknown_claim_enums():
    bundle = make_bundle()
    claims = json.loads(bundle["claims.json"][0])
    claims["claims"].append(copy.deepcopy(claims["claims"][0]))
    claims["claims"][0]["status"] = "invented"
    claims["claims"][1]["display_policy"] = "publish_everywhere"
    claims_data = _json_bytes(claims)
    bundle["claims.json"] = _tuple(claims_data)
    visual = json.loads(bundle["visual_spec.json"][0])
    visual["sources"]["claims_sha256"] = assemble.sha256_bytes(claims_data)
    visual_data = _json_bytes(visual)
    bundle["visual_spec.json"] = _tuple(visual_data)
    plan = json.loads(bundle["commentary_plan.json"][0])
    plan["sources"]["claims_sha256"] = assemble.sha256_bytes(claims_data)
    plan["sources"]["visual_spec_sha256"] = assemble.sha256_bytes(visual_data)
    bundle["commentary_plan.json"] = _tuple(_json_bytes(plan))

    gate = assemble.claim_gate(bundle)
    failed = {check["check"] for check in gate["checks"] if not check["pass"]}
    assert gate["state"] == "FAIL"
    assert {"claim_ids_unique", "claim_statuses_allowlisted",
            "display_policies_allowlisted"} <= failed


def test_build_release_hashes_actual_bytes_instead_of_trusting_tuple():
    bundle = make_bundle()
    manifest_data = bundle["manifest.json"][0]
    bundle["manifest.json"] = (manifest_data, "0" * 64)

    release_body, gate = assemble.build_release("run-1", "r0001", PREFIX, bundle)
    release = json.loads(release_body)
    actual = assemble.sha256_bytes(manifest_data)
    assert release["manifest_sha256"] == actual
    assert next(obj for obj in release["objects"] if obj["name"] == "manifest.json")["sha256"] == actual
    assert gate["state"] == "FAIL"
    mismatch = next(c for c in gate["checks"] if c["check"].endswith("manifest.json"))
    assert mismatch["pass"] is False


def test_release_validation_recomputes_hashes_and_gate():
    bundle = make_bundle()
    release_body, gate = assemble.build_release("run-1", "r0001", PREFIX, bundle)
    assert gate["state"] == "PASS"
    release = json.loads(release_body)
    objects = {name: data for name, (data, _sha) in bundle.items()}
    fields = assemble.validate_release_bundle(release, PREFIX, objects)
    assert fields == {
        "run_id": "run-1", "revision": "r0001", "artifact_prefix": PREFIX,
        "manifest_sha256": assemble.sha256_bytes(bundle["manifest.json"][0]),
    }

    tampered = dict(objects)
    tampered["manifest.json"] += b"tampered"
    with pytest.raises(assemble.ReleaseValidationError, match="object verification failed"):
        assemble.validate_release_bundle(release, PREFIX, tampered)

    forged = copy.deepcopy(release)
    forged["claim_gate"]["active_claims"] = 999
    with pytest.raises(assemble.ReleaseValidationError, match="does not match recomputed"):
        assemble.validate_release_bundle(forged, PREFIX, objects)


def test_release_metadata_rejects_malformed_headers_and_entries():
    bundle = make_bundle()
    release_body, gate = assemble.build_release("run-1", "r0001", PREFIX, bundle)
    assert gate["state"] == "PASS"
    release = json.loads(release_body)

    invalid_releases = []

    def invalid(change, message):
        candidate = copy.deepcopy(release)
        change(candidate)
        invalid_releases.append((candidate, message))

    invalid(lambda value: value.pop("run_id"), "missing pointer fields")
    invalid(lambda value: value.update(artifact_prefix="other/prefix"), "artifact_prefix")
    invalid(lambda value: value.update(manifest_sha256="A" * 64), "64 lowercase hex")
    invalid(lambda value: value.update(schema="other/v1"), "release schema")
    invalid(lambda value: value.update(immutable=False), "immutable must be true")
    invalid(lambda value: value.update(created_at=""), "created_at")
    invalid(lambda value: value["claim_gate"].update(checks=[]), "checks must be non-empty")
    invalid(lambda value: value.update(objects=[]), "non-empty list")
    invalid(lambda value: value["objects"].append(copy.deepcopy(value["objects"][0])),
            "names and keys must be unique")
    invalid(lambda value: value["objects"].pop(), "missing required objects")
    invalid(lambda value: value["objects"][0].update(name="bad/name"),
            "invalid release object name")
    invalid(lambda value: value["objects"][0].update(key="outside/manifest.json"),
            "outside its prefix")
    invalid(lambda value: value["objects"][0].update(sha256="bad"), "invalid sha256")
    invalid(lambda value: value["objects"][0].update(bytes=True), "invalid byte count")
    invalid(lambda value: value["objects"][0].update(sha256="0" * 64),
            "does not match manifest object entry")

    invalid_releases.extend([
        ([], "root must be an object"),
        ({**release, "objects": [None]}, "entry must be an object"),
    ])
    for candidate, message in invalid_releases:
        with pytest.raises(assemble.ReleaseValidationError, match=message):
            assemble.release_object_entries(candidate, PREFIX)


def test_release_validation_rejects_missing_object_and_recomputed_gate_failure():
    valid_bundle = make_bundle()
    valid_body, valid_gate = assemble.build_release("run-1", "r0001", PREFIX, valid_bundle)
    valid_release = json.loads(valid_body)
    objects = {name: data for name, (data, _sha) in valid_bundle.items()}
    objects.pop("window_race.json")
    with pytest.raises(assemble.ReleaseValidationError, match="object missing"):
        assemble.validate_release_bundle(valid_release, PREFIX, objects)

    invalid_bundle = make_bundle(claim_status="withdrawn", display_policy="hide")
    invalid_body, invalid_gate = assemble.build_release("run-1", "r0001", PREFIX,
                                                        invalid_bundle)
    assert invalid_gate["state"] == "FAIL"
    forged_release = json.loads(invalid_body)
    forged_release["claim_gate"] = valid_gate
    invalid_objects = {name: data for name, (data, _sha) in invalid_bundle.items()}
    with pytest.raises(assemble.ReleaseValidationError, match="recomputed ClaimGate failed"):
        assemble.validate_release_bundle(forged_release, PREFIX, invalid_objects)


@pytest.mark.parametrize("mutation, message", [
    (lambda bundle: bundle.pop("manifest.json"), "missing objects"),
    (lambda bundle: bundle.__setitem__("manifest.json", b"not-a-tuple"),
     r"must be \(bytes, sha256\)"),
    (lambda bundle: bundle.__setitem__("manifest.json", ("text", "0" * 64)),
     "body must be bytes"),
])
def test_build_release_rejects_malformed_bundle_shape(mutation, message):
    bundle = make_bundle()
    mutation(bundle)
    with pytest.raises(assemble.ReleaseValidationError, match=message):
        assemble.build_release("run-1", "r0001", PREFIX, bundle)


@pytest.mark.parametrize("kwargs", [
    {},
    {"if_none_match": "*", "if_match": "etag"},
    {"if_none_match": "not-star"},
    {"if_match": ""},
])
def test_pointer_primitive_rejects_missing_or_ambiguous_cas(kwargs):
    s3 = FakeS3()
    s3.seed(pointer.POINTER_KEY, b"old")
    before = dict(s3.objects)
    with pytest.raises(ValueError):
        pointer.put_pointer(s3, BUCKET, pointer.POINTER_KEY, b"new", **kwargs)
    assert s3.objects == before
    assert not s3.put_calls


def test_pointer_cas_maps_412_and_404_to_conflict_without_state_change():
    s3 = FakeS3()
    first = pointer.pointer_body("run-1", "r0001", PREFIX, "a" * 64,
                                 published_time="2026-10-08T00:00:00+00:00")
    etag = pointer.put_pointer(s3, BUCKET, pointer.POINTER_KEY, first, if_none_match="*")
    assert etag

    before = s3.objects[pointer.POINTER_KEY]
    with pytest.raises(pointer.PointerConflict) as exc_info:
        pointer.put_pointer(s3, BUCKET, pointer.POINTER_KEY, b"new", if_none_match="*")
    assert exc_info.value.live_body == before
    assert s3.objects[pointer.POINTER_KEY] == before

    with pytest.raises(pointer.PointerConflict):
        pointer.put_pointer(s3, BUCKET, pointer.POINTER_KEY, b"new", if_match="stale")
    assert s3.objects[pointer.POINTER_KEY] == before

    missing = FakeS3()
    missing.put_failures[pointer.POINTER_KEY] = missing.error("404")
    with pytest.raises(pointer.PointerConflict) as missing_conflict:
        pointer.put_pointer(missing, BUCKET, pointer.POINTER_KEY, b"new", if_match="gone")
    assert missing_conflict.value.live_body is None
    assert pointer.POINTER_KEY not in missing.objects


def test_read_helpers_distinguish_404_permissions_and_network_failures():
    s3 = FakeS3()
    assert pointer.get_object_if_exists(s3, BUCKET, "missing") is None
    with pytest.raises(pointer.PointerMissing):
        pointer.get_pointer(s3, BUCKET)

    s3.get_failures["denied"] = s3.error("AccessDenied", "GetObject")
    with pytest.raises(ClientError):
        pointer.get_object_if_exists(s3, BUCKET, "denied")

    network = EndpointConnectionError(endpoint_url="https://s3.invalid")
    s3.get_failures["network"] = network
    with pytest.raises(EndpointConnectionError):
        pointer.get_object_if_exists(s3, BUCKET, "network")

    s3.put_failures[pointer.POINTER_KEY] = network
    with pytest.raises(EndpointConnectionError):
        pointer.put_pointer(s3, BUCKET, pointer.POINTER_KEY, b"new", if_none_match="*")
    assert pointer.POINTER_KEY not in s3.objects


def test_pointer_write_propagates_unexpected_put_and_conflict_read_errors():
    denied = FakeS3()
    denied.put_failures[pointer.POINTER_KEY] = denied.error("AccessDenied")
    with pytest.raises(ClientError, match="AccessDenied"):
        pointer.put_pointer(denied, BUCKET, pointer.POINTER_KEY, b"new",
                            if_none_match="*")

    diagnostic_denied = FakeS3()
    diagnostic_denied.put_failures[pointer.POINTER_KEY] = diagnostic_denied.error(
        "PreconditionFailed"
    )
    diagnostic_denied.get_failures[pointer.POINTER_KEY] = diagnostic_denied.error(
        "AccessDenied", "GetObject"
    )
    with pytest.raises(ClientError, match="AccessDenied"):
        pointer.put_pointer(diagnostic_denied, BUCKET, pointer.POINTER_KEY, b"new",
                            if_none_match="*")


def test_release_lookup_rejects_missing_invalid_and_incomplete_data():
    s3 = FakeS3()
    with pytest.raises(RuntimeError, match="release.json 不存在"):
        pointer._load_validated_release(s3, BUCKET, PREFIX)

    release_key = f"{PREFIX}/release.json"
    s3.seed(release_key, b"not-json")
    with pytest.raises(RuntimeError, match="release.json 不可解析"):
        pointer._load_validated_release(s3, BUCKET, PREFIX)

    bundle = make_bundle()
    seed_release(s3, bundle)
    del s3.objects[f"{PREFIX}/window_race.json"]
    del s3.etags[f"{PREFIX}/window_race.json"]
    with pytest.raises(RuntimeError, match="RunBundle 对象不存在"):
        pointer._load_validated_release(s3, BUCKET, PREFIX)


def test_cli_create_and_update_share_validated_release_path(monkeypatch, capsys):
    s3 = FakeS3()
    cloudfront = FakeCloudFront()
    bundle = make_bundle()
    release1 = seed_release(s3, bundle)
    prefix2 = "awsbatch/runs/run-2/r0002"
    release2 = seed_release(s3, bundle, run_id="run-2", revision="r0002", prefix=prefix2)
    session = FakeSession(s3, cloudfront)
    monkeypatch.setattr(pointer, "_session", lambda _profile: session)

    result = pointer.main([
        "create", "--bucket", BUCKET,
        "--run-id", release1["run_id"], "--revision", release1["revision"],
        "--artifact-prefix", PREFIX,
        "--manifest-sha256", release1["manifest_sha256"],
        "--published-time", "2026-10-08T00:00:00+00:00",
    ])
    assert result == pointer.EXIT_OK
    first_body, first_etag = pointer.get_pointer(s3, BUCKET)
    assert json.loads(first_body)["run_id"] == "run-1"

    result = pointer.main([
        "update", "--bucket", BUCKET,
        "--release-prefix", prefix2,
        "--expect-etag", first_etag,
        "--published-time", "2026-10-08T00:00:01+00:00",
        "--distribution-id", "DIST-OFFLINE",
    ])
    assert result == pointer.EXIT_OK
    current, _etag = pointer.get_pointer(s3, BUCKET)
    assert json.loads(current)["run_id"] == release2["run_id"]
    assert cloudfront.calls[0]["InvalidationBatch"]["Paths"]["Items"] == [
        "/published/current.json", "/index.html",
    ]
    assert pointer.main(["get", "--bucket", BUCKET]) == pointer.EXIT_OK
    assert "run-2" in capsys.readouterr().out


def test_cli_conflict_and_missing_pointer_paths(monkeypatch, capsys):
    s3 = FakeS3()
    release = seed_release(s3, make_bundle())
    monkeypatch.setattr(pointer, "_session", lambda _profile: FakeSession(s3))

    create_args = [
        "create", "--bucket", BUCKET, "--release-prefix", PREFIX,
        "--published-time", "2026-10-08T00:00:00+00:00",
    ]
    assert pointer.main(create_args) == pointer.EXIT_OK
    original = s3.objects[pointer.POINTER_KEY]
    assert pointer.main(create_args) == pointer.EXIT_CONFLICT
    assert s3.objects[pointer.POINTER_KEY] == original
    assert "[CONFLICT]" in capsys.readouterr().out

    assert pointer.main([
        "update", "--bucket", BUCKET, "--release-prefix", PREFIX,
        "--expect-etag", "stale",
    ]) == pointer.EXIT_CONFLICT
    assert s3.objects[pointer.POINTER_KEY] == original

    missing = FakeS3()
    seed_release(missing, make_bundle(), run_id=release["run_id"])
    monkeypatch.setattr(pointer, "_session", lambda _profile: FakeSession(missing))
    assert pointer.main([
        "update", "--bucket", BUCKET, "--release-prefix", PREFIX,
    ]) == pointer.EXIT_NO_POINTER
    assert pointer.main(["get", "--bucket", BUCKET]) == pointer.EXIT_NO_POINTER


def test_resolve_fields_requires_one_matching_release_prefix():
    with pytest.raises(RuntimeError, match="必须指向同一"):
        pointer._resolve_fields(_args(release_prefix=PREFIX,
                                     artifact_prefix="other/prefix"), FakeS3())
    with pytest.raises(RuntimeError, match="缺少 --release-prefix"):
        pointer._resolve_fields(_args(), FakeS3())


def test_cli_rejects_invalid_or_mismatched_release_without_pointer_write(monkeypatch):
    s3 = FakeS3()
    bundle = make_bundle()
    release = seed_release(s3, bundle)
    old_pointer = b'{"run_id":"last-good"}\n'
    s3.seed(pointer.POINTER_KEY, old_pointer)
    session = FakeSession(s3)
    monkeypatch.setattr(pointer, "_session", lambda _profile: session)

    release["claim_gate"]["state"] = "FAIL"
    s3.seed(f"{PREFIX}/release.json", _json_bytes(release))
    before_put_count = len(s3.put_calls)
    result = pointer.main([
        "update", "--bucket", BUCKET, "--artifact-prefix", PREFIX,
        "--run-id", "run-1", "--revision", "r0001",
        "--manifest-sha256", release["manifest_sha256"],
    ])
    assert result == pointer.EXIT_ERROR
    assert s3.objects[pointer.POINTER_KEY] == old_pointer
    assert len(s3.put_calls) == before_put_count

    seed_release(s3, bundle)
    s3.objects[f"{PREFIX}/manifest.json"] += b"tampered"
    result = pointer.main([
        "update", "--bucket", BUCKET, "--release-prefix", PREFIX,
    ])
    assert result == pointer.EXIT_ERROR
    assert s3.objects[pointer.POINTER_KEY] == old_pointer


def test_manual_fields_cannot_disagree_with_validated_release():
    s3 = FakeS3()
    release = seed_release(s3, make_bundle())
    with pytest.raises(RuntimeError, match="CLI.*validated release"):
        pointer._resolve_fields(
            _args(run_id="other-run", revision=release["revision"],
                  artifact_prefix=PREFIX, manifest_sha256=release["manifest_sha256"]),
            s3,
        )


def test_release_lookup_propagates_network_failure_without_pointer_write():
    s3 = FakeS3()
    network = EndpointConnectionError(endpoint_url="https://s3.invalid")
    s3.get_failures[f"{PREFIX}/release.json"] = network
    with pytest.raises(EndpointConnectionError):
        pointer._resolve_fields(_args(release_prefix=PREFIX), s3)
    assert pointer.POINTER_KEY not in s3.objects
    assert not s3.put_calls


def test_put_immutable_is_conditional_idempotent_and_force_cannot_overwrite():
    s3 = FakeS3()
    key = f"{PREFIX}/manifest.json"
    data = b"immutable"
    created = assemble.put_immutable(s3, BUCKET, key, data)
    assert created["created"] is True
    request = s3.put_calls[-1]
    assert request["IfNoneMatch"] == "*"
    assert request["ChecksumSHA256"] == base64.b64encode(hashlib.sha256(data).digest()).decode()

    reused = assemble.put_immutable(s3, BUCKET, key, data)
    assert reused["created"] is False
    before = s3.objects[key]
    with pytest.raises(assemble.ImmutableConflict, match="force cannot overwrite"):
        assemble.put_immutable(s3, BUCKET, key, b"different", force=True)
    assert s3.objects[key] == before


def test_put_immutable_preserves_404_409_and_network_failure_semantics():
    key = f"{PREFIX}/manifest.json"
    s3 = FakeS3()
    s3.put_failures[key] = s3.error("409")
    with pytest.raises(assemble.ImmutableConflict, match="no current object"):
        assemble.put_immutable(s3, BUCKET, key, b"value")
    assert key not in s3.objects

    network = EndpointConnectionError(endpoint_url="https://s3.invalid")
    s3.put_failures[key] = network
    with pytest.raises(EndpointConnectionError):
        assemble.put_immutable(s3, BUCKET, key, b"value")
    assert key not in s3.objects

    denied_put = FakeS3()
    denied_put.put_failures[key] = denied_put.error("AccessDenied")
    with pytest.raises(ClientError, match="AccessDenied"):
        assemble.put_immutable(denied_put, BUCKET, key, b"value")

    denied_read = FakeS3()
    denied_read.put_failures[key] = denied_read.error("PreconditionFailed")
    denied_read.get_failures[key] = denied_read.error("AccessDenied", "GetObject")
    with pytest.raises(ClientError, match="AccessDenied"):
        assemble.put_immutable(denied_read, BUCKET, key, b"value")


def test_partial_upload_has_no_release_or_pointer_and_can_resume(monkeypatch):
    bundle = make_bundle()
    s3 = FakeS3()
    second_key = f"{PREFIX}/window_race.json"
    s3.put_failures[second_key] = EndpointConnectionError(endpoint_url="https://s3.invalid")
    monkeypatch.setattr(assemble, "load_bundle", lambda: bundle)
    _install_s3(monkeypatch, s3)

    with pytest.raises(EndpointConnectionError):
        assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
    assert f"{PREFIX}/manifest.json" in s3.objects
    assert f"{PREFIX}/release.json" not in s3.objects
    assert pointer.POINTER_KEY not in s3.objects

    plan = assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
    assert plan["claim_gate_state"] == "PASS"
    assert f"{PREFIX}/release.json" in s3.objects
    assert pointer.POINTER_KEY not in s3.objects


class _ClockOne:
    @classmethod
    def now(cls, tz):
        return DateTime(2026, 10, 8, 0, 0, 0, tzinfo=DateTimezone.utc)


class _ClockTwo:
    @classmethod
    def now(cls, tz):
        return DateTime(2026, 10, 8, 0, 0, 2, tzinfo=DateTimezone.utc)


def test_retry_with_new_created_at_reuses_existing_valid_release(monkeypatch):
    bundle = make_bundle()
    s3 = FakeS3()
    monkeypatch.setattr(assemble, "load_bundle", lambda: bundle)
    _install_s3(monkeypatch, s3)

    monkeypatch.setattr(assemble, "datetime", _ClockOne)
    first = assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
    release_key = f"{PREFIX}/release.json"
    first_body = s3.objects[release_key]

    monkeypatch.setattr(assemble, "datetime", _ClockTwo)
    second = assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
    assert s3.objects[release_key] == first_body
    assert first["release_sha256"] == second["release_sha256"]
    assert json.loads(first_body)["created_at"] == "2026-10-08T00:00:00+00:00"


def test_invalid_gate_and_conflicting_release_never_overwrite(monkeypatch):
    invalid_bundle = make_bundle(empty=True)
    monkeypatch.setattr(assemble, "load_bundle", lambda: invalid_bundle)
    with pytest.raises(RuntimeError, match="ClaimGate FAIL"):
        assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)

    bundle = make_bundle()
    s3 = FakeS3()
    monkeypatch.setattr(assemble, "load_bundle", lambda: bundle)
    _install_s3(monkeypatch, s3)
    assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
    release_key = f"{PREFIX}/release.json"
    before = s3.objects[release_key]
    with pytest.raises(assemble.ImmutableConflict, match="identity"):
        assemble.assemble(BUCKET, "different-run", "r9999", PREFIX)
    assert s3.objects[release_key] == before
    assert pointer.POINTER_KEY not in s3.objects


def test_invalid_existing_release_is_never_reused(monkeypatch):
    bundle = make_bundle()
    s3 = FakeS3()
    monkeypatch.setattr(assemble, "load_bundle", lambda: bundle)
    _install_s3(monkeypatch, s3)
    release_key = f"{PREFIX}/release.json"

    for invalid_body, message in [
        (b"not-json", "invalid release JSON"),
        (_json_bytes({"schema": "wrong"}), "release schema"),
    ]:
        s3.seed(release_key, invalid_body)
        with pytest.raises((assemble.ImmutableConflict, assemble.ReleaseValidationError),
                           match=message):
            assemble.assemble(BUCKET, "run-1", "r0001", PREFIX)
        assert s3.objects[release_key] == invalid_body


def test_live_publish_requires_bucket(monkeypatch):
    monkeypatch.setattr(assemble, "load_bundle", make_bundle)
    with pytest.raises(RuntimeError, match="需要 --bucket"):
        assemble.assemble(None, "run-1", "r0001", PREFIX)


def test_dry_run_writes_only_requested_local_bundle(monkeypatch, tmp_path):
    bundle = make_bundle()
    monkeypatch.setattr(assemble, "load_bundle", lambda: bundle)
    result = assemble.main([
        "--dry-run", "--run-id", "run-1", "--revision", "r0001",
        "--prefix", PREFIX, "--out-dir", str(tmp_path), "--force",
    ])
    assert result == 0
    assert {path.name for path in tmp_path.iterdir()} == {
        *assemble.REQUIRED_BUNDLE_OBJECTS, "release.json",
    }
    assert pointer.POINTER_KEY not in {str(path) for path in tmp_path.rglob("*")}
