"""Offline acceptance probes for b396fe7ce8a0.

All AWS SDK entry points are replaced before target modules are imported.  The
script performs no network, model, deployment, training, or deletion action.
It exits 1 when a required safety/integration expectation is violated; those
failures are the intended reproduction evidence for this acceptance review.
"""
from __future__ import annotations

import base64
import importlib.util
import io
import json
import os
import re
import sys
import types
from pathlib import Path

from botocore.exceptions import ClientError


ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "aws" / "api-lambdas"
sys.path.insert(0, str(API))

os.environ.setdefault("AGENT_RUNTIME_ARN_PARAM", "/nbaws/agent/runtime_arn")
os.environ.setdefault("JOBS_TABLE", "jobs")
os.environ.setdefault("STATE_MACHINE_ARN", "arn:aws:states:us-east-1:000:stateMachine:test")


class ImportPlaceholder:
    pass


fake_boto3 = types.ModuleType("boto3")
fake_boto3.client = lambda _name, *args, **kwargs: ImportPlaceholder()
fake_boto3.resource = lambda _name, *args, **kwargs: ImportPlaceholder()
sys.modules["boto3"] = fake_boto3

observability = types.ModuleType("observability")
observability.log_event = lambda *args, **kwargs: None
sys.modules["observability"] = observability


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


chat = load("p0_chat", API / "chat.py")
finalize = load("p0_finalize", API / "finalize.py")
raw_event = load("p0_raw_event", API / "raw_event.py")
worker = load("p0_worker", ROOT / "aws" / "pipeline-worker" / "worker.py")


results: list[dict] = []


def record(name: str, ok: bool, expected, actual, evidence: str):
    results.append({
        "name": name,
        "ok": bool(ok),
        "expected": expected,
        "actual": actual,
        "evidence": evidence,
    })


def client_error(code: str, operation: str = "GetObject") -> ClientError:
    return ClientError({"Error": {"Code": code, "Message": code}}, operation)


class Exceptions:
    ClientError = ClientError
    NoSuchKey = ClientError


class FakeSSM:
    def get_parameter(self, Name):
        value = "site-bucket" if "site/bucket" in Name else "arn:runtime:test"
        return {"Parameter": {"Value": value}}


class FakeAgentCore:
    def __init__(self):
        self.calls = []

    def invoke_agent_runtime(self, **kwargs):
        self.calls.append(kwargs)
        return {"response": io.BytesIO(b'{"response":"ok"}')}


class FakeChatS3:
    def __init__(self, pointer=None, fail=False):
        self.pointer = pointer
        self.fail = fail

    def get_object(self, **kwargs):
        if self.fail:
            raise RuntimeError("simulated pointer read failure")
        return {"Body": io.BytesIO(json.dumps(self.pointer).encode("utf-8"))}


def call_chat(body: dict, pointer=None, fail_pointer=False):
    chat._arn_cache = None
    chat._bucket_cache = None
    chat.ssm = FakeSSM()
    chat.s3 = FakeChatS3(pointer=pointer, fail=fail_pointer)
    agent = FakeAgentCore()
    chat.agentcore = agent
    response = chat.handler({"body": json.dumps(body)}, None)
    return response, agent


# P0-1 positive boundaries.
for length, should_preserve in ((32, False), (33, True), (256, True), (257, False)):
    supplied = "s" * length
    response, agent = call_chat({"prompt": "hi", "session_id": supplied})
    returned = json.loads(response["body"])["session_id"]
    actual_preserve = returned == supplied
    record(
        f"chat_session_boundary_{length}",
        actual_preserve == should_preserve and 33 <= len(returned) <= 256,
        {"preserved": should_preserve, "valid_length": True},
        {"preserved": actual_preserve, "returned_length": len(returned)},
        "aws/api-lambdas/chat.py:77-83",
    )

pointer = {
    "run_id": "run-a",
    "revision": "r0001",
    "manifest_sha256": "a" * 64,
    "artifact_prefix": "awsbatch/runs/run-a/r0001",
}
response, agent = call_chat(
    {"prompt": "hi", "session_id": "s" * 33, "run_id": "run-a",
     "revision": "r0001", "manifest_sha256": "b" * 64},
    pointer=pointer,
)
record(
    "chat_manifest_mismatch_is_409",
    response["statusCode"] == 409 and not agent.calls,
    409,
    response["statusCode"],
    "aws/api-lambdas/chat.py:100-124",
)

response, agent = call_chat(
    {"prompt": "hi", "session_id": "s" * 33, "run_id": "run-a",
     "revision": "r0001", "manifest_sha256": "a" * 64},
    fail_pointer=True,
)
record(
    "chat_manifest_pointer_unreadable_is_502",
    response["statusCode"] == 502 and not agent.calls,
    502,
    response["statusCode"],
    "aws/api-lambdas/chat.py:101-110",
)

# Required run binding is bypassed when run/revision are supplied without a manifest.
response, agent = call_chat(
    {"prompt": "hi", "session_id": "s" * 33, "run_id": "run-a", "revision": "r0001"},
    fail_pointer=True,
)
record(
    "chat_run_only_pointer_failure_must_fail_closed",
    response["statusCode"] == 502 and not agent.calls,
    "502 and no AgentCore invocation",
    {"statusCode": response["statusCode"], "agent_calls": len(agent.calls)},
    "aws/api-lambdas/chat.py:101-111,163-169",
)

# Even a verified request forwards only prompt to the runtime, so its tools cannot
# bind reads to the verified immutable RunBundle.
response, agent = call_chat(
    {"prompt": "hi", "session_id": "s" * 33, "run_id": "run-a",
     "revision": "r0001", "manifest_sha256": "a" * 64},
    pointer=pointer,
)
runtime_payload = json.loads(agent.calls[0]["payload"])
record(
    "chat_runtime_payload_must_carry_run_identity",
    all(k in runtime_payload for k in ("run_id", "revision", "manifest_sha256")),
    ["prompt", "run_id", "revision", "manifest_sha256"],
    sorted(runtime_payload),
    "aws/api-lambdas/chat.py:135-141",
)


class FakeTable:
    def __init__(self):
        self.updates = []

    def update_item(self, **kwargs):
        self.updates.append(kwargs)
        return {}


class FakeDDB:
    def __init__(self):
        self.table = FakeTable()

    def Table(self, _name):
        return self.table


class FakeFinalizeS3:
    exceptions = Exceptions

    def __init__(self, release: dict, *, current_etag=None, fail_status=False):
        self.release = release
        self.current_etag = current_etag
        self.fail_status = fail_status
        self.put_calls = []

    def list_objects_v2(self, Bucket, Prefix, Delimiter=None):
        if Delimiter:
            return {"CommonPrefixes": [{"Prefix": Prefix + "r0001/"}]}
        return {"Contents": []}

    def get_object(self, Bucket, Key):
        if Key.endswith("/release.json"):
            return {"Body": io.BytesIO(json.dumps(self.release).encode("utf-8"))}
        if Key == "published/current.json":
            if self.current_etag is None:
                raise client_error("NoSuchKey")
            return {"Body": io.BytesIO(b"{}"), "ETag": f'"{self.current_etag}"'}
        if Key.startswith("staging/") and Key.endswith("/events.json"):
            return {"Body": io.BytesIO(b'{"events":[]}')}
        raise client_error("NoSuchKey")

    def put_object(self, **kwargs):
        if kwargs["Key"].endswith("/finalize_status.json") and self.fail_status:
            raise RuntimeError("simulated finalize_status write failure")
        self.put_calls.append(kwargs)
        return {"ETag": '"new-etag"'}

    def copy_object(self, **kwargs):
        return {}


# CAS primitive is equivalent to pointer.py's current read + If-Match behavior.
matching_release = {
    "run_id": "run-a", "revision": "r0001",
    "artifact_prefix": "awsbatch/runs/run-a/r0001",
    "manifest_sha256": "a" * 64,
    "claim_gate": {"state": "PASS"},
}
cas_s3 = FakeFinalizeS3(matching_release, current_etag="old-etag")
finalize.s3 = cas_s3
cas_result = finalize._maybe_switch_pointer("site-bucket", "run-a", "r0001")
pointer_put = next(x for x in cas_s3.put_calls if x["Key"] == "published/current.json")
record(
    "finalize_cas_uses_current_etag",
    cas_result["pointer_switched"] and pointer_put.get("IfMatch") == '"old-etag"',
    'IfMatch="old-etag"',
    pointer_put.get("IfMatch"),
    "aws/api-lambdas/finalize.py:93-102,161-169; publish/pointer.py:202-216",
)

# A PASS release stored under run-a may self-report run-b and is published as run-b.
cross_release = dict(matching_release)
cross_release.update({
    "run_id": "run-b", "revision": "r9999",
    "artifact_prefix": "awsbatch/runs/run-b/r9999",
    "manifest_sha256": "b" * 64,
})
cross_s3 = FakeFinalizeS3(cross_release)
finalize.s3 = cross_s3
cross_result = finalize._maybe_switch_pointer("site-bucket", "run-a", "r0001")
cross_pointer = json.loads(next(x for x in cross_s3.put_calls if x["Key"] == "published/current.json")["Body"])
record(
    "finalize_release_identity_must_match_request",
    cross_pointer["run_id"] == "run-a" and cross_pointer["revision"] == "r0001",
    {"run_id": "run-a", "revision": "r0001"},
    {"run_id": cross_pointer["run_id"], "revision": cross_pointer["revision"]},
    "aws/api-lambdas/finalize.py:139-156",
)

# A mandatory finalize_status write error is swallowed and the handler still says DONE.
fail_status_s3 = FakeFinalizeS3(
    {**matching_release, "claim_gate": {"state": "FAIL"}}, fail_status=True
)
finalize.s3 = fail_status_s3
finalize.ssm = FakeSSM()
finalize.ddb = FakeDDB()
handler_result = finalize.handler(
    {"job_id": "job-a", "run_id": "run-a", "input_key": "raw/job-a.mp4",
     "input_sha256": None, "config_sha256": None, "code_sha": None},
    None,
)
record(
    "finalize_status_write_failure_must_not_report_unqualified_done",
    handler_result["status"] != "DONE" or handler_result.get("finalize_status_written") is False,
    "publication failure observable to workflow/caller",
    handler_result,
    "aws/api-lambdas/finalize.py:172-196,229-254",
)


class FakeHeadS3:
    def __init__(self):
        self.kwargs = None

    def head_object(self, **kwargs):
        self.kwargs = kwargs
        if kwargs.get("ChecksumMode") == "ENABLED":
            return {"ChecksumSHA256": base64.b64encode(b"x" * 32).decode("ascii")}
        return {}


head_s3 = FakeHeadS3()
raw_event.s3 = head_s3
digest = raw_event._server_input_digest(
    {"bucket": {"name": "site-bucket"}, "object": {}}, "raw/job-a.mp4", None
)
record(
    "raw_head_must_request_checksum_mode",
    head_s3.kwargs.get("ChecksumMode") == "ENABLED" and digest is not None,
    {"ChecksumMode": "ENABLED", "digest": "64 hex chars"},
    {"kwargs": head_s3.kwargs, "digest": digest},
    "aws/api-lambdas/raw_event.py:56-65",
)
encoded = base64.b64encode(bytes(range(32))).decode("ascii")
record(
    "raw_checksum_base64_to_hex_is_correct",
    raw_event._sha256_from_value(encoded) == bytes(range(32)).hex(),
    bytes(range(32)).hex(),
    raw_event._sha256_from_value(encoded),
    "aws/api-lambdas/raw_event.py:25-41",
)


class FakeWorkerS3:
    exceptions = Exceptions

    def list_objects_v2(self, Bucket, Prefix, Delimiter=None):
        if Delimiter and Prefix.startswith("awsbatch/runs/"):
            return {"CommonPrefixes": [
                {"Prefix": Prefix + "r9/"},
                {"Prefix": Prefix + "r10/"},
            ]}
        if Delimiter:
            return {"CommonPrefixes": []}
        return {"Contents": [{"Key": Prefix + "events.json"}]}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(json.dumps({"events": [], "selected": Key}).encode("utf-8"))}


worker.s3 = FakeWorkerS3()
selected_key, _ = worker.resolve_run_events_key("site-bucket", "run-a", None)
record(
    "worker_auto_revision_must_not_select_stale_lexicographic_revision",
    selected_key.endswith("/r10/events.json"),
    ".../r10/events.json",
    selected_key,
    "aws/pipeline-worker/worker.py:81-99",
)
record(
    "worker_loose_metadata_json_must_not_count_as_events",
    not worker._is_events_artifact("awsbatch/runs/run-a/r0001/events_metadata.json")
    and worker.events_from_doc(b'{"metadata":1}') != [],
    "reject non-event metadata documents",
    {
        "name_accepted": worker._is_events_artifact(
            "awsbatch/runs/run-a/r0001/events_metadata.json"
        ),
        "normalized_events": worker.events_from_doc(b'{"metadata":1}'),
    },
    "aws/pipeline-worker/worker.py:55-66,90-99",
)


# Static caller/IAM/workflow coverage checks. These are source-level contracts and
# require no AWS invocation to reproduce.
backend = (ROOT / "aws" / "cdk" / "nbaws" / "backend_stack.py").read_text(encoding="utf-8")
workflow = (ROOT / ".github" / "workflows" / "aws-deploy.yml").read_text(encoding="utf-8")
validator = (ROOT / "aws" / "scripts" / "validate_workflows.py").read_text(encoding="utf-8")
assemble = (ROOT / "publish" / "assemble.py").read_text(encoding="utf-8")
raw_source = (API / "raw_event.py").read_text(encoding="utf-8")
tests_text = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "aws" / "tests").glob("*.py"))

chat_role = backend[backend.index("chat_fn ="):backend.index("self.rest_api =")]
record(
    "chat_role_must_read_site_bucket_parameter_and_current_pointer",
    "site_bucket_param_arn" in chat_role and "s3:GetObject" in chat_role,
    "SSM /nbaws/site/bucket + s3:GetObject published/current.json grants",
    {"site_param_grant": "site_bucket_param_arn" in chat_role,
     "s3_get_grant": "s3:GetObject" in chat_role},
    "aws/cdk/nbaws/backend_stack.py:369-395",
)

finalize_role = backend[backend.index("finalize_fn.add_to_role_policy"):backend.index("# ---------- Step Functions")]
record(
    "finalize_role_must_cover_runbundle_and_published_keys",
    "awsbatch/runs" in finalize_role and "published/*" in finalize_role,
    "Get/Put for awsbatch/runs/* and published/*",
    {"has_awsbatch_runs": "awsbatch/runs" in finalize_role,
     "has_published": "published/" in finalize_role,
     "role_excerpt": finalize_role.splitlines()[0:8]},
    "aws/cdk/nbaws/backend_stack.py:165-178",
)

record(
    "raw_role_must_use_getobject_permission_for_headobject",
    'actions=["s3:GetObject"]' in backend[backend.index("self.raw_upload_handler.add_to_role_policy"):backend.index("# Optional retry boundary")],
    "s3:GetObject",
    "s3:HeadObject",
    "aws/cdk/nbaws/backend_stack.py:277-284",
)

state_machine_section = backend[backend.index("run_task ="):backend.index("state_machine_logs =")]
record(
    "state_machine_must_pass_revision_to_worker_and_finalize",
    'name="REVISION"' in state_machine_section and '"revision.$"' in state_machine_section,
    "REVISION worker env and revision finalize payload",
    {"worker_revision": 'name="REVISION"' in state_machine_section,
     "finalize_revision": '"revision.$"' in state_machine_section,
     "finalize_result_discarded": state_machine_section.count("result_path=sfn.JsonPath.DISCARD") >= 2},
    "aws/cdk/nbaws/backend_stack.py:192-236",
)

record(
    "workflow_tag_must_be_bound_to_checked_out_sha",
    "github.sha" in workflow.lower() and "NBAWS_CODE_SHA" in workflow,
    "validate nbaws_image_tag against github.sha and set NBAWS_CODE_SHA",
    {"mentions_github_sha": "github.sha" in workflow.lower(),
     "sets_NBAWS_CODE_SHA": "NBAWS_CODE_SHA" in workflow,
     "regex_accepts_latest": bool(re.fullmatch(r"[A-Za-z0-9._-]+", "latest"))},
    ".github/workflows/aws-deploy.yml:62-70,88-136",
)

record(
    "workflow_validator_must_cover_new_image_contract",
    all(token in validator for token in ("nbaws_image_tag", "NBAWS_IMAGE_SOURCE", "describe-images")),
    "validator asserts tag/source/ECR checks",
    [token for token in ("nbaws_image_tag", "NBAWS_IMAGE_SOURCE", "describe-images") if token in validator],
    "aws/scripts/validate_workflows.py:17-47",
)

record(
    "runbundle_publisher_must_actually_publish_events_json",
    '"events.json"' in assemble.split("BUNDLE_SOURCES", 1)[1].split("}", 1)[0],
    "events.json in BUNDLE_SOURCES",
    "events.json absent",
    "publish/assemble.py:31-43; aws/pipeline-worker/worker.py:69-105",
)

record(
    "digest_pending_must_have_a_downstream_resolver",
    "digest_pending" in backend or "digest_pending" in assemble,
    "worker/finalize resolver clears pending and compares expected digest",
    {"raw_event_mentions": raw_source.count("digest_pending"),
     "backend_mentions": backend.count("digest_pending"),
     "assemble_mentions": assemble.count("digest_pending")},
    "aws/api-lambdas/raw_event.py:102-104; repository search",
)

record(
    "new_p0_logic_must_have_committed_tests",
    any(token in tests_text for token in ("_resolve_session", "resolve_run_events_key", "_maybe_switch_pointer", "digest_pending")),
    "committed tests exercise new chat/worker/finalize/digest paths",
    "no matching coverage in aws/tests",
    "aws/tests/*.py",
)


for item in results:
    print(json.dumps(item, ensure_ascii=False, sort_keys=True))

failed = [item for item in results if not item["ok"]]
print(json.dumps({
    "schema": "p0_fake_acceptance/v1",
    "checks": len(results),
    "passed": len(results) - len(failed),
    "failed": len(failed),
    "failed_names": [item["name"] for item in failed],
}, ensure_ascii=False, sort_keys=True))
raise SystemExit(1 if failed else 0)

