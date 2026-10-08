"""Compile safe Agent display choices using ONLY published ClaimGate-approved visuals.

The agent cannot submit geometry, create a claim, edit WorldState, or mint numbers.
It chooses IDs from an immutable, published overlay_evidence_bundle.v1. All real
image points were projected by upstream geometry with evidence and cut scope.
"""
from __future__ import annotations

import copy
from typing import Any, Mapping
from .renderer import VERSION, COORD_SPACE, validate_scene


def compile_directive(bundle: Mapping[str,Any], directive: Mapping[str,Any]) -> dict[str,Any]:
    if bundle.get("schema_version")!="overlay_evidence_bundle.v1":
        raise ValueError("requires overlay_evidence_bundle.v1")
    if bundle.get("claim_gate",{}).get("state")!="PASS":
        raise ValueError("cannot compile unpublished/failed ClaimGate bundle")
    claims=bundle.get("claims",[])
    by_id={c["claim_id"]:c for c in claims if c.get("status")=="PASS" and c.get("claim_id")}
    choices=directive.get("display_claim_ids",[])
    if not isinstance(choices,list) or len(choices)>6 or any(i not in by_id for i in choices):
        raise ValueError("Agent requested unknown, failed, or excessive claim ids")
    if not choices: raise ValueError("Agent must select at least one approved claim")
    focus=directive.get("highlight_player_ids",[])
    if not isinstance(focus,list) or len(focus)>5 or len(focus)!=len(set(focus)):
        raise ValueError("focus player ids invalid")
    if any(pid not in bundle.get("anchors",{}) for pid in focus):
        raise ValueError("Agent requested player absent from published anchors")
    if not isinstance(directive.get("occurrence_id"),str) or not directive.get("occurrence_id"):
        raise ValueError("occurrence_id is mandatory")
    approved=[]
    evidence_refs=[]
    for cid in choices:
        c=by_id[cid]
        refs=c.get("evidence_refs",[])
        if not refs:
            raise ValueError(f"claim {cid} has no evidence")
        evidence_refs+=refs
        for visual in c.get("allowed_visuals",[]):
            if not isinstance(visual,dict): continue
            v=copy.deepcopy(visual)
            v["claim_id"]=cid
            v["evidence_refs"]=copy.deepcopy(refs)
            approved.append(v)
    # Add visual emphasis only if its anchor is actually in the approved claim's scope.
    for pid in focus:
        supporting=next((by_id[cid] for cid in choices if pid in by_id[cid].get("entity_refs",[])),None)
        if supporting is None:
            raise ValueError(f"player {pid} is not covered by selected claims")
        cid=supporting["claim_id"]
        for kind in ("beam","halo"):
            approved.append({"id":f"focus-{kind}-{pid}","kind":kind,
                             "target":pid,"tone":"attack" if pid==focus[0] else "neutral",
                             "claim_id":cid,"evidence_refs":copy.deepcopy(supporting["evidence_refs"])})
    result={k:copy.deepcopy(bundle[k]) for k in ("run_id","revision","state_ref","frame","anchors","claim_gate")}
    result.update({"schema_version":VERSION,"coordinate_space":COORD_SPACE,
                   "occurrence_id":directive["occurrence_id"],"layers":approved})
    validate_scene(result)
    return result
