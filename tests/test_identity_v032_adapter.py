"""Tests for tools/riskfix/identity_v032_adapter.py.

Identity evidence gate adapter validated against the nba-cv-tools v0.3.2
contract (read-only archive tools/ext/NBAcv-py-tools/
nba-cv-tools-source-v032.zip, SHA256 90c61734...6447f). Pure pytest +
stdlib + tmp_path; fixtures follow the JSON style of AI_SPOT_CHECK.md.

Covers: full-field human confirmation; missing evidence_id / scope mismatch
rejection; forged reviewers (reviewer_kind=model or model-named) dropping to
unknown; spot-check bound violations; evidence expiry -> reconfirm_needed
with a high-priority queue row; revoke + replay of the same evidence_id;
cross shot/track/video scope enforcement; FileExistsError on existing
outputs; report <-> rows <-> queue count consistency; fixed UNVERIFIED
header; machine-only OCR scores capped at provisional; track gap clearing
evidence into a new segment; CLI roundtrip.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_RISKFIX = Path(__file__).resolve().parents[1] / "tools" / "riskfix"
sys.path.insert(0, str(TOOLS_RISKFIX))

import identity_v032_adapter as iva  # noqa: E402

PY = sys.executable
SCRIPT = TOOLS_RISKFIX / "identity_v032_adapter.py"

ROSTER = [
    {"player_id": "amen_thompson", "team": "HOU", "jersey_number": 1},
    {"player_id": "luka_doncic", "team": "DAL", "jersey_number": 77},
]


def human_review(**overrides):
    """Direct named-human review with every required field present."""
    item = {
        "type": "human_review",
        "reviewer_kind": "human",
        "reviewer": "person",
        "player_id": "amen_thompson",
        "timestamp": 0,
        "confirmed": True,
        "evidence_id": "audit-100",
    }
    item.update(overrides)
    return item


def assisted_review(**overrides):
    """AI-assisted review shaped exactly like the AI_SPOT_CHECK.md sample."""
    item = {
        "type": "human_review",
        "reviewer_kind": "ai_assisted",
        "reviewer": "vision_model",
        "human_reviewer": "实际抽检人",
        "player_id": "amen_thompson",
        "timestamp": 0,
        "evidence_id": "audit-001",
        "confirmed": True,
        "spot_check": {
            "approved": True,
            "passed": 3,
            "sampled": 3,
            "required": 3,
            "population": 30,
            "source": "实际抽检记录.json",
            "sampling_method": "random",
            "scope": {
                "video_id": "game-1",
                "shot_id": 0,
                "track_id": 1,
                "start_s": 0,
                "end_s": 10,
            },
        },
    }
    item.update(overrides)
    return item


def obs(t, evidence=None, **overrides):
    """Observation row in the AI_SPOT_CHECK.md shape."""
    row = {
        "timestamp": t,
        "video_id": "game-1",
        "shot_id": 0,
        "track_id": 1,
        "identity_evidence": evidence or [],
    }
    row.update(overrides)
    return row


def machine_obs(t, **overrides):
    """OCR-style machine row: team/jersey scores, no evidence_id."""
    row = {
        "timestamp": t,
        "video_id": "game-1",
        "shot_id": 0,
        "track_id": 1,
        "identity_evidence": [],
        "team": "HOU",
        "jersey_number": 1,
        "team_score": 0.9,
        "jersey_score": 0.9,
        "frame": int(t * 25),
    }
    row.update(overrides)
    return row


def write_jsonl(path: Path, rows) -> Path:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8",
    )
    return path


def write_roster(path: Path) -> Path:
    path.write_text(json.dumps(ROSTER, ensure_ascii=False), encoding="utf-8")
    return path


def run_gate(tmp_path: Path, rows, **kwargs):
    tracks = write_jsonl(tmp_path / "tracks.jsonl", rows)
    roster = write_roster(tmp_path / "roster.json")
    resolution = tmp_path / "out.jsonl"
    report = iva.run_identity_gate(
        tracks, roster, resolution, tmp_path / "out.report.json",
        tmp_path / "out.review_queue.jsonl", **kwargs,
    )
    lines = [
        json.loads(x)
        for x in resolution.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    queue = [
        json.loads(x)
        for x in (tmp_path / "out.review_queue.jsonl").read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    return report, lines, queue


# ----------------------------------------------------------------------
# 1. human confirmation with full fields
# ----------------------------------------------------------------------
def test_human_confirm_full_fields():
    gate = iva.IdentityGate(roster=ROSTER)
    res = gate.update(obs(0, [human_review()]), ROSTER)
    assert res["identity"] == "amen_thompson"
    assert res["identity_status"] == "human_confirmed"
    assert res["evidence_score"] == 1.0
    assert res["review_reasons"] == []
    entry = res["evidence"][0]
    assert entry["type"] == "human_review" and entry["evidence_id"] == "audit-100"


def test_missing_reviewer_kind_defaults_to_human_and_confirms():
    # reviewer_kind absent (v0.3.2 default) is treated as "human"
    item = human_review()
    del item["reviewer_kind"]
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity_status"] == "human_confirmed"


# ----------------------------------------------------------------------
# 2. missing evidence_id / scope mismatch -> rejected
# ----------------------------------------------------------------------
def test_missing_evidence_id_rejected():
    item = human_review()
    del item["evidence_id"]
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity"] == "unknown"
    assert res["identity_status"] != "human_confirmed"
    assert res["identity_status"] == "human_pending"
    assert "invalid_human_review_evidence" in res["review_reasons"]


@pytest.mark.parametrize(
    "field,value",
    [("video_id", "other"), ("shot_id", 1), ("track_id", 99)],
)
def test_scope_mismatch_rejected(field, value):
    res = iva.IdentityGate(roster=ROSTER).update(
        obs(0, [human_review(**{field: value})]), ROSTER
    )
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "human_pending"
    assert "identity_evidence_scope_mismatch" in res["review_reasons"]


# ----------------------------------------------------------------------
# 3. forged reviewers -> unknown
# ----------------------------------------------------------------------
def test_forged_reviewer_kind_model_rejected():
    res = iva.IdentityGate(roster=ROSTER).update(
        obs(0, [human_review(reviewer_kind="model", reviewer="super_ai")]), ROSTER
    )
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "unknown"
    assert "model_review_requires_human" in res["review_reasons"]


@pytest.mark.parametrize("name", ["ai_review_bot", "vision_model_v2", "zcode_visual_review"])
def test_forged_model_named_reviewer_on_human_path_rejected(name):
    res = iva.IdentityGate(roster=ROSTER).update(
        obs(0, [human_review(reviewer=name)]), ROSTER
    )
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "unknown"
    assert "model_review_requires_human" in res["review_reasons"]


# ----------------------------------------------------------------------
# 4. spot-check bounds
# ----------------------------------------------------------------------
def test_ai_assisted_full_spot_check_confirms():
    res = iva.IdentityGate(roster=ROSTER).update(
        obs(0, [assisted_review()]), ROSTER
    )
    assert res["identity"] == "amen_thompson"
    assert res["identity_status"] == "ai_confirmed_spot_checked"
    assert res["evidence_score"] == 0.98


@pytest.mark.parametrize(
    "changes",
    [
        {"passed": 4},          # passed > sampled
        {"sampled": 4},         # sampled > passed
        {"population": 2},      # required > population
        {"required": 0},
        {"approved": False},
        {"passed": True},       # non-int count
        {"source": " "},
    ],
)
def test_spot_check_out_of_bounds_rejected(changes):
    item = assisted_review()
    item["spot_check"].update(changes)
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity"] == "unknown"
    assert res["identity_status"] != "ai_confirmed_spot_checked"
    assert res["identity_status"] == "ai_assisted"  # pending, never confirmed
    assert "invalid_spot_check_approval" in res["review_reasons"]


def test_spot_check_human_reviewer_same_as_reviewer_rejected():
    item = assisted_review(human_reviewer="vision_model")
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "ai_assisted"


def test_spot_check_missing_scope_rejected():
    item = assisted_review()
    del item["spot_check"]
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "ai_assisted"


# ----------------------------------------------------------------------
# 5. expiry -> reconfirm_needed + queue
# ----------------------------------------------------------------------
def test_expiry_reconfirm_needed_and_queued_high_priority(tmp_path):
    # 1.5 s apart: below the 2 s track-gap threshold, beyond a 1 s lifetime
    rows = [obs(0, [human_review()]), obs(1.5)]
    report, lines, queue = run_gate(tmp_path, rows, max_human_duration=1.0)
    assert lines[0]["resolution"]["identity_status"] == "human_confirmed"
    second = lines[1]["resolution"]
    assert second["identity"] == "unknown"
    assert second["identity_status"] == "reconfirm_needed"
    assert "human_review_expired" in second["review_reasons"]
    queued = [q for q in queue if q["timestamp_s"] == 1.5]
    assert len(queued) == 1
    assert queued[0]["priority"] == "high"
    assert "human_review_expired" in queued[0]["reasons"]
    assert queued[0]["schema"] == "nba.review.v1"
    assert queued[0]["kind"] == "identity"


def test_default_lifetime_is_300_seconds():
    # gap checks disabled so only the 300 s evidence lifetime is exercised
    gate = iva.IdentityGate(roster=ROSTER, max_track_gap=None)
    assert gate.max_human_duration == 300.0
    gate.update(obs(0, [human_review()]), ROSTER)
    within = gate.update(obs(300), ROSTER)
    assert within["identity_status"] == "human_confirmed"
    after = gate.update(obs(300.5), ROSTER)
    assert after["identity"] == "unknown"
    assert after["identity_status"] == "reconfirm_needed"


# ----------------------------------------------------------------------
# 6. revoke + replay
# ----------------------------------------------------------------------
def test_revoke_then_replay_same_evidence_id_invalid():
    gate = iva.IdentityGate(roster=ROSTER)
    first = gate.update(obs(0, [human_review()]), ROSTER)
    assert first["identity_status"] == "human_confirmed"
    revoke = {
        "type": "human_review_revoke",
        "evidence_id": "audit-100",
        "reviewer": "person",
        "timestamp": 1,
    }
    second = gate.update(obs(1, [revoke]), ROSTER)
    assert second["identity"] == "unknown"
    assert second["identity_status"] == "reconfirm_needed"
    assert "human_review_revoked" in second["review_reasons"]
    replay = gate.update(obs(2, [human_review()]), ROSTER)
    assert replay["identity"] == "unknown"
    assert replay["identity_status"] == "reconfirm_needed"
    assert "revoked_evidence_replay" in replay["review_reasons"]
    # a fresh evidence_id with a real review time re-confirms
    fresh = gate.update(obs(3, [human_review(evidence_id="audit-101", timestamp=3)]), ROSTER)
    assert fresh["identity_status"] == "human_confirmed"


# ----------------------------------------------------------------------
# 7. cross shot/track/video scope
# ----------------------------------------------------------------------
@pytest.mark.parametrize("field,value", [("shot_id", 1), ("track_id", 2), ("video_id", "other")])
def test_ai_spot_check_does_not_cross_scope(field, value):
    item = assisted_review()
    item["spot_check"]["scope"][field] = value
    res = iva.IdentityGate(roster=ROSTER).update(obs(0, [item]), ROSTER)
    assert res["identity"] == "unknown"
    assert res["identity_status"] == "ai_assisted"
    assert "invalid_spot_check_approval" in res["review_reasons"]


def test_evidence_scoped_to_one_shot_does_not_confirm_another():
    gate = iva.IdentityGate(roster=ROSTER)
    first = gate.update(obs(0, [human_review()]), ROSTER)
    assert first["identity_status"] == "human_confirmed"
    # same track_id under a different shot is a separate identity scope;
    # a review explicitly scoped to shot 0 must not confirm it
    res = gate.update(
        {
            "timestamp": 1,
            "video_id": "game-1",
            "shot_id": 5,
            "track_id": 1,
            "identity_evidence": [human_review(shot_id=0)],
        },
        ROSTER,
    )
    assert res["identity"] == "unknown"
    assert "identity_evidence_scope_mismatch" in res["review_reasons"]


# ----------------------------------------------------------------------
# 8. existing outputs -> FileExistsError
# ----------------------------------------------------------------------
def test_existing_output_raises_file_exists_error(tmp_path):
    tracks = write_jsonl(tmp_path / "tracks.jsonl", [obs(0, [human_review()])])
    roster = write_roster(tmp_path / "roster.json")
    resolution = tmp_path / "out.jsonl"
    iva.run_identity_gate(
        tracks, roster, resolution,
        tmp_path / "out.report.json", tmp_path / "out.review_queue.jsonl",
    )
    with pytest.raises(FileExistsError):
        iva.run_identity_gate(
            tracks, roster, resolution,
            tmp_path / "out.report.json", tmp_path / "out.review_queue.jsonl",
        )
    # pre-existing report file alone is enough to refuse
    other = tmp_path / "out2.jsonl"
    (tmp_path / "pre.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError):
        iva.run_identity_gate(tracks, roster, other, tmp_path / "pre.json")


# ----------------------------------------------------------------------
# 9. report <-> rows <-> queue consistency
# ----------------------------------------------------------------------
def test_report_rows_and_queue_counts_consistent(tmp_path):
    rows = [
        obs(0, [assisted_review()]),
        obs(1),
        obs(2),
        machine_obs(10),
        machine_obs(11),
        machine_obs(12),
    ]
    report, lines, queue = run_gate(tmp_path, rows, max_human_duration=0.5)
    assert report["rows"] == len(lines) == 6
    assert report["review_items"] == len(queue)
    assert sum(report["status_counts"].values()) == report["rows"]
    reason_counts: dict[str, int] = {}
    for q in queue:
        for reason in q["reasons"]:
            reason_counts[reason] = reason_counts.get(reason, 0) + 1
    assert report["reason_counts"] == reason_counts
    assert lines[0]["resolution"]["identity_status"] == "ai_confirmed_spot_checked"
    assert lines[1]["resolution"]["identity_status"] == "reconfirm_needed"


# ----------------------------------------------------------------------
# 10. UNVERIFIED header
# ----------------------------------------------------------------------
def test_report_unverified_header(tmp_path):
    report, _, _ = run_gate(tmp_path, [obs(0, [human_review()])])
    assert report["identity_accuracy"] == "UNVERIFIED"
    assert report["gold_standard"] == "absent"
    assert report["contract"]["source_zip_sha256"] == iva.CONTRACT_ZIP_SHA256


# ----------------------------------------------------------------------
# machine-only OCR scores: provisional at best
# ----------------------------------------------------------------------
def test_machine_scores_only_provisional_never_confirmed(tmp_path):
    rows = [machine_obs(t) for t in (0, 1, 2)]
    report, lines, queue = run_gate(tmp_path, rows)
    # first two rows: below min_repeats -> unknown, queued for review
    for line in lines[:2]:
        res = line["resolution"]
        assert res["identity"] == "unknown"
        assert "insufficient_independent_observations" in res["review_reasons"]
    # third independent observation reaches provisional -- never confirmed
    final = lines[2]["resolution"]
    assert final["identity"] == "amen_thompson"
    assert final["identity_status"] == "provisional"
    assert final["score_calibrated"] is False
    for line in lines:
        res = line["resolution"]
        assert all(e.get("type") != "human_review" for e in res["evidence"])
        assert all("evidence_id" not in e for e in res["evidence"])
        assert res["identity_status"] not in ("human_confirmed", "ai_confirmed_spot_checked")
    assert report["status_counts"] == {"unknown": 2, "provisional": 1}
    assert len(queue) == 2  # only the two unknown rows are queued
    assert report["review_items"] == 2


def test_machine_scores_cannot_reconfirm_or_confirm_via_expiry(tmp_path):
    rows = [obs(0, [human_review()]), machine_obs(400)]
    report, lines, queue = run_gate(tmp_path, rows)
    assert lines[1]["resolution"]["identity_status"] == "reconfirm_needed"
    assert lines[1]["resolution"]["identity"] == "unknown"


# ----------------------------------------------------------------------
# track gap: evidence cleared, new segment
# ----------------------------------------------------------------------
def test_track_gap_clears_evidence_and_starts_new_segment():
    gate = iva.IdentityGate(roster=ROSTER)
    gate.update(obs(0, [human_review()]), ROSTER)
    after_gap = gate.update(obs(10), ROSTER)  # default gap threshold 2 s
    assert after_gap["identity"] == "unknown"
    assert after_gap["identity_status"] == "reconfirm_needed"
    assert after_gap["independent_observations"] == 0
    assert after_gap["evidence"] == []
    assert "track_gap_reconfirm" in after_gap["review_reasons"]
    # stale review timestamp from the previous segment cannot confirm
    stale = gate.update(obs(11, [human_review(timestamp=0)]), ROSTER)
    assert stale["identity"] == "unknown"
    # a genuinely new review in the new segment confirms again
    fresh = gate.update(obs(12, [human_review(evidence_id="audit-102", timestamp=12)]), ROSTER)
    assert fresh["identity_status"] == "human_confirmed"


# ----------------------------------------------------------------------
# resolution JSONL shape: flattened status + preserved input
# ----------------------------------------------------------------------
def test_resolution_line_flattens_status_and_preserves_input(tmp_path):
    report, lines, _ = run_gate(tmp_path, [obs(0, [human_review()], frame=7)])
    line = lines[0]
    assert line["resolution"]["identity_status"] == "human_confirmed"
    assert line["identity_status"] == "human_confirmed"
    assert line["input"]["video_id"] == "game-1"
    assert line["input"]["identity_evidence"][0]["evidence_id"] == "audit-100"


# ----------------------------------------------------------------------
# CLI roundtrip
# ----------------------------------------------------------------------
def test_cli_roundtrip_and_refuses_overwrite(tmp_path):
    tracks = write_jsonl(tmp_path / "tracks.jsonl", [obs(0, [assisted_review()]), obs(1)])
    roster = write_roster(tmp_path / "roster.json")
    out = tmp_path / "cli.jsonl"
    proc = subprocess.run(
        [PY, str(SCRIPT), "identity", str(tracks), str(roster), str(out),
         "--max-human-duration", "0.5"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["identity_accuracy"] == "UNVERIFIED"
    assert (tmp_path / "cli.report.json").exists()
    assert (tmp_path / "cli.review_queue.jsonl").exists()
    again = subprocess.run(
        [PY, str(SCRIPT), "identity", str(tracks), str(roster), str(out)],
        capture_output=True, text=True,
    )
    assert again.returncode == 2
    assert "Output exists" in again.stderr
