"""Synthetic ClaimGraph withdrawal contracts.

These fixtures exercise graph logic without pretending that the absent frozen
episode bundle exists.  All ids, geometry and packet references are synthetic.
"""

from __future__ import annotations

import copy
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "claims"))

import claim_graph as cg  # noqa: E402


def _env(env_id="wr-synthetic", t0=100.0, frame=100000, verdict="robust_open"):
    return {
        "schema": "window_race_envelope/v1",
        "envelope_id": env_id,
        "as_of": {"source_t_s": t0, "source_frame_index": frame, "run_id": "synthetic"},
        "candidate_id": f"pass@t0={t0}:track_H->track_R",
        "verdict": verdict,
        "assumption_spec_id": "pixel-broadcast-v1",
        "best_route_declared": False,
        "outputs": {"corridor_margin_s": [0.2, 0.6]},
        "missing_reasons": [],
        "evidence_refs": [
            {"type": "worldstate", "path": "synthetic/worldstate.jsonl", "sha256": "a" * 64,
             "prefix_frame_ids": [1, 2], "t0_frame_id": frame},
            {"type": "assumption_spec", "id": "pixel-broadcast-v1"},
            {"type": "defender_set", "track_ids": ["track_D"]},
            {"type": "corridor", "holder": "track_H", "target": "track_R",
             "points": [[0.0, 0.0], [1.0, 1.0]]},
        ],
    }


def _graph(*envelopes):
    return cg.build_graph(
        {"schema": "window_race_bundle/v1", "envelopes": list(envelopes),
         "episode_ref": {"episode_id": "synthetic-only"}, "worldstate_source": {}},
        source_ref={"path": "synthetic/window_race.json", "sha256": "0" * 64},
    )


def _claim(graph, claim_id):
    return next(claim for claim in graph["claims"] if claim["claim_id"] == claim_id)


def _aux(claim_id, kind, evidence_type, **evidence):
    return {
        "schema": cg.CLAIM_SCHEMA,
        "claim_id": claim_id,
        "kind": kind,
        "as_of": {"source_t_s": 100.0, "source_frame_index": 100000},
        "source_envelope_id": None,
        "actors": {},
        "evidence_refs": [{"type": evidence_type, **evidence}],
        "dependency_claim_ids": [],
        "assumptions": [],
        "text_template_id": "synthetic.aux",
        "allowed_visuals": [],
        "allowed_phrases": ["synthetic auxiliary claim"],
        "forbidden_phrases": list(cg.FORBIDDEN_BASE),
        "status": "active",
        "withdrawal_reason": None,
        "display_policy": "show",
    }


def test_synthetic_corridor_removal_withdraws_only_dependent_claims():
    graph = _graph(_env())
    changed = cg.withdraw(graph, {
        "type": "corridor_evidence_removal",
        "defender_track_ids": ["track_D"],
    })
    assert _claim(changed, "claim-scn-wr-synthetic")["status"] == "withdrawn"
    assert _claim(changed, "claim-obs-defense-100000")["status"] == "withdrawn"
    assert _claim(changed, "claim-obs-possessor-100000")["status"] == "active"
    assert _claim(changed, "claim-scn-wr-synthetic")["display_policy"] == "hide"


def test_synthetic_future_and_geometry_withdrawal_respect_time_dependencies():
    graph = _graph(
        _env("wr-before", t0=50.0, frame=50000),
        _env("wr-after", t0=100.0, frame=100000),
    )
    with_outcome = copy.deepcopy(graph)
    with_outcome["claims"].append(_aux(
        "claim-post-outcome", "derived", "outcome", packet_id="post-t0-result"
    ))
    future = cg.withdraw(with_outcome, {"type": "future_isolation", "post_t0_outcome": "missed"})
    assert _claim(future, "claim-post-outcome")["status"] == "withdrawn"
    assert _claim(future, "claim-scn-wr-before")["status"] == "active"

    geometry = cg.withdraw(graph, {"type": "geometry_invalidation", "cut_at_s": 75.0})
    assert _claim(geometry, "claim-scn-wr-before")["status"] == "active"
    assert _claim(geometry, "claim-scn-wr-after")["status"] == "withdrawn"


def test_synthetic_identity_and_assumption_changes_degrade_without_inventing_identity():
    graph = _graph(_env())
    identity = cg.withdraw(graph, {
        "type": "identity_masking",
        "mask_track_ids": ["track_R", "track_D"],
    })
    scenario = _claim(identity, "claim-scn-wr-synthetic")
    assert scenario["status"] == "degraded"
    assert set(["track_R", "track_D"]) <= set(scenario["forbidden_phrases"])
    assert not any(track in phrase for track in ("track_R", "track_D")
                   for phrase in scenario["allowed_phrases"])

    perturbed = cg.withdraw(graph, {
        "type": "assumption_perturbation",
        "spec_id": "pixel-broadcast-v1",
        "scenario_ranges": cg.PERTURB_RANGES_DEFAULT,
    })
    scenario = _claim(perturbed, "claim-scn-wr-synthetic")
    assert scenario["status"] == "degraded"
    assert scenario["verdict"] == "indeterminate"
    assert scenario["display_policy"] == "show_with_limit"


def test_synthetic_official_ambiguity_quarantines_all_candidates():
    graph = _graph(_env())
    graph["claims"].extend([
        _aux("claim-official-a", "official", "official_packet",
             packet_id="pkt-A", join_key="occ-synthetic"),
        _aux("claim-official-b", "official", "official_packet",
             packet_id="pkt-B", join_key="occ-synthetic"),
    ])
    changed = cg.withdraw(graph, {
        "type": "official_join_ambiguity",
        "packet_ids": ["pkt-A", "pkt-B"],
        "join_key": "occ-synthetic",
    })
    assert _claim(changed, "claim-official-a")["status"] == "withdrawn"
    assert _claim(changed, "claim-official-b")["status"] == "withdrawn"
    assert changed["official_layer"]["enabled"] is False
    assert changed["quarantine"][0]["promoted"] is None
