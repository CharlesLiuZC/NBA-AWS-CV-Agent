"""Identity evidence gate adapter for the nba-cv-tools v0.3.2 contract.

Contract-compatible *validation layer* (re-implemented, not copied) built from a
read-only inspection of the teammate tool archive:

    tools/ext/NBAcv-py-tools/nba-cv-tools-source-v032.zip
    SHA256 90c617347cee720170520e0472cbbf64228e8b5945a9cee95b2acf6ccbe6447f

Contract excerpts that this adapter enforces (identity_evidence.py,
AI_SPOT_CHECK.md, README.md, pyproject.toml of v0.3.2):

* identity status vocabulary: unknown / human_pending / provisional /
  ai_assisted / ai_confirmed_spot_checked / human_confirmed / reconfirm_needed.
  v0.3.2 core emits unknown / provisional / ai_confirmed_spot_checked /
  human_confirmed / reconfirm_needed; ``human_pending`` and ``ai_assisted``
  are adapter-side *pending* states (identity stays ``unknown``) meaning
  "review intent present but evidence incomplete" -- they never confirm.
* spot-check gate (ai_assisted): fields evidence_id / human_reviewer /
  reviewer (non-empty strings, human_reviewer != reviewer), counts must be
  strict ints with 0 < required <= passed == sampled <= population,
  approved is True, non-empty source + sampling_method, scope carries
  video_id/shot_id/track_id equal to the observation and
  start_s <= timestamp <= end_s. Anything else -> not confirmed.
* evidence lifecycle: human evidence lives at most max_human_duration
  (default 300 s); expiry or revoke or track gap (default 2 s) leaves
  identity=unknown with identity_status=reconfirm_needed and a high priority
  review-queue row. human_review_revoke is keyed by evidence_id; replaying a
  revoked evidence_id never re-confirms. Track gap clears stored evidence and
  starts a new segment (re-entry = new segment).
* outputs: resolution JSONL (each line: flattened resolution fields +
  ``resolution`` dict + preserved ``input``), report JSON (reason_counts,
  status_counts, fixed ``identity_accuracy: UNVERIFIED`` because no
  independent gold standard is consumed), review-queue JSONL with schema
  nba.review.v1 (kind/source_file/frame/track_id/timestamp_s/status/
  priority/reasons). Existing target files are never overwritten
  (FileExistsError), mirroring the v0.3.2 no-clobber rule.

Repo-side strictness on top of the upstream contract (documented deltas):

* human_confirmed additionally requires a non-empty ``evidence_id`` (upstream
  only requires it for revoke/ai_assisted paths);
* a reviewer whose name contains vision_model / ai_review /
  zcode_visual_review, or reviewer_kind == "model", can never produce
  human_confirmed; with reviewer_kind == "ai_assisted" such a name may only
  pass through a complete spot check backed by a named distinct human;
* machine scores (team_score / jersey_score OCR-style rows without
  evidence_id) can only ever yield ``provisional`` candidates.

Pure standard library; side-effect free at import; never touches tools/ext.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ADAPTER_VERSION = "0.3.2-riskfix.1"
V032_TOOL_VERSION = "0.3.2"

#: Read-only contract source (for provenance in reports only).
CONTRACT_ZIP = "tools/ext/NBAcv-py-tools/nba-cv-tools-source-v032.zip"
CONTRACT_ZIP_SHA256 = (
    "90c617347cee720170520e0472cbbf64228e8b5945a9cee95b2acf6ccbe6447f"
)

#: Full status vocabulary implemented by this gate.
IDENTITY_STATUSES = (
    "unknown",
    "human_pending",
    "provisional",
    "ai_assisted",
    "ai_confirmed_spot_checked",
    "human_confirmed",
    "reconfirm_needed",
)

#: Emitted identity_status values (pending states keep identity unknown).
EMITTED_STATUSES = (
    "unknown",
    "human_pending",
    "provisional",
    "ai_assisted",
    "ai_confirmed_spot_checked",
    "human_confirmed",
    "reconfirm_needed",
)

REVIEW_QUEUE_SCHEMA = "nba.review.v1"
RESOLUTION_LINE_SCHEMA = "nba.identity.v2"  # row shape compatible with v0.3.2
REPORT_SCHEMA = "nba.identity_report.v032_adapter"

DEFAULT_MAX_HUMAN_DURATION = 300.0
DEFAULT_MAX_TRACK_GAP = 2.0
DEFAULT_MIN_CONFIDENCE = 0.8
DEFAULT_MIN_TEAM = 0.8
DEFAULT_MIN_JERSEY = 0.8
DEFAULT_MIN_REPEATS = 3
DEFAULT_MIN_INTERVAL = 0.25

#: Substring markers for model/forged reviewers (upstream exact-match list,
#: matched here by substring per repo ruling 2026-10-08).
MODEL_REVIEWER_MARKERS = ("zcode_visual_review", "vision_model", "ai_review")

_SPOT_COUNT_FIELDS = ("passed", "required", "sampled", "population")
_SPOT_TEXT_FIELDS = ("source", "sampling_method")
_SPOT_SCOPE_KEYS = ("track_id", "shot_id", "video_id")


def _reject_constants(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant not allowed: {value}")


def canonical_number(value):
    """Normalize a jersey number to a 0..99 string (v0.3.2 semantics)."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if text == "00":
        return "00"
    try:
        number = float(text)
    except (ValueError, TypeError):
        return None
    if not math.isfinite(number) or number != int(number) or not 0 <= number <= 99:
        return None
    return str(int(number))


def _score(value) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(value):
        return 0.0
    return max(0.0, min(0.999, value))


def _is_finite_number(value) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def _is_model_reviewer(reviewer, reviewer_kind) -> bool:
    """True when the reviewer identity is a model / forged per repo ruling."""
    if reviewer_kind == "model":
        return True
    return isinstance(reviewer, str) and any(
        marker in reviewer.lower() for marker in MODEL_REVIEWER_MARKERS
    )


class IdentityGate:
    """Stateful per-(video_id, track_id, shot_id) identity evidence gate.

    Transition summary (identity in parentheses when it stays ``unknown``):

    * unknown -> human_confirmed: reviewer_kind "human" (default), named
      reviewer, non-empty evidence_id, exact scope, confirmed=True, roster
      player, review time inside the current segment and lifetime.
    * unknown -> ai_confirmed_spot_checked: reviewer_kind "ai_assisted" plus
      a complete, in-scope, all-passed spot check with a distinct named human.
    * unknown -> provisional: accumulated machine team/jersey observations
      (roster match + thresholds + independence + min repeats).
    * unknown -> human_pending / ai_assisted: review intent present but the
      evidence is incomplete (identity stays unknown).
    * confirmed -> reconfirm_needed (identity back to unknown): evidence
      expiry (default 300 s), human_review_revoke by evidence_id, or track
      gap (default 2 s) which also clears stored evidence for a new segment.
    * reviewer_kind "model" or model-named reviewer on the human path: always
      unknown with reason ``model_review_requires_human``.
    """

    def __init__(
        self,
        roster=None,
        *,
        min_team=DEFAULT_MIN_TEAM,
        min_jersey=DEFAULT_MIN_JERSEY,
        min_repeats=DEFAULT_MIN_REPEATS,
        min_interval=DEFAULT_MIN_INTERVAL,
        min_confidence=DEFAULT_MIN_CONFIDENCE,
        max_human_duration=DEFAULT_MAX_HUMAN_DURATION,
        max_track_gap=DEFAULT_MAX_TRACK_GAP,
    ):
        self.gallery = []  # kept for signature parity; appearance is cue-only upstream
        self.min_team = float(min_team)
        self.min_jersey = float(min_jersey)
        self.min_repeats = max(2, int(min_repeats))
        self.min_interval = max(0.001, float(min_interval))
        if not _is_finite_number(min_confidence) or not 0 <= min_confidence <= 1:
            raise ValueError("min_confidence must be finite in [0, 1]")
        self.min_confidence = float(min_confidence)
        if max_human_duration is not None and (
            not _is_finite_number(max_human_duration) or max_human_duration <= 0
        ):
            raise ValueError("max_human_duration must be positive or None")
        self.max_human_duration = max_human_duration
        if max_track_gap is not None and (
            not _is_finite_number(max_track_gap) or max_track_gap <= 0
        ):
            raise ValueError("max_track_gap must be positive or None")
        self.max_track_gap = max_track_gap
        self._evidence = defaultdict(list)
        self._last_seen = {}
        self._segment_start = {}
        self._revoked = defaultdict(set)
        self._reconfirm = defaultdict(set)
        self._results = {}
        self._roster = list(roster or [])

    # ------------------------------------------------------------------
    # spot-check contract (AI_SPOT_CHECK.md)
    # ------------------------------------------------------------------
    def valid_spot_check(self, item, obs) -> bool:
        """Structural spot-check validation; never authenticates a signer."""
        spot = item.get("spot_check")
        if not isinstance(spot, dict):
            return False
        for field in ("evidence_id", "human_reviewer", "reviewer"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                return False
        if item["human_reviewer"].strip() == item["reviewer"].strip():
            return False
        counts = [spot.get(k) for k in _SPOT_COUNT_FIELDS]
        if any(type(v) is not int for v in counts):
            return False
        passed, required, sampled, population = counts
        if not 0 < required <= passed == sampled <= population:
            return False
        if spot.get("approved") is not True:
            return False
        if any(
            not isinstance(spot.get(k), str) or not spot[k].strip()
            for k in _SPOT_TEXT_FIELDS
        ):
            return False
        scope = spot.get("scope")
        if not isinstance(scope, dict):
            return False
        start, end = scope.get("start_s"), scope.get("end_s")
        if not all(_is_finite_number(v) for v in (start, end)):
            return False
        if not 0 <= start <= obs["timestamp"] <= end:
            return False
        return all(
            k in scope and k in obs and scope[k] == obs[k] for k in _SPOT_SCOPE_KEYS
        )

    # ------------------------------------------------------------------
    # main state transition
    # ------------------------------------------------------------------
    def update(self, obs, roster=None):
        ts = obs.get("timestamp")
        if not _is_finite_number(ts) or ts < 0:
            raise ValueError("timestamp must be finite nonnegative seconds")
        tid = obs.get("track_id")
        if tid is None:
            raise ValueError("track_id is required")
        shot = obs.get("shot_id", 0)
        video = obs.get("video_id")
        if roster is None:
            roster = self._roster
        if not isinstance(roster, list) or any(
            not isinstance(p, dict) for p in roster
        ):
            raise ValueError("roster must be an array of objects")
        self._roster = roster

        key = (video, tid, shot)
        evidence = self._evidence[key]
        previous_ts = self._last_seen.get(key, -math.inf)
        if ts < previous_ts:
            raise ValueError("Track observations must be chronological")
        if (
            self.max_track_gap is not None
            and previous_ts > -math.inf
            and ts - previous_ts > self.max_track_gap
        ):
            if any(e.get("type") == "human_review" for e in evidence):
                self._reconfirm[key].add("track_gap_reconfirm")
            evidence.clear()
            self._segment_start[key] = ts
        self._last_seen[key] = ts

        reasons: list[str] = []
        entries = obs.get("identity_evidence") or []
        if not isinstance(entries, list):
            raise ValueError("identity_evidence must be an array")
        revoked = self._revoked[key]

        # -- revocations (valid ones permanently blacklist an evidence_id) --
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("identity_evidence entries must be objects")
            if item.get("type") == "human_review_revoke":
                rt, rid = item.get("timestamp"), item.get("evidence_id")
                if (
                    isinstance(rid, str)
                    and rid.strip()
                    and isinstance(item.get("reviewer"), str)
                    and item["reviewer"].strip()
                    and _is_finite_number(rt)
                    and 0 <= rt <= ts
                ):
                    revoked.add(rid)
                    self._reconfirm[key].add("human_review_revoked")
                    reasons.append("human_review_revoked")
                else:
                    reasons.append("invalid_human_review_revocation")

        # -- expire / drop no-longer-valid stored human evidence --
        for e in evidence:
            if e.get("type") != "human_review":
                continue
            if (
                self.max_human_duration is not None
                and ts - e["timestamp"] > self.max_human_duration
            ):
                self._reconfirm[key].add("human_review_expired")
            if e.get("reviewer_kind") == "ai_assisted" and not self.valid_spot_check(
                e, obs
            ):
                self._reconfirm[key].add("spot_check_scope_ended")
        evidence[:] = [
            e
            for e in evidence
            if e.get("type") != "human_review"
            or (
                e.get("evidence_id") not in revoked
                and (
                    self.max_human_duration is None
                    or ts - e["timestamp"] <= self.max_human_duration
                )
                and (
                    e.get("reviewer_kind") != "ai_assisted"
                    or self.valid_spot_check(e, obs)
                )
            )
        ]
        human = [
            e
            for e in evidence
            if e.get("type") == "human_review"
            and e.get("evidence_id") not in revoked
            and (
                self.max_human_duration is None
                or ts - e.get("timestamp", ts) <= self.max_human_duration
            )
        ]

        pending_human = False
        pending_ai = False

        # -- incoming human_review items --
        for item in entries:
            if item.get("type") != "human_review":
                continue
            reviewer, pid, hts = (
                item.get("reviewer"),
                item.get("player_id"),
                item.get("timestamp"),
            )
            rid = item.get("evidence_id")
            kind = item.get("reviewer_kind", "human")
            if isinstance(rid, str) and rid and rid in revoked:
                reasons.append("revoked_evidence_replay")
                continue
            forged = _is_model_reviewer(reviewer, kind)
            ai_assisted = kind == "ai_assisted"
            ai_valid = ai_assisted and self.valid_spot_check(item, obs)
            if kind == "model":
                reasons.append("model_review_requires_human")
                continue
            if forged and kind == "human":
                # model-named reviewer can never confirm on the human path
                reasons.append("model_review_requires_human")
                continue
            if ai_assisted and not ai_valid:
                reasons.append("invalid_spot_check_approval")
                pending_ai = True
                continue
            item_shot = item.get("shot_id", shot)
            item_video = item.get("video_id", video)
            item_track = item.get("track_id", tid)
            if item_shot != shot or item_video != video or item_track != tid:
                reasons.append("identity_evidence_scope_mismatch")
                if ai_assisted:
                    pending_ai = True
                else:
                    pending_human = True
                continue
            confirmed = (
                item.get("confirmed") is True
                and isinstance(reviewer, str)
                and reviewer.strip()
                and reviewer.strip().lower() != "unknown"
                and pid not in (None, "", "unknown")
                and any(p.get("player_id") == pid for p in roster)
                and _is_finite_number(hts)
                and self._segment_start.get(key, 0.0) <= hts <= ts
                and (
                    self.max_human_duration is None
                    or ts - hts <= self.max_human_duration
                )
                # adapter-strict: human confirmation requires evidence_id
                and isinstance(rid, str)
                and rid.strip()
                and (not ai_assisted or ai_valid)
            )
            if confirmed:
                entry = dict(
                    type="human_review",
                    reviewer=reviewer.strip(),
                    reviewer_kind=kind,
                    human_reviewer=item.get("human_reviewer"),
                    spot_check=item.get("spot_check"),
                    player_id=pid,
                    timestamp=hts,
                    confirmed=True,
                    source=item.get("source", "human_review"),
                    evidence_id=rid,
                )
                entry = copy.deepcopy(entry)
                if entry not in human:
                    human.append(entry)
                    evidence.append(entry)
            else:
                reasons.append("invalid_human_review_evidence")
                if ai_assisted:
                    pending_ai = True
                else:
                    pending_human = True

        # -- machine team/jersey observations (never carry evidence_id) --
        team = str(obs.get("team") or "").strip().upper()
        number = canonical_number(obs.get("jersey_number"))
        tc, jc = _score(obs.get("team_score")), _score(obs.get("jersey_score"))
        matches = [
            p
            for p in self._roster
            if team
            and number is not None
            and str(p.get("team") or "").strip().upper() == team
            and canonical_number(p.get("jersey_number")) == number
            and p.get("player_id") not in (None, "", "unknown")
        ]
        independent = not any(
            abs(e["timestamp"] - ts) < self.min_interval
            for e in evidence
            if e.get("type") != "human_review"
        )
        if len(matches) > 1:
            reasons.append("ambiguous_roster_match")
        if len(matches) == 1 and any(
            e.get("player_id") != matches[0]["player_id"]
            for e in evidence
            if e.get("type") != "human_review"
        ):
            reasons.append("conflicting_identity_evidence")
        if (
            len(matches) == 1
            and tc >= self.min_team
            and jc >= self.min_jersey
            and independent
        ):
            evidence.append(
                dict(
                    timestamp=ts,
                    player_id=matches[0]["player_id"],
                    weight=min(tc, jc),
                    team=team,
                    jersey_number=str(number),
                    source=obs.get("evidence_source", "unspecified_team_jersey"),
                    frame=obs.get("frame"),
                    kind="machine_team_jersey",
                )
            )

        groups = defaultdict(list)
        for e in evidence:
            if e.get("type") != "human_review":
                groups[e["player_id"]].append(e)

        identity, score, status = "unknown", 0.0, "unknown"
        if human:
            pids = {e["player_id"] for e in human}
            if len(pids) == 1:
                identity = next(iter(pids))
                ai = any(e.get("reviewer_kind") == "ai_assisted" for e in human)
                score = 0.98 if ai else 1.0
                status = "ai_confirmed_spot_checked" if ai else "human_confirmed"
            else:
                reasons.append("conflicting_human_review_evidence")
        if len(groups) > 1:
            reasons.append("conflicting_identity_evidence")
        elif groups and not human:
            pid, machine_rows = next(iter(groups.items()))
            team_score = sum(e["weight"] for e in machine_rows) / len(machine_rows)
            score = min(0.99, team_score * min(1, len(machine_rows) / self.min_repeats))
            if (
                identity == "unknown"
                and len(machine_rows) >= self.min_repeats
                and not reasons
                and score >= self.min_confidence
            ):
                identity = pid
                status = "provisional"

        if human and identity != "unknown":
            self._reconfirm[key].clear()
        if identity == "unknown":
            if self._reconfirm[key]:
                status = "reconfirm_needed"
                reasons.extend(sorted(self._reconfirm[key]))
            elif pending_ai:
                status = "ai_assisted"
            elif pending_human:
                status = "human_pending"
            if not groups:
                if not team:
                    reasons.append("missing_team_evidence")
                if number is None:
                    reasons.append("missing_jersey_evidence")
                if team and number is not None:
                    if tc < self.min_team or jc < self.min_jersey:
                        reasons.append("low_team_or_jersey_score")
                    elif not matches:
                        reasons.append("no_valid_roster_match")
            elif len(groups) == 1:
                machine_rows = next(iter(groups.values()))
                if len(machine_rows) < self.min_repeats:
                    reasons.append("insufficient_independent_observations")
                elif score < self.min_confidence:
                    reasons.append("below_identity_threshold")
            if not reasons:
                reasons.append("no_usable_identity_evidence")

        candidates = [
            dict(
                player_id=pid,
                score=round(sum(e["weight"] for e in rows) / len(rows), 4),
                basis="team_jersey",
                observations=len(rows),
            )
            for pid, rows in groups.items()
        ]
        result = dict(
            schema=RESOLUTION_LINE_SCHEMA,
            video_id=video,
            frame=obs.get("frame"),
            track_id=tid,
            shot_id=shot,
            timestamp=ts,
            identity=identity,
            identity_status=status,
            evidence_score=round(score, 4),
            score_calibrated=False,
            independent_observations=sum(len(v) for v in groups.values()),
            evidence=copy.deepcopy(evidence),
            candidates=copy.deepcopy(
                sorted(candidates, key=lambda c: c["score"], reverse=True)
            ),
            review_reasons=list(dict.fromkeys(reasons)),
        )
        self._results[key] = copy.deepcopy(result)
        return result


# ----------------------------------------------------------------------
# artifact runner
# ----------------------------------------------------------------------
def _read_observation_rows(path: Path) -> list:
    text = path.read_text(encoding="utf-8-sig")
    rows = [
        json.loads(line, parse_constant=_reject_constants)
        for line in text.splitlines()
        if line.strip()
    ]
    if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
        raise ValueError("observation rows must be JSON objects (JSONL)")
    return rows


def _queue_row(resolution, source_file) -> dict:
    return dict(
        kind="identity",
        source_file=source_file,
        frame=resolution.get("frame"),
        track_id=resolution.get("track_id"),
        video_id=resolution.get("video_id"),
        shot_id=resolution.get("shot_id"),
        timestamp_s=resolution.get("timestamp"),
        status=resolution["identity_status"],
        priority="high" if resolution["identity_status"] == "reconfirm_needed" else "normal",
        reasons=list(resolution["review_reasons"]),
    )


def _self_check(flat, queue_rows, report):
    """Fail fast on any inconsistency between rows / queue / report.

    Invariants: row/queue/reason counts agree; statuses stay in the emitted
    vocabulary; reconfirm rows keep identity unknown; a confirmed status
    requires structurally valid human_review evidence; machine-only rows
    (OCR-style team/jersey scores without evidence_id) can never confirm.
    """
    assert report["rows"] == len(flat), "report row count must match resolution rows"
    assert report["review_items"] == len(queue_rows), (
        "report review_items must match review-queue lines"
    )
    reason_counter = Counter(r for q in queue_rows for r in q["reasons"])
    assert report["reason_counts"] == dict(reason_counter), (
        "report reason_counts must match review-queue reasons"
    )
    for res in flat:
        assert res["identity_status"] in EMITTED_STATUSES
        if res["identity_status"] == "provisional":
            assert res["identity"] != "unknown"
        if res["identity_status"] == "reconfirm_needed":
            assert res["identity"] == "unknown"
        human_entries = [e for e in res["evidence"] if e.get("type") == "human_review"]
        if res["identity_status"] in ("human_confirmed", "ai_confirmed_spot_checked"):
            assert res["identity"] != "unknown"
            assert human_entries, "confirmed status requires human_review evidence"
            if res["identity_status"] == "human_confirmed":
                for e in human_entries:
                    assert e.get("reviewer_kind") == "human"
                    assert not _is_model_reviewer(e.get("reviewer"), "human")
                    assert (
                        isinstance(e.get("evidence_id"), str)
                        and e["evidence_id"].strip()
                    )
            else:
                assert any(
                    e.get("reviewer_kind") == "ai_assisted" for e in human_entries
                )
        elif not human_entries:
            # machine-only rows can never reach a confirmed status
            assert res["identity_status"] not in (
                "human_confirmed",
                "ai_confirmed_spot_checked",
            )
        for e in res["evidence"]:
            if e.get("type") != "human_review":
                # machine scores never masquerade as evidence-backed review
                assert "evidence_id" not in e
    assert report["identity_accuracy"] == "UNVERIFIED"


def _verify_artifacts(resolution_path, report_path, queue_path, report):
    """Re-read the three artifacts and assert the counts still agree."""
    rows = [line for line in resolution_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == report["rows"], "resolution JSONL line count drifted"
    queue_lines = [line for line in queue_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(queue_lines) == report["review_items"], "review queue line count drifted"
    for line in queue_lines:
        entry = json.loads(line)
        assert entry["schema"] == REVIEW_QUEUE_SCHEMA
    loaded = json.loads(report_path.read_text(encoding="utf-8"))
    assert loaded["rows"] == report["rows"]
    assert loaded["review_items"] == report["review_items"]
    assert loaded["reason_counts"] == report["reason_counts"]


def run_identity_gate(
    tracks_path,
    roster_path,
    resolution_path,
    report_path=None,
    review_queue_path=None,
    *,
    min_confidence=DEFAULT_MIN_CONFIDENCE,
    min_team=DEFAULT_MIN_TEAM,
    min_jersey=DEFAULT_MIN_JERSEY,
    min_repeats=DEFAULT_MIN_REPEATS,
    max_human_duration=DEFAULT_MAX_HUMAN_DURATION,
    max_track_gap=DEFAULT_MAX_TRACK_GAP,
):
    """Run the gate over a JSONL of observation rows; write three artifacts.

    Returns the report dict. Raises FileExistsError when any target already
    exists (no overwrite, ever).
    """
    tracks_path = Path(tracks_path)
    roster_path = Path(roster_path)
    resolution_path = Path(resolution_path)
    report_path = Path(report_path) if report_path else resolution_path.with_suffix(
        ".report.json"
    )
    review_queue_path = (
        Path(review_queue_path)
        if review_queue_path
        else resolution_path.with_suffix(".review_queue.jsonl")
    )
    for target in (resolution_path, report_path, review_queue_path):
        if target.exists():
            raise FileExistsError(f"Output exists: {target}; use a new path")
    if not tracks_path.exists():
        raise ValueError(f"Input does not exist: {tracks_path}")
    rows = _read_observation_rows(tracks_path)
    roster = json.loads(
        roster_path.read_text(encoding="utf-8-sig"),
        parse_constant=_reject_constants,
    )
    if not isinstance(roster, list) or any(not isinstance(p, dict) for p in roster):
        raise ValueError("roster must be an array of objects")

    gate = IdentityGate(
        roster=roster,
        min_team=min_team,
        min_jersey=min_jersey,
        min_repeats=min_repeats,
        min_confidence=min_confidence,
        max_human_duration=max_human_duration,
        max_track_gap=max_track_gap,
    )
    resolved = []
    for row in sorted(rows, key=lambda r: r.get("timestamp", r.get("timestamp_s", -1))):
        obs = dict(row)
        obs.setdefault("timestamp", obs.get("timestamp_s"))
        candidate = gate.update(obs, roster)
        resolved.append(dict(candidate, input=row, resolution=copy.deepcopy(candidate)))
    flat = [entry["resolution"] for entry in resolved]

    queue_rows = [
        _queue_row(res, str(tracks_path))
        for res in flat
        if res["identity"] == "unknown" or res["review_reasons"]
    ]

    by_track = defaultdict(list)
    for res in flat:
        by_track[(res.get("shot_id", 0), res.get("track_id"))].append(res)
    switches = unknown = resolved_count = 0
    for vals in by_track.values():
        prev = None
        for res in sorted(vals, key=lambda x: x.get("timestamp", 0)):
            ident = res["identity"]
            if ident == "unknown":
                unknown += 1
            else:
                resolved_count += 1
                if prev and ident != prev:
                    switches += 1
                prev = ident

    report = {
        "schema": REPORT_SCHEMA,
        "adapter_version": ADAPTER_VERSION,
        "contract": {
            "tool": "nba-cv-tools",
            "tool_version": V032_TOOL_VERSION,
            "source_zip": CONTRACT_ZIP,
            "source_zip_sha256": CONTRACT_ZIP_SHA256,
        },
        # No independent gold standard is consumed: accuracy stays UNVERIFIED.
        "identity_accuracy": "UNVERIFIED",
        "gold_standard": "absent",
        "rows": len(flat),
        "review_items": len(queue_rows),
        "status_counts": dict(Counter(res["identity_status"] for res in flat)),
        "reason_counts": dict(
            Counter(reason for q in queue_rows for reason in q["reasons"])
        ),
        "tracks": len(by_track),
        "id_switches": switches,
        "unknown_observations": unknown,
        "resolved_observations": resolved_count,
        "identity_unknown_rate": unknown / max(1, unknown + resolved_count),
    }
    _self_check(flat, queue_rows, report)

    for path in (resolution_path, report_path, review_queue_path):
        if path.parent:
            path.parent.mkdir(parents=True, exist_ok=True)
    with resolution_path.open("x", encoding="utf-8") as fh:
        for entry in resolved:
            fh.write(
                json.dumps(entry, ensure_ascii=False, allow_nan=False) + "\n"
            )
    with review_queue_path.open("x", encoding="utf-8") as fh:
        for q in queue_rows:
            fh.write(
                json.dumps(
                    dict(
                        schema=REVIEW_QUEUE_SCHEMA,
                        tool_version=V032_TOOL_VERSION,
                        **q,
                    ),
                    ensure_ascii=False,
                    allow_nan=False,
                )
                + "\n"
            )
    with report_path.open("x", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, allow_nan=False)
        fh.write("\n")
    _verify_artifacts(resolution_path, report_path, review_queue_path, report)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Identity evidence gate adapter (nba-cv-tools v0.3.2 contract, "
            "read-only reference archive). Exit 2 = input/IO/contract error."
        )
    )
    parser.add_argument("--version", action="version", version=ADAPTER_VERSION)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ident = sub.add_parser("identity", help="gate observation JSONL rows")
    ident.add_argument("tracks")
    ident.add_argument("roster")
    ident.add_argument("output", help="resolution JSONL (report/queue derived)")
    ident.add_argument("--report")
    ident.add_argument("--review-queue")
    ident.add_argument("--min-confidence", type=float, default=DEFAULT_MIN_CONFIDENCE)
    ident.add_argument("--max-human-duration", type=float, default=DEFAULT_MAX_HUMAN_DURATION)
    ident.add_argument("--max-track-gap", type=float, default=DEFAULT_MAX_TRACK_GAP)
    args = parser.parse_args(argv)
    try:
        report = run_identity_gate(
            args.tracks,
            args.roster,
            args.output,
            args.report,
            args.review_queue,
            min_confidence=args.min_confidence,
            max_human_duration=args.max_human_duration,
            max_track_gap=args.max_track_gap,
        )
    except (ValueError, TypeError, OSError, KeyError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "rows": report["rows"],
                "review_items": report["review_items"],
                "identity_accuracy": report["identity_accuracy"],
                "reason_counts": report["reason_counts"],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
