"""Tests for tools/riskfix/scene_contract.py (scene data contract, riskfix #7).

Pure pytest + stdlib + tmp_path; green on Windows / Linux / macOS. Covers the
dispatch contract: fixed label set with a separate unknown/ambiguous bucket,
whole (video_id, shot_group) split isolation (adjacent frames never cross,
group boundaries allowed), leakage detection with PASS/FAIL verdict, rare-class
INSUFFICIENT_EVIDENCE gates (transition<30 / replay<50 shot groups), three-
source labeler isolation (pseudo never in test, seed only train/val), full gate
mapping incl. unknown downgrade, model-free review queue dedup + boundary
priority, confusion matrix NOT_RUN path and INSUFFICIENT_EVIDENCE cells, output
trio overwrite refusal, and semantic consistency with T1 run_manifest.split_guard.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_RISKFIX = Path(__file__).resolve().parents[1] / "tools" / "riskfix"
sys.path.insert(0, str(TOOLS_RISKFIX))

import scene_contract as sc  # noqa: E402
import run_manifest as rm  # noqa: E402  (T1, import allowed, never modified)

PY = sys.executable
SCRIPT = TOOLS_RISKFIX / "scene_contract.py"


# ------------------------------------------------------------------ helpers
def _rec(frame, video_id="v1", shot_group=1, label="game_wide", labeler="seed"):
    return {"frame": frame, "video_id": video_id, "shot_group": shot_group,
            "label": label, "labeler": labeler}


def _write_jsonl(path: Path, rows) -> Path:
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    path.write_text(text, encoding="utf-8")
    return path


def _multi_group_dataset():
    """6 groups across 2 videos, mixed labelers, multi-frame groups."""
    rows = []
    for i, frames in enumerate(([1, 2, 3], [4, 5], [6, 7, 8]), start=1):
        rows += [_rec(f, "va", i, "game_wide", "seed") for f in frames]
    for i, frames in enumerate(([1, 2], [3, 4, 5], [6]), start=1):
        labeler = "human_gold" if i == 2 else ("pseudo" if i == 3 else "seed")
        rows += [_rec(f, "vb", i, "closeup", labeler) for f in frames]
    return rows


# ------------------------------------------------------- label normalization
def test_normalize_scene_contract_labels():
    for label in sc.SCENE_LABELS:
        assert sc.normalize_scene(label) == label
        assert sc.normalize_scene(label.upper()) == label          # case-insensitive
        assert sc.normalize_scene(f"  {label} ") == label
    # out-of-set / missing / ambiguous -> separate unknown bucket, six classes untouched
    for raw in ("bogus", None, "", "ambiguous", "unclear", "replay?", 123,
                "closeup|replay", "game_wide/closeup", "closeup;game_wide",
                "closeup,game_wide", "closeup+game_wide", ["closeup", "replay"],
                ("game_wide", "other"), "closeup|bogus"):
        assert sc.normalize_scene(raw) == sc.UNKNOWN
        assert sc.normalize_scene(raw) not in sc.SCENE_LABELS
    # duplicated single label is not ambiguity; invalid part poisons the list
    assert sc.normalize_scene("closeup/closeup") == "closeup"
    assert sc.normalize_scene(["closeup", "closeup"]) == "closeup"
    assert sc.normalize_scene(["closeup", "bogus"]) == sc.UNKNOWN
    assert sc.normalize_scene([]) == sc.UNKNOWN


# ----------------------------------------------------------------- gate map
def test_gate_mapping_full_table_and_unknown_downgrade():
    expected = {"game_wide": "heavy_detect", "closeup": "identity_assist",
                "replay": "highlight_only", "ad_graphic": "skip",
                "transition": "skip_or_review", "other": "coast_or_review"}
    assert sc.SCENE_GATE_MAP == expected
    for scene, gate in expected.items():
        decision = sc.gate_decision(123, scene)
        assert set(decision) == {"frame", "scene", "gate", "reason"}  # contract shape
        assert decision == {"frame": 123, "scene": scene, "gate": gate,
                            "reason": "scene_policy"}
    # unknown / ambiguous / missing -> coast_or_review downgrade path
    for raw in ("bogus", "closeup|replay", None, ""):
        decision = sc.gate_decision(7, raw_label=raw)
        assert decision["scene"] == sc.UNKNOWN
        assert decision["gate"] == "coast_or_review"
        assert decision["reason"] == "unknown_scene_downgrade"
    assert sc.gate_decisions([_rec(1, label="ad_graphic"),
                              _rec(2, label="weird")])[1]["gate"] == "coast_or_review"


# ------------------------------------------------------ split isolation
def test_build_split_whole_group_isolation_and_leakage_pass():
    rows = _multi_group_dataset()
    split = sc.build_split(rows, ratios=(0.5, 0.3, 0.2), seed=0)
    leakage = sc.check_leakage(split["assignment"], rows)
    assert leakage["verdict"] == "PASS"
    assert leakage["leakage_pairs"] == [] and leakage["frame_in_multiple_splits"] == []
    # every group intact: all frames of a group in exactly one split
    split_of = {f: s for s, fids in split["assignment"].items() for f in fids}
    for group in sc.build_groups(rows):
        splits_seen = {split_of[f] for f in group["frames"]}
        assert len(splits_seen) == 1, f"group {group['group_id']} crossed splits"
    # per-split group/frame counts consistent; total frames preserved
    total = sum(v["frames"] for v in leakage["splits"].values())
    assert total == len({sc._fid_of(r) for r in rows})
    assert sum(v["groups"] for v in split["counts"].values()) == leakage["groups_total"]
    # empty input must not crash
    empty = sc.build_split([])
    assert sc.check_leakage(empty["assignment"], [])["verdict"] == "PASS"


def test_check_leakage_flags_cross_split_shot_group_allows_boundaries():
    rows = ([_rec(f, "v1", 7) for f in (1, 2, 3, 4)]
            + [_rec(f, "v1", 8) for f in (5, 6)]
            + [_rec(f, "v2", 1) for f in (1, 2)])
    # shot 7 frames split across train/val (leak); shot 8 fully in test while
    # its neighbour shot 7 is partly in train -> group boundary itself is
    # allowed, never flagged; v2#2 assigned to both train and test -> frame in
    # multiple splits, which also drags its group (v2 shot 1) across splits.
    bad = {"train": ["v1#1", "v1#2", "v2#1", "v2#2"],
           "val": ["v1#3", "v1#4"],
           "test": ["v1#5", "v1#6", "v2#2"]}
    report = sc.check_leakage(bad, rows)
    assert report["verdict"] == "FAIL"
    pairs = {(p["video_id"], p["shot_group"]): p for p in report["leakage_pairs"]}
    assert set(pairs) == {("v1", 7), ("v2", 1)}  # shot 8 stays whole: boundary OK
    assert pairs[("v1", 7)]["splits"] == ["train", "val"]
    assert pairs[("v1", 7)]["frames_by_split"] == {"train": ["v1#1", "v1#2"],
                                                   "val": ["v1#3", "v1#4"]}
    assert pairs[("v2", 1)]["splits"] == ["test", "train"]
    assert report["frame_in_multiple_splits"] == [
        {"frame": "v2#2", "splits": ["test", "train"]}]
    assert report["splits"]["train"] == {"groups": 2, "frames": 4}
    assert report["splits"]["val"] == {"groups": 1, "frames": 2}
    assert report["splits"]["test"] == {"groups": 2, "frames": 3}


def test_adjacent_frames_never_cross_split():
    # one dense 40-frame group plus neighbours: the dense group must stay whole
    rows = ([_rec(f, "vd", 1) for f in range(1, 41)]
            + [_rec(f, "vd", 2) for f in range(41, 46)]
            + [_rec(f, "vd", 3) for f in range(46, 51)])
    split = sc.build_split(rows, ratios=(0.6, 0.2, 0.2), seed=3)
    split_of = {f: s for s, fids in split["assignment"].items() for f in fids}
    dense = {f"vd#{f}" for f in range(1, 41)}
    assert len({split_of[f] for f in dense}) == 1  # adjacent frames stay together


# ------------------------------------------------- rare-class evidence gate
def test_rare_class_insufficient_evidence_blocker():
    rows = ([_rec(1, "vt", i, "transition") for i in range(1, 4)]      # 3 groups
            + [_rec(1, "vr", i, "replay") for i in range(1, 51)]       # 50 groups
            + [_rec(f, "vg", 1, "game_wide") for f in (1, 2)])
    evidence = sc.rare_class_evidence(rows)
    assert evidence["transition"] == {"independent_shot_groups": 3, "threshold": 30,
                                      "verdict": "INSUFFICIENT_EVIDENCE"}
    assert evidence["replay"]["verdict"] == "OK"  # 50 >= 50
    split = sc.build_split(rows, ratios=(0.8, 0.1, 0.1), seed=0)
    manifest = sc.build_manifest(rows, split_result=split, evidence=evidence)
    blocker = next(b for b in manifest["blockers"] if b["kind"] == "insufficient_evidence")
    assert blocker["class"] == "transition"
    assert blocker["independent_shot_groups"] == 3 and blocker["threshold"] == 30
    assert manifest["status"] == "BLOCKED"
    # replay at 49 groups flips to INSUFFICIENT_EVIDENCE
    less = [r for r in rows if not (r["video_id"] == "vr" and r["shot_group"] == 50)]
    assert sc.rare_class_evidence(less)["replay"]["verdict"] == "INSUFFICIENT_EVIDENCE"


def test_confusion_matrix_marks_insufficient_cells():
    gold = [_rec(1, "v", 1, "game_wide", "human_gold"),
            _rec(2, "v", 1, "transition", "human_gold"),
            _rec(3, "v", 1, "closeup", "human_gold")]
    pred = [_rec(1, "v", 1, "game_wide", "pseudo"),
            _rec(2, "v", 1, "game_wide", "pseudo"),
            _rec(3, "v", 1, "replay", "pseudo")]
    result = sc.compute_confusion(pred, gold,
                                  insufficient_classes=["transition", "replay"])
    assert result["status"] == "OK" and result["matched"] == 3
    matrix = result["matrix"]
    assert matrix["game_wide"]["game_wide"] == 1          # numeric, evaluable
    assert matrix["transition"]["game_wide"] == sc.INSUFFICIENT  # gold axis
    assert matrix["closeup"]["replay"] == sc.INSUFFICIENT         # pred axis
    assert matrix["transition"]["transition"] == sc.INSUFFICIENT
    assert result["insufficient_evidence_classes"] == ["replay", "transition"]


def test_confusion_matrix_not_run_without_predictions():
    gold = [_rec(1, "v", 1, "game_wide", "human_gold")]
    for pred in (None, []):
        result = sc.compute_confusion(pred, gold)
        assert result["status"] == "NOT_RUN"
        assert "matrix" not in result          # nothing fabricated
        assert "refus" in result["reason"].lower()
    # gold frame without prediction / pred without gold are counted, not guessed
    pred = [_rec(2, "v", 1, "closeup"), _rec(9, "v", 9, "closeup")]
    result = sc.compute_confusion(pred, gold + [_rec(2, "v", 1, "closeup")])
    assert result["matched"] == 1
    assert result["gold_without_prediction"] == ["v#1"]
    assert result["predictions_without_gold"] == ["v#9"]
    assert result["matrix"]["closeup"]["closeup"] == 1


# --------------------------------------------------- three-source isolation
def test_pseudo_and_seed_never_in_test_from_builder():
    rows = (_multi_group_dataset()
            + [_rec(f, "vc", 1, "replay", "human_gold") for f in (1, 2)]
            + [_rec(f, "vc", 2, "transition", "pseudo") for f in (3, 4)]
            + [_rec(f, "vc", 3, "other", "seed") for f in (5, 6)])
    split = sc.build_split(rows, ratios=(0.4, 0.2, 0.4), seed=1)
    labeler_of = {sc._fid_of(r): r["labeler"] for r in rows}
    test_frames = split["assignment"]["test"]
    assert test_frames, "human_gold groups exist, test must be non-empty"
    assert {labeler_of[f] for f in test_frames} == {"human_gold"}
    manifest = sc.build_manifest(rows, split_result=split)
    assert manifest["source_isolation"]["test_labelers"] == {"human_gold": len(test_frames)}
    assert manifest["source_isolation"]["pseudo_excluded_from_test"] == 0
    assert sc.check_leakage(split["assignment"], rows)["verdict"] == "PASS"


def test_enforce_source_isolation_excludes_pseudo_and_seed_from_test():
    rows = ([_rec(1, "v", 1, "game_wide", "human_gold"),
             _rec(2, "v", 1, "game_wide", "pseudo"),
             _rec(3, "v", 1, "game_wide", "seed"),
             _rec(4, "v", 2, "closeup", "pseudo")])
    bad = {"test": ["v#1", "v#2", "v#3", "v#4"], "train": ["v#1"]}
    cleaned, report = sc.enforce_source_isolation(bad, rows)
    assert cleaned["test"] == ["v#1"]                       # only human_gold kept
    assert cleaned["train"] == ["v#1"]
    assert report["pseudo_excluded_from_test"] == 2          # v#2 (seed group) + v#4
    assert report["seed_excluded_from_test"] == 1            # v#3
    assert {v["action"] for v in report["violations"]} == {"excluded_from_test"}
    assert sorted(v["frame"] for v in report["violations"]) == ["v#2", "v#3", "v#4"]


# --------------------------------------------------- unknown/ambiguous bucket
def test_unknown_ambiguous_single_bucket_counts():
    rows = [_rec(1, "v", 1, "bogus"), _rec(2, "v", 1, "closeup|replay"),
            _rec(3, "v", 1, None), _rec(4, "v", 1, ""),
            _rec(5, "v", 1, "ambiguous"), _rec(6, "v", 1, "Game_Wide")]
    records, report = sc._validate_rows(rows)
    assert report["invalid_rows"] == [] and len(records) == 6
    manifest = sc.build_manifest(records)
    by_label = manifest["counts"]["by_label"]
    assert by_label["unknown"] == 5                    # listed separately
    assert by_label["game_wide"] == 1
    assert sum(by_label[c] for c in sc.SCENE_LABELS) == 1  # not forced into six
    # blockers only from evidence (transition/replay at 0 groups); no crash
    assert manifest["status"] == "BLOCKED"
    assert any(b["class"] == "transition" for b in manifest["blockers"])


# ---------------------------------------------------------- review queue
def test_review_queue_dedup_and_boundary_priority():
    rows = (
        # v1: frames 1-4 identical, 5 spike (0.5), 6-8 same as 5, 9 subtle (0.1),
        # 10-11 same as 9 -> kept representatives: 1, 5, 9
        [{"video_id": "v1", "frame": f, "features": [x]} for f, x in
         [(1, 0.0), (2, 0.0), (3, 0.0), (4, 0.0), (5, 0.5), (6, 0.5), (7, 0.5),
          (8, 0.5), (9, 0.6), (10, 0.6), (11, 0.6)]]
        # v2: different feature baseline — energy must not bleed across videos
        + [{"video_id": "v2", "frame": 1, "features": [9.9]}])
    queue = sc.build_review_queue(rows, window=10, dedup_threshold=0.0,
                                  boundary_radius=2)
    kept = [e["frame"] for e in queue if e["video_id"] == "v1"]
    assert kept == [9, 5, 1]                       # dedup: only representatives
    v2 = next(e for e in queue if e["video_id"] == "v2")
    assert v2["diff_energy"] == 0.0 and v2["is_boundary"] is False
    by_frame = {e["frame"]: e for e in queue if e["video_id"] == "v1"}
    # boundary frames first, ascending energy: subtle 0.1 before strong 0.5
    assert queue[0]["priority"] == 1 and queue[0]["frame"] == 9
    assert queue[0]["is_boundary"] is True and queue[0]["diff_energy"] == 0.1
    assert queue[1]["frame"] == 5 and queue[1]["is_boundary"] is True
    assert by_frame[9]["priority"] < by_frame[5]["priority"] < by_frame[1]["priority"]
    # duplicates attributed to their representative
    assert by_frame[1]["duplicates_dropped_as_similar"] == 3   # frames 2,3,4
    assert by_frame[5]["duplicates_dropped_as_similar"] == 3   # frames 6,7,8
    assert by_frame[9]["duplicates_dropped_as_similar"] == 2   # frames 10,11
    assert sum(e["duplicates_dropped_as_similar"] for e in queue) == 8
    assert all(e["method"] == "frame_diff_energy_sort_no_model" for e in queue)


def test_review_queue_input_validation_errors():
    with pytest.raises(ValueError):
        sc.build_review_queue([{"video_id": "v", "frame": 1, "features": ["a"]}])
    with pytest.raises(ValueError):
        sc.build_review_queue([{"video_id": "v", "frame": 1, "features": []}])
    with pytest.raises(ValueError):
        sc.build_review_queue([{"video_id": "v", "frame": 1}])          # no features
    with pytest.raises(ValueError):
        sc.build_review_queue([{"video_id": "v", "frame": 1, "features": [1.0]},
                               {"video_id": "v", "frame": 2, "features": [1.0, 2.0]}])


# ------------------------------------------------------- outputs & versioning
def test_write_outputs_refuses_overwrite(tmp_path):
    out = tmp_path / "scene_out"
    result = sc.build_scene_contract(
        _write_jsonl(tmp_path / "labels.jsonl", _multi_group_dataset()),
        unlabeled_path=_write_jsonl(
            tmp_path / "unlabeled.jsonl",
            [{"video_id": "va", "frame": 1, "features": [0.0, 1.0]},
             {"video_id": "va", "frame": 2, "features": [0.0, 1.0]},
             {"video_id": "va", "frame": 3, "features": [1.0, 0.0]}]))
    written = sc.write_outputs(out, manifest=result["manifest"],
                               leakage=result["leakage"], queue=result["queue"])
    assert [Path(p).name for p in written] == [
        "scene_dataset_manifest.json", "scene_split_leakage.json",
        "scene_review_queue.jsonl"]
    assert all(Path(p).exists() for p in written)
    manifest = json.loads((out / "scene_dataset_manifest.json").read_text("utf-8"))
    assert len(manifest["dataset_version"]) == 16          # reference field present
    assert manifest["dataset_version_ref"]["labels_sha256_16"] \
        == manifest["dataset_version"]
    queue_lines = (out / "scene_review_queue.jsonl").read_text("utf-8").splitlines()
    assert len(queue_lines) == 2 and json.loads(queue_lines[0])["priority"] == 1
    # overwrite refused by default (whole trio and single file alike)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        sc.write_outputs(out, manifest=result["manifest"], leakage=result["leakage"],
                         queue=result["queue"])
    with pytest.raises(FileExistsError, match="scene_dataset_manifest.json"):
        sc.write_outputs(out, manifest=result["manifest"])
    sc.write_outputs(out, manifest={"replaced": True}, overwrite=True)
    assert json.loads((out / "scene_dataset_manifest.json").read_text("utf-8")) \
        == {"replaced": True}
    # partial write (no queue) skips that file entirely
    out2 = tmp_path / "scene_out2"
    sc.write_outputs(out2, leakage={"verdict": "PASS"})
    assert (out2 / "scene_split_leakage.json").exists()
    assert not (out2 / "scene_review_queue.jsonl").exists()


def test_dataset_version_changes_with_label_content():
    a = [_rec(1, "v", 1, "game_wide"), _rec(2, "v", 1, "closeup")]
    v1 = sc.compute_dataset_version(a)
    assert v1 == sc.compute_dataset_version(list(reversed(a)))   # order-independent
    assert len(v1) == 16
    a[0]["label"] = "replay"
    assert sc.compute_dataset_version(a) != v1                   # content-sensitive
    b = [_rec(1, "v", 2, "game_wide"), _rec(2, "v", 1, "closeup")]
    assert sc.compute_dataset_version(b) != v1                    # shot-group-sensitive


def test_split_deterministic_with_same_seed():
    rows = ([_rec(f, "va", i) for i in range(1, 7) for f in (1, 2)]
            + [_rec(f, "vb", i) for i in range(1, 7) for f in (1, 2)])
    s1 = sc.build_split(rows, seed=5)
    s2 = sc.build_split(rows, seed=5)
    assert s1["assignment"] == s2["assignment"]
    assert s1["unit_assignment"] == s2["unit_assignment"]
    assert sc.compute_dataset_version(rows) == sc.compute_dataset_version(rows)
    with pytest.raises(ValueError):
        sc.build_split(rows, ratios=(0.5, 0.6, 0.1))              # sums to 1.2
    with pytest.raises(ValueError):
        sc.build_split(rows, ratios=(0.7, 0.15))                  # wrong arity


# ------------------------------------------- T1 split_guard semantic parity
def test_t1_split_guard_semantic_consistency():
    rows = ([_rec(f, "v1", 7) for f in (1, 2, 3, 4)]
            + [_rec(f, "v1", 8) for f in (5, 6)]
            + [_rec(f, "v2", 1) for f in (1, 2)])
    t1_groups = {f"shot:{g['group_id']}": list(g["frames"])
                 for g in sc.build_groups(rows)}
    bad = {"train": ["v1#1", "v1#2"], "val": ["v1#3", "v1#4"],
           "test": ["v1#5", "v1#6", "v2#1", "v2#2"]}
    # both guards flag the split shot group
    t1_ok, t1_leakage = rm.split_guard(bad, t1_groups)
    scene_bad = sc.check_leakage(bad, rows)
    assert t1_ok is False and scene_bad["verdict"] == "FAIL"
    leaked_t1 = next(i for i in t1_leakage if i["kind"] == "group_leaked_across_splits")
    assert leaked_t1["group"] == "shot:v1#7"
    assert scene_bad["leakage_pairs"][0]["shot_group"] == 7
    # both guards pass the builder output
    clean = sc.build_split(rows, seed=0)["assignment"]
    t1_ok2, t1_leakage2 = rm.split_guard(clean, t1_groups)
    assert t1_ok2 is True and t1_leakage2 == []
    assert sc.check_leakage(clean, rows)["verdict"] == "PASS"
    # cross-check helper agrees both ways and reports availability
    cross_bad = sc.cross_check_split_guard(bad, rows)
    assert cross_bad["available"] is True and cross_bad["t1_ok"] is False
    assert cross_bad["agree"] is True
    cross_clean = sc.cross_check_split_guard(clean, rows)
    assert cross_clean["t1_ok"] is True and cross_clean["agree"] is True


# ---------------------------------------------------- loading edge cases
def test_invalid_labeler_row_excluded_and_blocks(tmp_path):
    path = _write_jsonl(tmp_path / "labels.jsonl",
                        _multi_group_dataset() + [_rec(9, "va", 1, "game_wide", "robot")])
    records, report = sc.load_annotations(path)
    assert report["input_rows"] == len(_multi_group_dataset()) + 1
    assert report["records"] == len(records) == len(_multi_group_dataset())
    assert len(report["invalid_rows"]) == 1
    assert "robot" in report["invalid_rows"][0]["error"]
    split = sc.build_split(records, seed=0)
    manifest = sc.build_manifest(records, load_report=report, split_result=split)
    assert any(b["kind"] == "invalid_annotation_rows" and b["count"] == 1
               for b in manifest["blockers"])
    assert manifest["status"] == "BLOCKED"


def test_duplicate_frame_last_wins_counted():
    rows = [_rec(1, "v", 1, "game_wide", "seed"),
            _rec(1, "v", 1, "closeup", "human_gold"),   # duplicate (v,1)
            _rec(2, "v", 1, "replay", "seed")]
    records, report = sc._validate_rows(rows)
    assert report["duplicate_frame_records"] == 1
    assert len(records) == 2
    assert records[0]["scene"] == "closeup"             # last value wins
    assert records[0]["labeler"] == "human_gold"


# ------------------------------------------------------------------- CLI
def _run_cli(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run([PY, str(SCRIPT), *argv], capture_output=True)


def test_cli_build_roundtrip_refuses_overwrite_and_confusion(tmp_path):
    # evidence-clean dataset: transition 30 groups / replay 50 groups -> PASS
    # (frame ids unique per video — duplicate (video_id, frame) rows would merge)
    rows = ([_rec(i, "vt", i, "transition", "seed") for i in range(1, 31)]
            + [_rec(i, "vr", i, "replay",
                    "human_gold" if i <= 20 else "seed") for i in range(1, 51)]
            + [_rec(f, "vg", i, "game_wide", "pseudo") for i in (1, 2)
               for f in (1, 2)])
    labels = _write_jsonl(tmp_path / "labels.jsonl", rows)
    unlabeled = _write_jsonl(tmp_path / "unlabeled.jsonl", [
        {"video_id": "vt", "frame": 1, "features": [0.0]},
        {"video_id": "vt", "frame": 2, "features": [0.0]},
        {"video_id": "vt", "frame": 3, "features": [1.0]}])
    out = tmp_path / "out"
    proc = _run_cli("build", "--labels", str(labels), "--unlabeled", str(unlabeled),
                    "--out", str(out))
    text = proc.stdout.decode("utf-8", "replace")
    assert proc.returncode == 0, text + proc.stderr.decode("utf-8", "replace")
    assert "status=PASS" in text and "leakage=PASS" in text
    manifest = json.loads((out / "scene_dataset_manifest.json").read_text("utf-8"))
    assert manifest["status"] == "PASS" and manifest["blockers"] == []
    assert manifest["rare_class_evidence"]["transition"]["verdict"] == "OK"
    assert (out / "scene_split_leakage.json").exists()
    assert len((out / "scene_review_queue.jsonl").read_text("utf-8").splitlines()) == 2
    # second build to the same dir is refused (no --overwrite)
    proc = _run_cli("build", "--labels", str(labels), "--out", str(out))
    assert proc.returncode == 1
    assert "refusing to overwrite" in (proc.stdout + proc.stderr).decode(
        "utf-8", "replace")
    # --overwrite succeeds
    proc = _run_cli("build", "--labels", str(labels), "--out", str(out),
                    "--overwrite")
    assert proc.returncode == 0

    # gate CLI: contract-shaped decisions incl. unknown downgrade
    gate_in = _write_jsonl(tmp_path / "gate_in.jsonl", [
        {"frame": 1, "video_id": "v", "shot_group": 1, "label": "ad_graphic"},
        {"frame": 2, "video_id": "v", "shot_group": 1, "label": "mystery"}])
    gate_out = tmp_path / "gate_out.jsonl"
    proc = _run_cli("gate", "--labels", str(gate_in), "-o", str(gate_out))
    assert proc.returncode == 0
    decisions = [json.loads(x) for x in gate_out.read_text("utf-8").splitlines()]
    assert decisions[0]["gate"] == "skip" and decisions[0]["reason"] == "scene_policy"
    assert decisions[1] == {"frame": 2, "scene": "unknown",
                            "gate": "coast_or_review",
                            "reason": "unknown_scene_downgrade"}

    # confusion CLI: OK path and NOT_RUN path (empty predictions never fabricated)
    gold = _write_jsonl(tmp_path / "gold.jsonl", [
        _rec(1, "v", 1, "game_wide", "human_gold"),
        _rec(2, "v", 1, "closeup", "human_gold")])
    pred = _write_jsonl(tmp_path / "pred.jsonl", [
        _rec(1, "v", 1, "game_wide", "pseudo"),
        _rec(2, "v", 1, "closeup", "pseudo")])
    matrix_path = tmp_path / "matrix.json"
    proc = _run_cli("confusion", "--gold", str(gold), "--pred", str(pred),
                    "-o", str(matrix_path))
    assert proc.returncode == 0
    matrix = json.loads(matrix_path.read_text("utf-8"))
    assert matrix["status"] == "OK" and matrix["matrix"]["game_wide"]["game_wide"] == 1
    empty_pred = _write_jsonl(tmp_path / "empty.jsonl", [])
    proc = _run_cli("confusion", "--gold", str(gold), "--pred", str(empty_pred))
    assert proc.returncode == 1
    assert "NOT_RUN" in proc.stdout.decode("utf-8", "replace")
