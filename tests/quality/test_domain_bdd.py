"""Direct domain step definitions for the human-authored Gherkin feature."""

from __future__ import annotations

import hashlib
import json
import sys
import types
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from pytest_bdd import given, scenarios, then, when


ROOT = Path(__file__).resolve().parents[2]
scenarios("../../quality/specs/domain_contracts.feature")


@pytest.fixture
def domain_context(tmp_path):
    return {"tmp_path": tmp_path}


def _kpts():
    return [[float(i), float(i + 1), 0.9] for i in range(17)]


def _run_builder(domain_context, *, schema="v1"):
    sys.path.insert(0, str(ROOT / "world_model"))
    import state_builder

    tmp_path = domain_context["tmp_path"]
    tracks = tmp_path / "tracks.jsonl"
    events = tmp_path / "events.json"
    output = tmp_path / "worldstate.jsonl"
    tracks.write_text(
        json.dumps({"t": 10.0, "players": [{"id": 7, "kpts17": _kpts()}]}) + "\n",
        encoding="utf-8",
    )
    events.write_text(json.dumps({"events": domain_context.get("events", [])}), encoding="utf-8")
    state_builder.build(
        tracks_jsonl=tracks,
        events_json=events,
        out_path=output,
        schema=schema,
        run_id="synthetic-domain-bdd",
    )
    domain_context["frame_state"] = json.loads(output.read_text(encoding="utf-8").strip())


@given("a synthetic frame at 10 seconds")
def frame_at_ten(domain_context):
    domain_context["frame_t"] = 10.0


@given("an event at 11.5 seconds")
def future_event(domain_context):
    domain_context["events"] = [{
        "id": "ev_future",
        "type": "shot",
        "t": [11.5],
        "actors": [["role", "side", 7]],
        "conf": 0.9,
    }]


@when("the FrameState builder reads the decision prefix")
def build_prefix(domain_context):
    _run_builder(domain_context)


@then("the future event is absent from the FrameState")
def future_absent(domain_context):
    assert domain_context["frame_state"]["timestamp"] == 10.0
    assert domain_context["frame_state"]["events"] == []


@given("a player observation without possession evidence")
def observation_without_possession(domain_context):
    domain_context["events"] = []


@when("the FrameState builder creates schema v2")
def build_v2(domain_context):
    _run_builder(domain_context, schema="v2")


@then("possession state is unknown rather than false")
def possession_unknown(domain_context):
    player = domain_context["frame_state"]["players"][0]
    assert player["possession_state"] == "unknown"
    assert player["possession"] is False


class _FakeS3:
    def __init__(self):
        self.objects = {}
        self.etags = {}
        self.exceptions = types.SimpleNamespace(ClientError=ClientError)

    @staticmethod
    def _error(code):
        return ClientError({"Error": {"Code": code, "Message": code}}, "PutObject")

    def put_object(self, Bucket, Key, Body, **kwargs):
        if kwargs.get("IfNoneMatch") == "*" and Key in self.objects:
            raise self._error("PreconditionFailed")
        if "IfMatch" in kwargs and self.etags.get(Key) != kwargs["IfMatch"]:
            raise self._error("PreconditionFailed")
        body = bytes(Body)
        etag = '"' + hashlib.md5(body).hexdigest() + '"'
        self.objects[Key] = body
        self.etags[Key] = etag
        return {"ETag": etag}

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self._error("NoSuchKey")
        return {"ETag": self.etags[Key], "Body": types.SimpleNamespace(read=lambda: self.objects[Key])}


@given("a current pointer at revision r0001")
def current_pointer(domain_context):
    sys.path.insert(0, str(ROOT / "publish"))
    import pointer

    client = _FakeS3()
    body = pointer.pointer_body("synthetic-run", "r0001", "runs/synthetic/r0001", "a" * 64)
    pointer.put_pointer(client, "synthetic-bucket", pointer.POINTER_KEY, body, if_none_match="*")
    domain_context.update({"pointer": pointer, "s3": client, "pointer_before": body})


@given("a stale pointer ETag")
def stale_etag(domain_context):
    domain_context["stale_etag"] = hashlib.md5(b"stale").hexdigest()


@when("an update to revision r0002 is attempted")
def stale_update(domain_context):
    pointer = domain_context["pointer"]
    body = pointer.pointer_body("synthetic-run", "r0002", "runs/synthetic/r0002", "b" * 64)
    try:
        pointer.put_pointer(
            domain_context["s3"], "synthetic-bucket", pointer.POINTER_KEY, body,
            if_match=domain_context["stale_etag"],
        )
    except pointer.PointerConflict as exc:
        domain_context["pointer_error"] = exc


@then("the pointer update is rejected")
def update_rejected(domain_context):
    assert isinstance(domain_context.get("pointer_error"), domain_context["pointer"].PointerConflict)


@then("the current pointer remains revision r0001")
def pointer_unchanged(domain_context):
    pointer = domain_context["pointer"]
    body, _etag = pointer.get_pointer(domain_context["s3"], "synthetic-bucket")
    assert body == domain_context["pointer_before"]
    assert json.loads(body)["revision"] == "r0001"


def _synthetic_envelope():
    return {
        "schema": "window_race_envelope/v1",
        "envelope_id": "wr-domain-synthetic",
        "as_of": {"source_t_s": 10.0, "source_frame_index": 1000, "run_id": "synthetic"},
        "candidate_id": "pass@t0=10.0:track_H->track_R",
        "verdict": "robust_open",
        "assumption_spec_id": "pixel-broadcast-v1",
        "best_route_declared": False,
        "outputs": {"corridor_margin_s": [0.2, 0.6]},
        "missing_reasons": [],
        "evidence_refs": [
            {"type": "worldstate", "path": "synthetic/worldstate.jsonl", "sha256": "a" * 64},
            {"type": "defender_set", "track_ids": ["track_D"]},
            {"type": "corridor", "holder": "track_H", "target": "track_R",
             "points": [[0.0, 0.0], [1.0, 1.0]]},
        ],
    }


@given("a synthetic active claim with corridor defender evidence")
def active_corridor_claim(domain_context):
    sys.path.insert(0, str(ROOT / "claims"))
    import claim_graph

    graph = claim_graph.build_graph(
        {"schema": "window_race_bundle/v1", "envelopes": [_synthetic_envelope()],
         "episode_ref": {"episode_id": "synthetic-domain-bdd"}, "worldstate_source": {}},
        source_ref={"path": "synthetic/window_race.json", "sha256": "0" * 64},
    )
    domain_context.update({"claim_graph_module": claim_graph, "claim_graph": graph})


@when("the corridor defender evidence is removed")
def remove_corridor_evidence(domain_context):
    domain_context["withdrawn_graph"] = domain_context["claim_graph_module"].withdraw(
        domain_context["claim_graph"],
        {"type": "corridor_evidence_removal", "defender_track_ids": ["track_D"]},
    )


@then("the dependent scenario claim is withdrawn")
def scenario_withdrawn(domain_context):
    scenario = next(
        claim for claim in domain_context["withdrawn_graph"]["claims"]
        if claim["claim_id"] == "claim-scn-wr-domain-synthetic"
    )
    assert scenario["status"] == "withdrawn"
    assert "corridor_evidence_removal" in scenario["withdrawal_reason"]


@then("no withdrawn claim remains displayable")
def withdrawn_hidden(domain_context):
    withdrawn = [claim for claim in domain_context["withdrawn_graph"]["claims"]
                 if claim["status"] == "withdrawn"]
    assert withdrawn
    assert all(claim["display_policy"] == "hide" for claim in withdrawn)
