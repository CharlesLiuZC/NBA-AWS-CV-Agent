#!/usr/bin/env python3
"""Scene classification data contract (riskfix #7). Pure standard library.

Motivation (artifacts/quality/riskfix1008-2230/evidence_inventory.md, risk #7):
the scene classifier is unbuilt and the only 521 seed labels carry
``transition=2`` / ``replay=13`` frames — far below any defensible evidence
threshold ("two transition samples cannot support a reliable test score").
The court-v4 lesson (same-game random frame split, inflated mAP50 0.945)
means scene data must be split by whole shot groups, never by frames.

Contract anchors:
  - ``tools/ext/NBAcv-py-tools/SCENE_GATE_CONTRACT.md`` — fixed label set,
    per-frame gate decision shape ``{"frame","scene","gate","reason"}``, and
    the ban on silently converting skipped frames into negative training
    examples (this module emits decisions only; it never fabricates labels).
  - ``tools/riskfix/run_manifest.py`` (T1) — ``split_guard`` group-isolation
    semantics; mirrored here for scene data (see ``cross_check_split_guard``).

Guarantees implemented here:
  1. fixed label set ``game_wide/closeup/replay/ad_graphic/transition/other``;
     out-of-set / ambiguous / missing labels go to a separate ``unknown``
     bucket and are never forced into the six classes;
  2. splits assign whole ``(video_id, shot_group)`` groups only — adjacent
     frames inside a group never cross splits; boundaries between groups may;
     leakage report per split (group/frame counts) with PASS/FAIL verdict;
  3. ``transition`` needs >= 30 and ``replay`` >= 50 independent shot groups,
     otherwise the class is INSUFFICIENT_EVIDENCE (blocker) and its
     confusion-matrix cells are never numeric;
  4. labeler isolation: ``human_gold`` may enter test, ``pseudo`` never
     (build-time exclusion + counted), ``seed`` only train/val;
  5. gate mapping incl. ``unknown -> coast_or_review`` downgrade path;
  6. model-free active-learning queue: frame-diff energy + sliding-window
     similarity dedup, low-energy boundary frames first (uncertainty proxy,
     pure sorting — no model, no calibration claim, risk #15 discipline);
  7. confusion matrix returns ``{"status": "NOT_RUN"}`` without predictions —
     never fabricated;
  8. output trio refuses to overwrite existing targets.

Pure standard library; no AWS/network; import side-effect free. Thresholds
30/50 are contract constants from the riskfix inventory (human_pending #5),
not calibrated model parameters.

CLI:
    python scene_contract.py build --labels L.jsonl [--unlabeled U.jsonl] \
        --out DIR [--ratios 0.7 0.15 0.15] [--seed 0] \
        [--run-dataset-version V] [--overwrite]
    python scene_contract.py gate --labels L.jsonl [-o decisions.jsonl]
    python scene_contract.py confusion --gold G.jsonl --pred P.jsonl \
        [-o matrix.json] [--insufficient transition replay]

Exit codes: 0 = OK/PASS; 1 = IO/usage/overwrite-refused/no-result; 2 = written
but blockers present (INSUFFICIENT_EVIDENCE / leakage FAIL) — never a PASS.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from datetime import datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

SCHEMA_VERSION = "scene_contract.v1"
MANIFEST_SCHEMA = "scene_dataset_manifest.v1"
LEAKAGE_SCHEMA = "scene_split_leakage.v1"

# --- contract label set (SCENE_GATE_CONTRACT.md) ---------------------------
SCENE_LABELS: tuple[str, ...] = (
    "game_wide", "closeup", "replay", "ad_graphic", "transition", "other",
)
UNKNOWN = "unknown"  # separate bucket: out-of-set / ambiguous / missing labels
LABELERS: tuple[str, ...] = ("seed", "pseudo", "human_gold")

# Rare-class evidence thresholds (riskfix inventory risk #7, human_pending #5).
RARE_CLASS_MIN_GROUPS: dict[str, int] = {"transition": 30, "replay": 50}
INSUFFICIENT = "INSUFFICIENT_EVIDENCE"

# --- gate mapping (downstream decisions) ------------------------------------
SCENE_GATE_MAP: dict[str, str] = {
    "game_wide": "heavy_detect",
    "closeup": "identity_assist",
    "replay": "highlight_only",
    "ad_graphic": "skip",
    "transition": "skip_or_review",
    "other": "coast_or_review",
}
UNKNOWN_GATE = "coast_or_review"  # unknown downgrade path

# --- output trio -------------------------------------------------------------
OUTPUT_MANIFEST = "scene_dataset_manifest.json"
OUTPUT_LEAKAGE = "scene_split_leakage.json"
OUTPUT_QUEUE = "scene_review_queue.jsonl"

DEFAULT_QUEUE_PARAMS: dict[str, Any] = {
    "window": 24,           # sliding window (frames) for similarity dedup
    "dedup_threshold": 0.0, # L1 feature distance <= threshold => duplicate
    "boundary_radius": 5,   # local-max radius (frames) for boundary detection
}

_AMBIGUOUS_SEPARATORS = ("|", "/", ";", ",", "+")
_AMBIGUOUS_WORDS = {"ambiguous", "unknown", "unclear", "mixed", ""}


# ============================================================================ #
# label normalization
# ============================================================================ #
def normalize_scene(raw: Any) -> str:
    """Map a raw annotation label onto the fixed contract label set.

    Returns one of ``SCENE_LABELS`` or ``UNKNOWN``. Out-of-set labels,
    ambiguous labels (multi-label strings/lists, explicit ambiguous markers)
    and missing labels all land in the separate ``unknown`` bucket — never
    forced into the six classes.
    """
    if isinstance(raw, (list, tuple, set)):
        parts = [str(x).strip().lower() for x in raw if str(x).strip()]
        if parts and all(p in SCENE_LABELS for p in parts):
            distinct = set(parts)
            return parts[0] if len(distinct) == 1 else UNKNOWN
        return UNKNOWN
    if not isinstance(raw, str):
        return UNKNOWN
    s = raw.strip().lower()
    if s in SCENE_LABELS:
        return s
    if s in _AMBIGUOUS_WORDS:
        return UNKNOWN
    if any(sep in s for sep in _AMBIGUOUS_SEPARATORS):
        parts = [p.strip().lower() for p in
                 s.replace("|", ",").replace("/", ",").replace(";", ",")
                  .replace("+", ",").split(",")]
        parts = [p for p in parts if p]
        if parts and all(p in SCENE_LABELS for p in parts) and len(set(parts)) == 1:
            return parts[0]  # duplicated single label, e.g. "closeup/closeup"
        return UNKNOWN
    return UNKNOWN


# ============================================================================ #
# small deterministic helpers
# ============================================================================ #
def _frame_sort_key(frame: Any) -> tuple[int, float, str, str]:
    """Total deterministic ordering for frame ids (ints, numeric strings, text)."""
    if isinstance(frame, bool):
        return (1, 0.0, str(frame), "")
    if isinstance(frame, (int, float)):
        return (0, float(frame), "", str(frame))
    s = str(frame)
    try:
        return (0, float(s), "", s)
    except (TypeError, ValueError):
        return (1, 0.0, s, s)


def _fid(video_id: Any, frame: Any) -> str:
    return f"{video_id}#{frame}"


def _fid_of(record: Mapping[str, Any]) -> str:
    return _fid(record["video_id"], record["frame"])


def _norm_fid(fid: Any) -> str:
    if isinstance(fid, tuple) and len(fid) == 2:
        return _fid(fid[0], fid[1])
    return str(fid)


def _l1(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(abs(x - y) for x, y in zip(a, b))


def _dump_json(path: str, obj: Any) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def _load_rows_lenient(path: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """Parse a JSONL file into dicts (no field validation; used for preds etc.)."""
    rows: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8-sig") as fh:
        for lineno, line in enumerate(fh, 1):
            s = line.strip()
            if not s:
                continue
            try:
                row = json.loads(s)
            except ValueError as exc:
                raise ValueError(f"{path}: line {lineno}: invalid json: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}: line {lineno}: not a json object")
            rows.append(row)
    return rows


# ============================================================================ #
# annotation loading (data contract: frame/video_id/shot_group/label/labeler)
# ============================================================================ #
def _validate_rows(rows: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Validate annotation rows against the data contract.

    Structural fields (frame/video_id/shot_group/labeler) are required;
    ``labeler`` must be one of seed|pseudo|human_gold. ``label`` may be
    missing/None/out-of-set — it lands in the ``unknown`` bucket. Duplicate
    ``(video_id, frame)`` records keep the last value and are counted.
    Invalid rows are excluded from the dataset and reported.
    """
    records: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    rows = list(rows)
    for i, row in enumerate(rows):
        if not isinstance(row, Mapping):
            invalid.append({"row": i, "error": "not a json object"})
            continue
        missing = [f for f in ("frame", "video_id", "shot_group", "labeler")
                   if f not in row or row[f] is None]
        if missing:
            invalid.append({"row": i,
                            "error": "missing required fields: " + ",".join(missing)})
            continue
        if row["labeler"] not in LABELERS:
            invalid.append({"row": i,
                            "error": f"labeler {row['labeler']!r} not in {list(LABELERS)}"})
            continue
        rec = dict(row)
        rec["scene"] = normalize_scene(row.get("label"))
        records.append(rec)
    seen: dict[str, dict[str, Any]] = {}
    duplicates = 0
    for rec in records:
        key = _fid_of(rec)
        if key in seen:
            duplicates += 1
        seen[key] = rec  # last wins; first occurrence position preserved
    final = list(seen.values())
    report = {"input_rows": len(rows), "records": len(final),
              "duplicate_frame_records": duplicates, "invalid_rows": invalid}
    return final, report


def load_annotations(path: str | os.PathLike[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Read the annotation JSONL and validate it against the data contract."""
    return _validate_rows(_load_rows_lenient(path))


# ============================================================================ #
# groups (whole shot-group isolation unit)
# ============================================================================ #
def _scene_of(record: Mapping[str, Any]) -> str:
    """Scene of a record — validated ``scene`` field, else normalized label."""
    if "scene" in record:
        return record["scene"]
    return normalize_scene(record.get("label"))


def build_groups(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Group records by ``(video_id, shot_group)`` — the split isolation unit.

    Non-contiguous frames sharing the same key are conservatively merged into
    one group, so the same shot_group can never land in two splits from a
    builder that assigns whole groups. Group boundaries (different
    shot_group) are the only legal split break points.
    """
    by_key: dict[tuple[Any, Any], list[Mapping[str, Any]]] = {}
    for rec in records:
        by_key.setdefault((rec["video_id"], rec["shot_group"]), []).append(rec)
    groups: list[dict[str, Any]] = []
    for (vid, sg) in sorted(by_key, key=lambda k: (str(k[0]), str(k[1]))):
        rows = by_key[(vid, sg)]
        rows = sorted(rows, key=lambda r: _frame_sort_key(r["frame"]))
        scenes: dict[str, int] = {}
        for r in rows:
            scene = _scene_of(r)
            scenes[scene] = scenes.get(scene, 0) + 1
        groups.append({
            "video_id": vid,
            "shot_group": sg,
            "group_id": _fid(vid, sg),
            "frames": [_fid_of(r) for r in rows],
            "n_frames": len(rows),
            "labelers": sorted({r["labeler"] for r in rows}),
            "scenes": dict(sorted(scenes.items())),
            "test_eligible": all(r["labeler"] == "human_gold" for r in rows),
        })
    return groups


# ============================================================================ #
# three-source labeler isolation
# ============================================================================ #
def enforce_source_isolation(assignment: Mapping[str, Iterable[Any]] | None,
                             records: Sequence[Mapping[str, Any]],
                             ) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """Force-exclude pseudo (and seed) frames from the test split; count them.

    Policy: ``human_gold`` may enter test; ``pseudo`` never (excluded at
    build time and counted); ``seed`` only train/val. Frames removed from
    test are reported as violations, never silently dropped.
    """
    labeler_of = {_fid_of(r): r.get("labeler") for r in records}
    cleaned: dict[str, list[str]] = {}
    report: dict[str, Any] = {"pseudo_excluded_from_test": 0,
                              "seed_excluded_from_test": 0,
                              "violations": []}
    for split, fids in (assignment or {}).items():
        out: list[str] = []
        for fid in fids:
            key = _norm_fid(fid)
            labeler = labeler_of.get(key)
            if split == "test":
                if labeler == "pseudo":
                    report["pseudo_excluded_from_test"] += 1
                    report["violations"].append(
                        {"frame": key, "labeler": "pseudo", "split": "test",
                         "action": "excluded_from_test"})
                    continue
                if labeler == "seed":
                    report["seed_excluded_from_test"] += 1
                    report["violations"].append(
                        {"frame": key, "labeler": "seed", "split": "test",
                         "action": "excluded_from_test"})
                    continue
            out.append(key)
        cleaned[split] = out
    return cleaned, report


# ============================================================================ #
# leakage check (scene_split_leakage.json)
# ============================================================================ #
def check_leakage(assignment: Mapping[str, Iterable[Any]] | None,
                  records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Whole-group leakage check over a frame->split assignment.

    Reports per-split group/frame counts, leakage pairs (same shot_group in
    more than one split), frames assigned to multiple splits, and a final
    PASS/FAIL verdict. Group boundaries (different shot_group in the same
    video landing in different splits) are allowed and not leakage.
    """
    split_of: dict[str, set[str]] = {}
    for split, fids in (assignment or {}).items():
        for fid in fids:
            split_of.setdefault(_norm_fid(fid), set()).add(split)
    dup_frames = [{"frame": k, "splits": sorted(v)}
                  for k, v in sorted(split_of.items()) if len(v) > 1]
    known = {_fid_of(r) for r in records}
    unmatched = sorted(k for k in split_of if k not in known)
    groups = build_groups(records)
    leakage_pairs: list[dict[str, Any]] = []
    for g in groups:
        per_split: dict[str, list[str]] = {}
        for fid in g["frames"]:
            for split in split_of.get(fid, ()):  # absent frame: not assigned
                per_split.setdefault(split, []).append(fid)
        if len(per_split) > 1:
            leakage_pairs.append({
                "video_id": g["video_id"],
                "shot_group": g["shot_group"],
                "splits": sorted(per_split),
                "frames_by_split": {s: sorted(fs) for s, fs in per_split.items()},
            })
    splits: dict[str, dict[str, int]] = {}
    for split, fids in (assignment or {}).items():
        frames = {_norm_fid(f) for f in fids}
        group_count = sum(1 for g in groups
                          if any(fid in frames for fid in g["frames"]))
        splits[split] = {"groups": group_count, "frames": len(frames)}
    verdict = "FAIL" if (dup_frames or leakage_pairs) else "PASS"
    return {
        "schema_version": LEAKAGE_SCHEMA,
        "splits": splits,
        "groups_total": len(groups),
        "leakage_pairs": leakage_pairs,
        "frame_in_multiple_splits": dup_frames,
        "unmatched_assignment_frames": unmatched,
        "verdict": verdict,
    }


# ============================================================================ #
# split builder (whole-group, three-source aware, deterministic)
# ============================================================================ #
def build_split(records: Sequence[Mapping[str, Any]], *,
                ratios: Sequence[float] = (0.7, 0.15, 0.15),
                seed: int = 0) -> dict[str, Any]:
    """Deterministically assign whole (video_id, shot_group) groups to splits.

    Adjacent frames inside a group never cross splits. Test is drawn only
    from groups whose every frame is ``human_gold``; ``enforce_source_isolation``
    then runs as a belt-and-braces pass (pseudo/seed frames can never remain
    in test). Group boundaries are legal break points, so neighboring groups
    of one video may land in different splits.
    """
    ratios = tuple(float(x) for x in ratios)
    if len(ratios) != 3 or any(x < 0 for x in ratios) or abs(sum(ratios) - 1.0) > 1e-9:
        raise ValueError("ratios must be three non-negative numbers summing to 1 "
                         "(train/val/test)")
    groups = build_groups(records)
    units = sorted(groups, key=lambda g: (str(g["video_id"]), str(g["shot_group"])))
    shuffled = list(units)
    random.Random(seed).shuffle(shuffled)
    n = len(shuffled)
    n_test = round(n * ratios[2])
    n_val = round(n * ratios[1])

    test_units: list[dict[str, Any]] = []
    rest: list[dict[str, Any]] = []
    for unit in shuffled:
        if len(test_units) < n_test and unit["test_eligible"]:
            test_units.append(unit)
        else:
            rest.append(unit)
    val_units = rest[:n_val]
    train_units = rest[n_val:]

    assignment: dict[str, list[str]] = {s: [] for s in ("train", "val", "test")}
    unit_assignment: dict[str, list[str]] = {s: [] for s in ("train", "val", "test")}
    for split, chosen in (("train", train_units), ("val", val_units), ("test", test_units)):
        for unit in chosen:
            unit_assignment[split].append(unit["group_id"])
            assignment[split].extend(unit["frames"])

    notes: list[dict[str, Any]] = []
    if len(test_units) < n_test:
        notes.append({"kind": "test_limited_by_human_gold",
                      "reason": "test accepts human_gold-only groups; eligible "
                                "groups exhausted before reaching the target",
                      "target_groups": n_test, "assigned_groups": len(test_units)})

    cleaned, iso = enforce_source_isolation(assignment, records)
    assignment = {s: sorted(v) for s, v in cleaned.items()}
    leakage = check_leakage(assignment, records)

    counts: dict[str, dict[str, int]] = {}
    for split, fids in assignment.items():
        frames = set(fids)
        counts[split] = {
            "groups": sum(1 for g in groups if any(f in frames for f in g["frames"])),
            "frames": len(frames),
        }
    return {
        "assignment": assignment,
        "unit_assignment": {s: sorted(v) for s, v in unit_assignment.items()},
        "counts": counts,
        "groups_total": len(groups),
        "test_eligible_groups": sum(1 for g in groups if g["test_eligible"]),
        "notes": notes,
        "source_isolation": iso,
        "leakage": leakage,
    }


# ============================================================================ #
# rare-class evidence thresholds
# ============================================================================ #
def rare_class_evidence(records: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Independent shot_group evidence for the rare classes transition/replay.

    A group counts for a class when it contains at least one frame of that
    class (conservative upper bound). Below threshold the class verdict is
    INSUFFICIENT_EVIDENCE and no generalization metric may be reported for it.
    """
    groups = build_groups(records)
    evidence: dict[str, dict[str, Any]] = {}
    for cls, threshold in RARE_CLASS_MIN_GROUPS.items():
        n_groups = sum(1 for g in groups if g["scenes"].get(cls, 0) > 0)
        evidence[cls] = {
            "independent_shot_groups": n_groups,
            "threshold": threshold,
            "verdict": "OK" if n_groups >= threshold else INSUFFICIENT,
        }
    return evidence


# ============================================================================ #
# gate decisions (SCENE_GATE_CONTRACT.md shape)
# ============================================================================ #
def gate_decision(frame: Any, scene: str | None = None, *,
                  raw_label: Any = None) -> dict[str, Any]:
    """Per-frame gate decision ``{"frame","scene","gate","reason"}``.

    Six fixed classes map to downstream actions; anything unknown (out-of-set,
    ambiguous, missing) takes the ``coast_or_review`` downgrade path. These
    decisions route work only — skipped frames must never be converted into
    negative training examples downstream (SCENE_GATE_CONTRACT ban).
    """
    normalized = normalize_scene(scene) if scene is not None else normalize_scene(raw_label)
    if normalized in SCENE_GATE_MAP:
        return {"frame": frame, "scene": normalized,
                "gate": SCENE_GATE_MAP[normalized], "reason": "scene_policy"}
    return {"frame": frame, "scene": UNKNOWN, "gate": UNKNOWN_GATE,
            "reason": "unknown_scene_downgrade"}


def gate_decisions(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Gate decisions for annotation rows (label normalized; unknown allowed)."""
    out = []
    for row in rows:
        out.append(gate_decision(row.get("frame"), raw_label=row.get("label")))
    return out


# ============================================================================ #
# active-learning review queue (model-free, pure sorting)
# ============================================================================ #
def build_review_queue(unlabeled: Iterable[Mapping[str, Any]], *,
                       window: int = DEFAULT_QUEUE_PARAMS["window"],
                       dedup_threshold: float = DEFAULT_QUEUE_PARAMS["dedup_threshold"],
                       boundary_radius: int = DEFAULT_QUEUE_PARAMS["boundary_radius"],
                       ) -> list[dict[str, Any]]:
    """Model-free review queue over unlabeled frame sequences.

    Input rows: ``{"video_id", "frame", "features": [numbers]}`` (any per-frame
    descriptor, e.g. a small histogram). Per video, frames are sorted and:

    1. frame-diff energy ``e[i] = L1(features[i], features[i-1])`` (first
       frame of a video: 0 — energies never cross video boundaries);
    2. adjacent-frame dedup: within the sliding ``window``, frames whose L1
       distance to the last kept representative is <= ``dedup_threshold`` are
       dropped as duplicates (only the representative is queued);
    3. boundary flag: strict-ish local maximum of energy within
       ``boundary_radius`` (energy > 0);
    4. priority (uncertainty proxy, pure sorting, no model): boundary frames
       first in ASCENDING energy order — the subtle low-energy boundaries are
       the hardest to detect and the most worth human review — then steady
       frames in DESCENDING energy order (closest to a transition first).

    ``dedup_threshold`` default 0.0 (exact duplicates only): deliberately
    inert — this is an explicit parameter, not a calibrated one (risk #15).
    """
    by_video: dict[Any, list[dict[str, Any]]] = {}
    for row in unlabeled:
        if "video_id" not in row or "frame" not in row:
            raise ValueError("unlabeled rows require video_id and frame")
        feat = row.get("features")
        if (not isinstance(feat, (list, tuple)) or len(feat) == 0
                or any(isinstance(x, bool) or not isinstance(x, (int, float))
                       for x in feat)):
            raise ValueError(f"features must be a non-empty list of numbers "
                             f"(video_id={row.get('video_id')!r}, frame={row.get('frame')!r})")
        by_video.setdefault(row["video_id"], []).append(
            dict(row, features=[float(x) for x in feat]))

    kept: list[dict[str, Any]] = []
    duplicates_total = 0
    for vid in sorted(by_video, key=str):
        frames = sorted(by_video[vid], key=lambda r: _frame_sort_key(r["frame"]))
        n = len(frames)
        if n == 0:
            continue
        length = len(frames[0]["features"])
        for r in frames:
            if len(r["features"]) != length:
                raise ValueError(f"feature length mismatch within video {vid!r}")
        energy = [0.0] * n
        for i in range(1, n):
            energy[i] = _l1(frames[i]["features"], frames[i - 1]["features"])

        local: list[dict[str, Any]] = []
        dup_count: dict[int, int] = {}
        last_kept: int | None = None
        for i, frame_row in enumerate(frames):
            if (last_kept is not None and (i - last_kept) <= window
                    and _l1(frame_row["features"],
                            frames[last_kept]["features"]) <= dedup_threshold):
                dup_count[last_kept] = dup_count.get(last_kept, 0) + 1
                duplicates_total += 1
                continue
            last_kept = i
            is_boundary = False
            if energy[i] > 0 and boundary_radius >= 0:
                lo = max(0, i - boundary_radius)
                hi = min(n - 1, i + boundary_radius)
                is_boundary = energy[i] >= max(energy[lo:hi + 1])
            local.append({"video_id": vid, "frame": frame_row["frame"],
                          "diff_energy": round(energy[i], 6),
                          "is_boundary": is_boundary, "_i": i})
        for entry in local:
            entry["duplicates_dropped_as_similar"] = dup_count.get(entry.pop("_i"), 0)
        kept.extend(local)

    boundary = [e for e in kept if e["is_boundary"]]
    steady = [e for e in kept if not e["is_boundary"]]
    boundary.sort(key=lambda e: (e["diff_energy"], str(e["video_id"]),
                                 _frame_sort_key(e["frame"])))
    steady.sort(key=lambda e: (-e["diff_energy"], str(e["video_id"]),
                               _frame_sort_key(e["frame"])))
    queue: list[dict[str, Any]] = []
    for rank, entry in enumerate(boundary + steady, 1):
        queue.append({
            "priority": rank,
            "video_id": entry["video_id"],
            "frame": entry["frame"],
            "diff_energy": entry["diff_energy"],
            "is_boundary": entry["is_boundary"],
            "duplicates_dropped_as_similar": entry["duplicates_dropped_as_similar"],
            "uncertainty_proxy": ("boundary_low_energy_first" if entry["is_boundary"]
                                  else "steady_high_energy_first"),
            "method": "frame_diff_energy_sort_no_model",
        })
    return queue


# ============================================================================ #
# confusion matrix (never fabricated; insufficient classes never numeric)
# ============================================================================ #
def compute_confusion(pred_records: Sequence[Mapping[str, Any]] | None,
                      gold_records: Sequence[Mapping[str, Any]],
                      *,
                      insufficient_classes: Iterable[str] | None = None,
                      ) -> dict[str, Any]:
    """Confusion matrix of predictions vs gold test labels.

    Without prediction input the result is ``{"status": "NOT_RUN"}`` — never
    a fabricated matrix. Cells whose gold or predicted class is an
    INSUFFICIENT_EVIDENCE class carry the marker string instead of a number:
    no generalization metric is ever reported for those classes. Frames are
    matched by ``(video_id, frame)``; gold frames without prediction and
    predictions without gold are counted, not guessed.
    """
    if not pred_records:
        return {"status": "NOT_RUN",
                "reason": "no prediction input; refusing to fabricate a matrix"}
    insufficient = {c for c in (insufficient_classes or ()) if c}
    gold = {_fid_of(g): normalize_scene(g.get("label")) for g in gold_records}
    pred: dict[str, str] = {}
    for p in pred_records:
        pred[_fid_of(p)] = normalize_scene(p.get("label"))
    classes = list(SCENE_LABELS) + [UNKNOWN]
    matrix: dict[str, dict[str, Any]] = {g: {p: 0 for p in classes} for g in classes}
    matched = 0
    missing_pred: list[str] = []
    for fid, g in sorted(gold.items()):
        if fid not in pred:
            missing_pred.append(fid)
            continue
        matrix[g][pred[fid]] += 1
        matched += 1
    without_gold = sorted(set(pred) - set(gold))
    for g in classes:
        for p in classes:
            if g in insufficient or p in insufficient:
                matrix[g][p] = INSUFFICIENT
    return {
        "status": "OK",
        "axes": {"rows": "gold", "columns": "predicted"},
        "classes": classes,
        "matrix": matrix,
        "matched": matched,
        "gold_without_prediction": missing_pred,
        "predictions_without_gold": without_gold,
        "insufficient_evidence_classes": sorted(insufficient),
        "note": "cells touching an INSUFFICIENT_EVIDENCE class carry the marker "
                "instead of a count; generalization metrics for those classes "
                "are forbidden until the evidence threshold is met",
    }


# ============================================================================ #
# dataset version + manifest
# ============================================================================ #
def compute_dataset_version(records: Sequence[Mapping[str, Any]]) -> str:
    """First 16 hex of sha256 over canonical sorted annotation rows.

    Any label/labeler/shot-group/frame change flips the value, mirroring the
    T1 dataset_version philosophy (content-only, path-independent).
    """
    lines = []
    for r in sorted(records, key=lambda r: (str(r.get("video_id")),
                                            _frame_sort_key(r.get("frame")),
                                            str(r.get("shot_group")),
                                            str(r.get("label")),
                                            str(r.get("labeler")))):
        row = {k: v for k, v in r.items() if k != "scene"}
        lines.append(json.dumps(row, sort_keys=True, ensure_ascii=False,
                                separators=(",", ":")))
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
    return digest[:16]


def build_manifest(records: Sequence[Mapping[str, Any]], *,
                   load_report: Mapping[str, Any] | None = None,
                   split_result: Mapping[str, Any] | None = None,
                   evidence: Mapping[str, Mapping[str, Any]] | None = None,
                   ratios: Sequence[float] = (0.7, 0.15, 0.15),
                   seed: int = 0,
                   run_dataset_version: str | None = None,
                   queue: Sequence[Mapping[str, Any]] | None = None,
                   queue_params: Mapping[str, Any] | None = None,
                   ) -> dict[str, Any]:
    """Build scene_dataset_manifest.json content (dataset_version included)."""
    evidence = dict(evidence) if evidence is not None else rare_class_evidence(records)
    by_label: dict[str, int] = {c: 0 for c in list(SCENE_LABELS) + [UNKNOWN]}
    by_labeler: dict[str, int] = {l: 0 for l in LABELERS}
    for r in records:
        scene = _scene_of(r)
        by_label[scene] = by_label.get(scene, 0) + 1
        labeler = r.get("labeler", "?")
        by_labeler[labeler] = by_labeler.get(labeler, 0) + 1

    blockers: list[dict[str, Any]] = []
    for cls in sorted(evidence):
        ev = evidence[cls]
        if ev.get("verdict") == INSUFFICIENT:
            blockers.append({
                "kind": "insufficient_evidence", "class": cls,
                "independent_shot_groups": ev["independent_shot_groups"],
                "threshold": ev["threshold"],
                "rule": "no generalization metric may be reported for this class "
                        "until the shot-group threshold is met",
            })
    lr = dict(load_report or {})
    if lr.get("invalid_rows"):
        blockers.append({"kind": "invalid_annotation_rows",
                         "count": len(lr["invalid_rows"])})
    iso = dict((split_result or {}).get("source_isolation")
               or {"pseudo_excluded_from_test": 0, "seed_excluded_from_test": 0,
                   "violations": []})
    if iso.get("violations"):
        blockers.append({"kind": "test_labeler_isolation_violations",
                         "count": len(iso["violations"])})
    leakage = dict((split_result or {}).get("leakage") or {})
    if leakage.get("verdict") == "FAIL":
        blockers.append({"kind": "split_leakage",
                         "leakage_pairs": len(leakage.get("leakage_pairs", [])),
                         "frames_in_multiple_splits":
                             len(leakage.get("frame_in_multiple_splits", []))})

    test_labelers: dict[str, int] = {}
    if split_result:
        labeler_of = {_fid_of(r): r.get("labeler") for r in records}
        for fid in split_result["assignment"].get("test", ()):  # type: ignore[union-attr]
            labeler = labeler_of.get(_norm_fid(fid), "unmatched")
            test_labelers[labeler] = test_labelers.get(labeler, 0) + 1

    if queue is not None:
        queue_section: dict[str, Any] = {
            "built": True,
            "kept": len(queue),
            "duplicates_dropped": sum(e.get("duplicates_dropped_as_similar", 0)
                                      for e in queue),
            "params": dict(queue_params or DEFAULT_QUEUE_PARAMS),
        }
    else:
        queue_section = {"built": False,
                         "reason": "no unlabeled input provided"}

    dsv = compute_dataset_version(records)
    split_section = None
    if split_result:
        split_section = {
            "ratios": [float(x) for x in ratios], "seed": seed,
            "groups_total": split_result.get("groups_total"),
            "test_eligible_groups": split_result.get("test_eligible_groups"),
            "per_split": split_result.get("counts"),
            "unit_assignment": split_result.get("unit_assignment"),
            "assignment": split_result.get("assignment"),
            "notes": split_result.get("notes", []),
        }
    return {
        "schema_version": MANIFEST_SCHEMA,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset_version": dsv,
        "dataset_version_ref": {
            "basis": "sha256 over canonical sorted annotation rows (first 16 hex)",
            "labels_sha256_16": dsv,
            "run_manifest_dataset_version": run_dataset_version,
        },
        "label_set": list(SCENE_LABELS),
        "unknown_bucket": "unknown/ambiguous — out-of-set, ambiguous or missing "
                          "labels are listed separately, never forced into the "
                          "six classes",
        "counts": {"records": len(records), "by_label": by_label,
                   "by_labeler": by_labeler},
        "rare_class_evidence": evidence,
        "source_isolation": {
            "policy": {
                "human_gold": "train/val/test",
                "pseudo": "train/val only — never test; excluded at build time "
                          "and counted",
                "seed": "train/val only",
            },
            "pseudo_excluded_from_test": iso.get("pseudo_excluded_from_test", 0),
            "seed_excluded_from_test": iso.get("seed_excluded_from_test", 0),
            "test_labelers": test_labelers or "EMPTY",
        },
        "split": split_section,
        "leakage_verdict": leakage.get("verdict"),
        "review_queue": queue_section,
        "gate_mapping": {**SCENE_GATE_MAP, UNKNOWN: UNKNOWN_GATE},
        "blockers": blockers,
        "status": "PASS" if not blockers else "BLOCKED",
    }


# ============================================================================ #
# orchestrator + output trio (refuses to overwrite)
# ============================================================================ #
def build_scene_contract(labels_path: str | os.PathLike[str], *,
                         unlabeled_path: str | os.PathLike[str] | None = None,
                         ratios: Sequence[float] = (0.7, 0.15, 0.15),
                         seed: int = 0,
                         run_dataset_version: str | None = None,
                         queue_params: Mapping[str, Any] | None = None,
                         ) -> dict[str, Any]:
    """Load labels, build split + evidence + manifest (+ queue if unlabeled)."""
    records, load_report = load_annotations(labels_path)
    split_result = build_split(records, ratios=ratios, seed=seed)
    evidence = rare_class_evidence(records)
    queue: list[dict[str, Any]] | None = None
    params = dict(DEFAULT_QUEUE_PARAMS)
    params.update(dict(queue_params or {}))
    if unlabeled_path is not None:
        queue = build_review_queue(_load_rows_lenient(unlabeled_path), **params)
    manifest = build_manifest(records, load_report=load_report,
                              split_result=split_result, evidence=evidence,
                              ratios=ratios, seed=seed,
                              run_dataset_version=run_dataset_version,
                              queue=queue, queue_params=params)
    return {"manifest": manifest, "leakage": split_result["leakage"],
            "queue": queue, "split": split_result, "records": records,
            "load_report": load_report}


def write_outputs(out_dir: str | os.PathLike[str], *,
                  manifest: Mapping[str, Any] | None = None,
                  leakage: Mapping[str, Any] | None = None,
                  queue: Sequence[Mapping[str, Any]] | None = None,
                  overwrite: bool = False) -> list[str]:
    """Write the output trio; refuse to overwrite existing targets.

    Writes only the provided artifacts (queue skipped when None). Raises
    FileExistsError listing the existing targets unless ``overwrite=True``.
    """
    out_dir = os.fspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    planned: list[tuple[str, str, Any]] = []
    if manifest is not None:
        planned.append((OUTPUT_MANIFEST, "json", manifest))
    if leakage is not None:
        planned.append((OUTPUT_LEAKAGE, "json", leakage))
    if queue is not None:
        planned.append((OUTPUT_QUEUE, "jsonl", queue))
    existing = [name for name, _, _ in planned
                if os.path.exists(os.path.join(out_dir, name))]
    if existing and not overwrite:
        raise FileExistsError(
            "refusing to overwrite existing output file(s): "
            + ", ".join(existing) + " (pass overwrite=True / --overwrite to replace)")
    written: list[str] = []
    for name, kind, payload in planned:
        path = os.path.join(out_dir, name)
        if kind == "json":
            _dump_json(path, payload)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                for row in payload:
                    fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        written.append(path)
    return written


# ============================================================================ #
# T1 semantic cross-check (tools/riskfix/run_manifest.py split_guard)
# ============================================================================ #
def _load_t1() -> Any:
    try:
        import run_manifest  # type: ignore[import-not-found]
        return run_manifest
    except ImportError:
        pass
    try:
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "run_manifest.py")
        if os.path.exists(path):
            spec = importlib.util.spec_from_file_location("run_manifest", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)  # type: ignore[union-attr]
            return module
    except Exception:
        pass
    return None


def cross_check_split_guard(assignment: Mapping[str, Iterable[Any]],
                            records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Semantic consistency check against T1 ``run_manifest.split_guard``.

    Both guards must agree on whole-group isolation for the same assignment:
    T1 sees namespaced ``shot:<group_id>`` groups (shot-level only — the scene
    contract deliberately allows one video to span train and test, so
    video-level groups are NOT imposed here). Returns availability + verdicts
    + ``agree``; unavailable T1 is reported, never silently skipped.
    """
    t1 = _load_t1()
    if t1 is None:
        return {"available": False,
                "reason": "run_manifest.py not importable (T1 module absent)"}
    groups = build_groups(records)
    t1_groups = {f"shot:{g['group_id']}": list(g["frames"]) for g in groups}
    t1_ok, t1_leakage = t1.split_guard(
        {split: list(fids) for split, fids in assignment.items()}, t1_groups)
    scene = check_leakage(assignment, records)
    scene_ok = scene["verdict"] == "PASS"
    return {"available": True, "t1_ok": bool(t1_ok),
            "t1_leakage": t1_leakage, "scene_verdict": scene["verdict"],
            "agree": bool(t1_ok) == scene_ok}


# ============================================================================ #
# CLI
# ============================================================================ #
def _cmd_build(args: argparse.Namespace) -> int:
    try:
        result = build_scene_contract(
            args.labels, unlabeled_path=args.unlabeled,
            ratios=tuple(args.ratios), seed=args.seed,
            run_dataset_version=args.run_dataset_version)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}")
        return 1
    manifest = result["manifest"]
    try:
        written = write_outputs(args.out, manifest=manifest,
                                leakage=result["leakage"],
                                queue=result["queue"], overwrite=args.overwrite)
    except FileExistsError as exc:
        print(f"error: {exc}")
        return 1
    for path in written:
        print(f"written: {path}")
    print(f"dataset_version={manifest['dataset_version']} "
          f"status={manifest['status']} blockers={len(manifest['blockers'])} "
          f"leakage={manifest['leakage_verdict']}")
    for blocker in manifest["blockers"]:
        print(f"  BLOCKER {blocker['kind']}: "
              f"{json.dumps(blocker, ensure_ascii=False)}")
    if manifest["status"] != "PASS" or manifest["leakage_verdict"] != "PASS":
        return 2
    return 0


def _cmd_gate(args: argparse.Namespace) -> int:
    try:
        rows = _load_rows_lenient(args.labels)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}")
        return 1
    decisions = gate_decisions(rows)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            for decision in decisions:
                fh.write(json.dumps(decision, ensure_ascii=False) + "\n")
    else:
        for decision in decisions:
            sys.stdout.write(json.dumps(decision, ensure_ascii=False) + "\n")
    return 0


def _cmd_confusion(args: argparse.Namespace) -> int:
    try:
        gold = _load_rows_lenient(args.gold)
        pred = _load_rows_lenient(args.pred)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}")
        return 1
    result = compute_confusion(pred, gold, insufficient_classes=args.insufficient)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    return 0 if result.get("status") == "OK" else 1


def main(argv: Sequence[str] | None = None) -> int:
    try:  # keep piped output decodable on every OS/console codepage
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass
    parser = argparse.ArgumentParser(
        prog="scene_contract.py",
        description="Scene classification data contract (riskfix #7): label "
                    "normalization, whole-shot-group splits, leakage checks, "
                    "rare-class evidence gates, labeler isolation, gate "
                    "decisions, review queue. Pure stdlib; no model, no AWS.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build split + manifest + leakage (+ queue)")
    b.add_argument("--labels", required=True, help="annotation JSONL")
    b.add_argument("--unlabeled", default=None,
                   help="optional unlabeled frames JSONL (video_id/frame/features)")
    b.add_argument("--out", required=True, help="output directory (trio)")
    b.add_argument("--ratios", nargs=3, type=float, default=[0.7, 0.15, 0.15],
                   metavar=("TRAIN", "VAL", "TEST"),
                   help="whole-group split ratios (default 0.7 0.15 0.15)")
    b.add_argument("--seed", type=int, default=0)
    b.add_argument("--run-dataset-version", dest="run_dataset_version",
                   default=None, help="T1 RunManifest dataset_version reference")
    b.add_argument("--overwrite", action="store_true",
                   help="allow replacing existing output files (refused by default)")
    b.set_defaults(func=_cmd_build)

    g = sub.add_parser("gate", help="emit per-frame gate decisions JSONL")
    g.add_argument("--labels", required=True, help="label JSONL (lenient)")
    g.add_argument("-o", "--output", default=None, help="output file (default stdout)")
    g.set_defaults(func=_cmd_gate)

    c = sub.add_parser("confusion", help="confusion matrix pred vs gold")
    c.add_argument("--gold", required=True)
    c.add_argument("--pred", required=True)
    c.add_argument("--insufficient", nargs="*", default=[],
                   help="classes to mark INSUFFICIENT_EVIDENCE")
    c.add_argument("-o", "--output", default=None)
    c.set_defaults(func=_cmd_confusion)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
