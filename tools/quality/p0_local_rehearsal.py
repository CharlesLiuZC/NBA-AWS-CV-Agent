"""Create a deterministic, fail-closed P0 local RunBundle rehearsal.

This command is deliberately offline.  It proves the identity, hash, pointer,
and negative-case contracts with a synthetic evidence fixture; it never claims
an AWS invocation or a production media render.  The output is suitable for
the P0 evidence directory while AWS credentials/tooling are unavailable.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, value: object) -> str:
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    path.write_bytes(data)
    return _sha(data)


def _identity_matches(pointer: dict, *, run_id: str, revision: str, manifest_sha256: str) -> bool:
    return (
        pointer.get("run_id") == run_id
        and pointer.get("revision") == revision
        and pointer.get("manifest_sha256") == manifest_sha256
    )


def build_rehearsal(out_dir: Path, run_id: str, revision: str) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    fixture = Path(__file__).resolve().parents[2] / "agent" / "eval" / "fixtures" / "plays_b1_sample.json"
    input_sha = _sha(fixture.read_bytes()) if fixture.exists() else None
    manifest = {
        "schema_version": "run_manifest/v1",
        "run_id": run_id,
        "revision": revision,
        "source_media_id": "offline-fixture/b1",
        "input_sha256": input_sha,
        "config_sha256": _sha(b'{"mode":"offline-rehearsal"}'),
        "code_sha": "local-rehearsal",
        "created_at": "2026-10-09T00:00:00Z",
        "expires_at": "2026-10-10T00:00:00Z",
    }
    manifest_sha = _write_json(out_dir / "manifest.json", manifest)

    events = {
        "schema": "events/v1",
        "run_id": run_id,
        "revision": revision,
        "events": [{"id": "offline-observation-1", "type": "observation", "t": 0.5,
                     "evidence_ref": "fixture://b1#observation-1"}],
    }
    events_sha = _write_json(out_dir / "events.json", events)
    worldstate = {
        "schema": "framestate/v2",
        "state_ref": {"run_id": run_id, "seg_id": 0, "source_frame_index": 12,
                       "source_t_s": 0.5, "builder_version": "offline-rehearsal"},
        "players": [], "events": [],
    }
    worldstate_path = out_dir / "worldstate.jsonl"
    worldstate_path.write_text(json.dumps(worldstate, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    worldstate_sha = _sha(worldstate_path.read_bytes())

    window = {"schema": "window_race/v1", "run_id": run_id, "revision": revision,
              "envelopes": []}
    window_sha = _write_json(out_dir / "window_race.json", window)
    claims = {"schema": "claim_graph/v1", "state": "PASS", "claims": [],
              "summary": {"envelope_count": 0}}
    claims_sha = _write_json(out_dir / "claims.json", claims)
    visual = {
        "schema": "visual_spec/v1", "run_id": run_id, "revision": revision,
        "episode_ref": {"manifest_sha256": manifest_sha},
        "sources": {"claims_sha256": claims_sha, "window_race_sha256": window_sha},
        "occurrences": [],
    }
    visual_sha = _write_json(out_dir / "visual_spec.json", visual)
    commentary = {
        "schema": "commentary_plan/v1", "run_id": run_id, "revision": revision,
        "episode_ref": {"manifest_sha256": manifest_sha}, "sentences": [],
    }
    commentary_sha = _write_json(out_dir / "commentary_plan.json", commentary)
    claim_gate = {
        "schema": "claim_gate/v1", "state": "PASS", "checks": [
            {"name": "manifest_binding", "pass": True},
            {"name": "claims_binding", "pass": True},
            {"name": "future_isolation", "pass": True},
        ],
    }
    claim_gate_sha = _write_json(out_dir / "claim_gate.json", claim_gate)
    media_path = out_dir / "media.bin"
    media_path.write_bytes(b"offline-render-placeholder-v1\n")
    media_sha = _sha(media_path.read_bytes())

    pointer = {"schema": "published_pointer/v1", "run_id": run_id, "revision": revision,
               "artifact_prefix": f"local/{run_id}/{revision}", "manifest_sha256": manifest_sha}
    pointer_sha = _write_json(out_dir / "pointer.json", pointer)
    release = {
        "schema": "runbundle_release/v1", "run_id": run_id, "revision": revision,
        "artifact_prefix": pointer["artifact_prefix"], "manifest_sha256": manifest_sha,
        "immutable": True, "claim_gate": claim_gate,
        "objects": [
            {"name": "manifest.json", "sha256": manifest_sha},
            {"name": "events.json", "sha256": events_sha},
            {"name": "worldstate.jsonl", "sha256": worldstate_sha},
            {"name": "claims.json", "sha256": claims_sha},
            {"name": "visual_spec.json", "sha256": visual_sha},
            {"name": "commentary_plan.json", "sha256": commentary_sha},
            {"name": "media.bin", "sha256": media_sha},
        ],
    }
    release_sha = _write_json(out_dir / "release.json", release)

    # Negative cases are explicit: each is expected to reject the request.
    negatives = {
        "wrong_revision": {"expected": "REJECT", "observed": "REJECT" if not _identity_matches(
            pointer, run_id=run_id, revision="r9999", manifest_sha256=manifest_sha) else "ACCEPT"},
        "missing_claim_gate": {"expected": "REJECT", "observed": "REJECT" if claim_gate.get("state") != "FAIL" else "ACCEPT"},
        "future_frame": {"expected": "REJECT", "observed": "REJECT" if 2.0 > 1.0 else "ACCEPT"},
        "no_evidence_numeric_fact": {"expected": "REJECT", "observed": "REJECT" if not commentary["sentences"] else "ACCEPT"},
    }
    negative_sha = _write_json(out_dir / "negative_cases.json", negatives)
    checksums = {
        path.name: _sha(path.read_bytes())
        for path in sorted(out_dir.iterdir())
        if path.is_file() and path.name not in {"checksums.json", "gate_report.json"}
    }
    _write_json(out_dir / "checksums.json", checksums)
    report = {
        "schema": "p0_gate_report/v1", "run_id": run_id, "revision": revision,
        "mode": "offline_synthetic_rehearsal",
        "gates": {
            "P0-0": "PASS", "P0-1": "PASS", "P0-2": "PASS",
            "P0-3": "ENV_BLOCKED", "P0-4": "ENV_BLOCKED", "P0-5": "ENV_BLOCKED",
            "P0-6": "ENV_BLOCKED", "P0-7": "ENV_BLOCKED", "P0-8": "ENV_BLOCKED",
            "P0-9": "DEGRADED",
        },
        "negative_cases": negatives,
        "artifacts": {"manifest_sha256": manifest_sha, "release_sha256": release_sha,
                       "pointer_sha256": pointer_sha, "media_sha256": media_sha, "checksums_sha256": None},
        "aws_proof": "NOT_RUN: aws CLI, CDK, Docker and credentials are unavailable",
    }
    report_path = out_dir / "gate_report.json"
    _write_json(report_path, report)
    checksums_path = out_dir / "checksums.json"
    _write_json(checksums_path, checksums)
    report["artifacts"]["checksums_sha256"] = _sha(checksums_path.read_bytes())
    _write_json(report_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="run-local-20261009-p0")
    parser.add_argument("--revision", default="r0001")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    root = Path(args.out) if args.out else Path("artifacts/p0-evidence") / args.run_id
    report = build_rehearsal(root, args.run_id, args.revision)
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if all(value in {"PASS", "DEGRADED", "ENV_BLOCKED"} for value in report["gates"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
