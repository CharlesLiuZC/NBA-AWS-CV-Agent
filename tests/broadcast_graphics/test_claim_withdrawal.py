from __future__ import annotations

import copy

from claims.claim_graph import withdraw


def _claim(claim_id: str, *, kind: str = "observed") -> dict:
    return {
        "schema": "claim/v1",
        "claim_id": claim_id,
        "kind": kind,
        "as_of": {"run_id": "run-a", "source_frame_index": 45, "source_t_s": 1.5},
        "actors": {"holder": "p1", "receiver": "p2", "defenders": ["d1"]},
        "evidence_refs": [{"type": "worldstate"}],
        "dependency_claim_ids": [],
        "assumptions": [],
        "allowed_visuals": ["holder_label", "corridor_band"],
        "allowed_phrases": ["p1→p2 稳定开放"],
        "forbidden_phrases": [],
        "status": "active",
        "withdrawal_reason": None,
        "display_policy": "show",
    }


def graph() -> dict:
    observed = _claim("claim-observed")
    defense = _claim("claim-defense")
    defense["actors"] = {"holder": None, "receiver": None, "defenders": ["d1"]}
    scenario = _claim("claim-scenario", kind="scenario")
    scenario.update({
        "dependency_claim_ids": ["claim-observed", "claim-defense"],
        "assumptions": ["assumption:spec-a"],
        "assumption_spec_id": "spec-a",
        "verdict": "robust_open",
        "best_route_declared": True,
        "evidence_refs": [{"type": "corridor", "holder": "p1", "target": "p2"}],
    })
    outcome = _claim("claim-future", kind="derived")
    outcome["evidence_refs"] = [{"type": "outcome", "post_t0": True}]
    official = _claim("claim-official", kind="official")
    official["evidence_refs"] = [{"type": "official", "join_key": "shot-1"}]
    return {
        "schema": "claim_graph/v1",
        "state": "PASS",
        "claims": [observed, defense, scenario, outcome, official],
        "official_layer": {"enabled": True, "state": "active"},
        "quarantine": [],
    }


def _by_id(value: dict) -> dict:
    return {claim["claim_id"]: claim for claim in value["claims"]}


def test_future_isolation_withdraws_only_illegal_post_t0_dependency():
    original = graph()
    changed = withdraw(original, {"type": "future_isolation", "post_t0_outcome": "missed"})
    assert _by_id(changed)["claim-future"]["status"] == "withdrawn"
    assert _by_id(changed)["claim-observed"]["status"] == "active"
    assert original == graph()  # pure function: caller input stays unchanged


def test_corridor_evidence_removal_withdraws_defense_and_transitive_scenario():
    changed = withdraw(graph(), {"type": "corridor_evidence_removal", "defender_track_ids": ["d1"]})
    claims = _by_id(changed)
    assert claims["claim-defense"]["status"] == "withdrawn"
    assert claims["claim-scenario"]["status"] == "withdrawn"
    assert claims["claim-scenario"]["display_policy"] == "hide"


def test_geometry_invalidation_at_cut_withdraws_geometry_claim():
    changed = withdraw(graph(), {"type": "geometry_invalidation", "cut_at_s": 1.5})
    assert _by_id(changed)["claim-scenario"]["status"] == "withdrawn"
    assert _by_id(changed)["claim-observed"]["status"] == "active"


def test_identity_masking_degrades_to_roles_without_leaking_identity():
    changed = withdraw(graph(), {"type": "identity_masking", "mask_track_ids": ["p2"]})
    scenario = _by_id(changed)["claim-scenario"]
    assert scenario["status"] == "degraded"
    assert scenario["display_policy"] == "show_with_limit"
    assert all("p2" not in phrase for phrase in scenario["allowed_phrases"])
    assert "p2" in scenario["forbidden_phrases"]


def test_assumption_perturbation_removes_robust_and_best_route_claims():
    changed = withdraw(graph(), {"type": "assumption_perturbation", "spec_id": "spec-a"})
    scenario = _by_id(changed)["claim-scenario"]
    assert scenario["status"] == "degraded"
    assert scenario["verdict"] == "indeterminate"
    assert scenario["best_route_declared"] is False
    assert all("稳定开放" not in phrase and "最佳路线" not in phrase for phrase in scenario["allowed_phrases"])


def test_official_join_ambiguity_withdraws_official_layer_and_quarantines_all_candidates():
    changed = withdraw(graph(), {
        "type": "official_join_ambiguity",
        "join_key": "shot-1",
        "packet_ids": ["packet-a", "packet-b"],
    })
    assert _by_id(changed)["claim-official"]["status"] == "withdrawn"
    assert changed["official_layer"]["enabled"] is False
    assert changed["quarantine"][0]["promoted"] is None
    assert changed["quarantine"][0]["packet_ids"] == ["packet-a", "packet-b"]


def test_withdrawal_is_deterministic_and_preserves_first_reason():
    baseline = graph()
    ablation = {"type": "corridor_evidence_removal", "defender_track_ids": ["d1"]}
    once = withdraw(baseline, ablation)
    twice = withdraw(once, ablation)
    assert once == twice
    assert copy.deepcopy(baseline) == baseline
