"""Tests for tools/riskfix/quality_report.py (offline quality report, riskfix T6).

Pure pytest + stdlib + tmp_path; green on Windows / Linux / macOS.
Covers: adjacent-bucket detection-drop detection (100 -> 20), class prior
drift WARN, review/unknown ratio thresholds, bad-line decode counting without
crash, ffmpeg exit_code counting, all-NOT_RUN metrics without GT/measurement
inputs, historical reports never re-read, hand-computed nearest-rank latency
quantiles, reconciliation >5% FAIL / no-target NOT_RUN, overall status
aggregation, provisional threshold marking, overwrite refusal, and a schema
smoke test against real T1 (run_manifest) + T2 (batch_runner) products.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_RISKFIX = Path(__file__).resolve().parents[1] / "tools" / "riskfix"
BASKETJEV_TRAIN = Path(__file__).resolve().parents[1] / "basketjev" / "train"
sys.path.insert(0, str(TOOLS_RISKFIX))
sys.path.insert(0, str(BASKETJEV_TRAIN))

import quality_report as qr  # noqa: E402
import run_manifest as rm    # noqa: E402  (T1, read-only import)
import batch_runner as br    # noqa: E402  (T2, read-only import)

PY = sys.executable
SCRIPT = TOOLS_RISKFIX / "quality_report.py"

METRIC_KEYS = ("detection_mAP", "tracking_MOTA_IDF1", "pose_OKS",
               "scene_confusion", "latency_p50_p95_p99", "effective_fps",
               "queue_backlog")


# ------------------------------------------------------------------ fixtures
def _w_jsonl(path: Path, rows) -> None:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
        encoding="utf-8")


def _w_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _det_rows(lo, hi, count):
    return [{"frame": f, "count": count} for f in range(lo, hi)]


def _gate_rows(labels):
    return [{"frame": i, "scene": lab, "gate": "heavy_detect",
             "reason": "scene_policy"} for i, lab in enumerate(labels)]


def _review_rows(statuses):
    return [{"schema": "nba.review.v1", "kind": "identity", "frame": i,
             "status": s, "priority": "high" if s == "reconfirm_needed" else "normal",
             "reasons": []} for i, s in enumerate(statuses)]


def _manifest(priors=None, inputs=None):
    m = {"schema_version": "run_manifest.v1", "run_id": "run-质检-1",
         "dataset_version": "abcd0123abcd4567",
         "inputs": inputs if inputs is not None else {}, "config": {}}
    if priors is not None:
        m["config"]["class_prior"] = priors
    return m


def _build(manifest=None, state=None, logs=None, config=None):
    return qr.build_quality_report(
        manifest if manifest is not None else _manifest(), state, logs, config)


def _check(report, check_id):
    return next(c for c in report["checks"] if c["check_id"] == check_id)


# ------------------------------------------------------------ detection_drop
def test_detection_drop_fail_with_bucket_evidence(tmp_path):
    logs = tmp_path / "logs 检测"
    logs.mkdir()
    _w_jsonl(logs / "detections.jsonl", _det_rows(0, 10, 100) + _det_rows(10, 20, 20))
    rep = _build(logs=logs, config={"thresholds": {"bucket_frames": 10}})
    c = _check(rep, "detection_drop")
    assert c["status"] == "FAIL"
    drop = c["evidence"]["drops"][0]
    assert drop["from_bucket"] == 0 and drop["to_bucket"] == 1
    assert drop["prev_mean"] == 100.0 and drop["cur_mean"] == 20.0
    assert drop["drop_ratio"] == 0.8
    assert rep["status"] == "FAIL"
    assert c["provenance"]["run_id"] == "run-质检-1"


def test_detection_drop_stable_pass(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "detections.jsonl", _det_rows(0, 30, 50))
    rep = _build(logs=logs, config={"thresholds": {"bucket_frames": 10}})
    c = _check(rep, "detection_drop")
    assert c["status"] == "PASS"
    assert c["evidence"]["drops"] == []
    assert c["evidence"]["buckets"] == 3


def test_detection_drop_positional_fallback_for_text_frames(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    rows = ([{"frame": f"shot_a_{i}", "count": 100} for i in range(10)]
            + [{"frame": f"shot_b_{i}", "count": 20} for i in range(10)])
    _w_jsonl(logs / "detections.jsonl", rows)
    rep = _build(logs=logs, config={"thresholds": {"bucket_frames": 10}})
    c = _check(rep, "detection_drop")
    assert c["status"] == "FAIL"
    assert c["evidence"]["bucket_mode"] == "positional_index"
    assert c["evidence"]["drops"][0]["prev_mean"] == 100.0


# ---------------------------------------------------------- class prior drift
def test_class_prior_drift_warn(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    labels = ["a"] * 1 + ["b"] * 2 + ["c"] * 7  # observed a .1 b .2 c .7
    _w_jsonl(logs / "scene_gate.jsonl", _gate_rows(labels))
    m = _manifest(priors={"a": 0.5, "b": 0.3, "c": 0.2})  # diffs .4 / .1 / .5
    rep = _build(manifest=m, logs=logs)
    c = _check(rep, "class_prior_drift")
    assert c["status"] == "WARN"
    assert c["evidence"]["max_abs_diff"]["class"] == "c"
    assert c["evidence"]["max_abs_diff"]["abs_diff"] == 0.5
    assert rep["status"] == "WARN"
    assert c["provenance"]["dataset_version"] == "abcd0123abcd4567"


def test_class_prior_drift_pass_and_not_run(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "scene_gate.jsonl", _gate_rows(["game_wide"] * 5 + ["closeup"] * 5))
    m = _manifest(priors={"game_wide": 0.5, "closeup": 0.5})
    rep = _build(manifest=m, logs=logs)
    assert _check(rep, "class_prior_drift")["status"] == "PASS"

    rep2 = _build(manifest=_manifest(), logs=logs)  # no baseline in manifest
    assert _check(rep2, "class_prior_drift")["status"] == "NOT_RUN"


# ---------------------------------------------------------------- review ratio
def test_review_ratio_warn_with_provenance(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    statuses = ["human_confirmed"] * 8 + ["reconfirm_needed"] * 2  # 0.2 > 0.10
    _w_jsonl(logs / "review_queue.jsonl", _review_rows(statuses))
    rep = _build(logs=logs)
    c = _check(rep, "review_ratio")
    assert c["status"] == "WARN"
    assert c["evidence"]["review_ratio"] == 0.2
    assert c["provenance"]["input_sha256"] == "MISSING"
    assert rep["status"] == "WARN"


def test_review_ratio_unknown_and_empty_fail(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "gate.jsonl",
             _gate_rows(["unknown"] * 6 + ["game_wide"] * 4))  # 0.6 > 0.5
    rep = _build(logs=logs)
    c = _check(rep, "review_ratio")
    assert c["status"] == "FAIL"
    assert c["evidence"]["unknown_ratio"] == 0.6

    logs2 = tmp_path / "logs2"
    logs2.mkdir()
    _w_jsonl(logs2 / "gate.jsonl",
             _gate_rows([""] * 6 + ["game_wide"] * 4))  # empty labels 0.6 > 0.5
    rep2 = _build(logs=logs2)
    assert _check(rep2, "review_ratio")["status"] == "FAIL"
    assert _check(rep2, "review_ratio")["evidence"]["empty_ratio"] == 0.6


# ---------------------------------------------------------------- decode errors
def test_decode_errors_bad_lines_and_missing_dir(tmp_path):
    logs = tmp_path / "logs 坏行"
    logs.mkdir()
    (logs / "bad.jsonl").write_text(
        '{"frame": 0, "count": 5}\n{not json\n[1, 2]\n{"frame": 1, "count": 6}\n',
        encoding="utf-8")
    rep = _build(logs=logs)
    de = rep["decode_errors"]
    assert de["count"] == 2  # bad JSON line + non-object line; good rows survive
    assert de["samples"][0]["file"].endswith("bad.jsonl")
    assert de["samples"][0]["line"] == 2
    c = _check(rep, "detection_drop")
    assert c["status"] == "PASS" and c["evidence"]["frames"] == 2
    json.loads(json.dumps(rep))  # whole report stays parseable

    rep2 = _build(logs=tmp_path / "不存在 目录")
    assert rep2["decode_errors"]["count"] == 1
    assert "does not exist" in rep2["decode_errors"]["samples"][0]["error"]


# ------------------------------------------------------------------ ffmpeg
def test_ffmpeg_fail_counts(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "ffmpeg.jsonl", [
        {"exit_code": 0, "cmd": "ffmpeg -i a.mp4"},
        {"exit_code": 0},
        {"exit_code": 3, "cmd": "ffmpeg -i b.mp4"},
    ])
    rep = _build(logs=logs)
    c = _check(rep, "ffmpeg_fail")
    assert c["status"] == "FAIL"
    assert c["evidence"]["nonzero_exit_count"] == 1
    assert c["evidence"]["samples"][0]["exit_code"] == 3
    assert rep["status"] == "FAIL"

    logs2 = tmp_path / "logs2"
    logs2.mkdir()
    _w_jsonl(logs2 / "ffmpeg.jsonl", [{"exit_code": 0}, {"exit_code": 0}])
    assert _check(_build(logs=logs2), "ffmpeg_fail")["status"] == "PASS"

    logs3 = tmp_path / "logs3"
    logs3.mkdir()
    assert _check(_build(logs=logs3), "ffmpeg_fail")["status"] == "NOT_RUN"


# -------------------------------------------------------------------- metrics
def test_metrics_all_not_run_without_inputs(tmp_path):
    logs = tmp_path / "空 logs"
    logs.mkdir()
    rep = _build(logs=logs)
    assert set(rep["metrics"]) == set(METRIC_KEYS)
    for v in rep["metrics"].values():
        assert v == {"status": "NOT_RUN"}

    rep2 = qr.build_quality_report()  # nothing provided at all: no crash
    assert rep2["decode_errors"]["count"] == 1
    assert all(v == {"status": "NOT_RUN"} for v in rep2["metrics"].values())


def test_metrics_ignore_historical_quality_report(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_json(logs / "quality_report.json", {
        "schema_version": "quality_report.v1", "status": "PASS",
        "detection_mAP": 0.99, "latency_ms": [1, 2, 3]})
    rep = _build(logs=logs)
    assert rep["metrics"]["detection_mAP"] == {"status": "NOT_RUN"}
    assert rep["metrics"]["latency_p50_p95_p99"] == {"status": "NOT_RUN"}
    assert "quality_report.json" in rep["decode_errors"]["skipped_historical_reports"]
    assert rep["decode_errors"]["count"] == 0  # skipped, not a decode error


def test_latency_quantiles_hand_computed(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_json(logs / "latency.json", {"latency_ms": list(range(1, 101))})  # 1..100
    m = _build(logs=logs)["metrics"]["latency_p50_p95_p99"]
    assert m["status"] == "MEASURED"
    assert m["n"] == 100 and m["unit"] == "ms"
    assert m["p50"] == 50.0  # nearest-rank: 50th of 100
    assert m["p95"] == 95.0
    assert m["p99"] == 99.0


def test_latency_quantiles_small_array(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "lat.jsonl", [{"latency_ms": [10, 20, 30, 40, 50]}])
    m = _build(logs=logs)["metrics"]["latency_p50_p95_p99"]
    # nearest-rank on n=5: p50 -> 3rd (30), p95/p99 -> 5th (50)
    assert (m["p50"], m["p95"], m["p99"]) == (30.0, 50.0, 50.0)


def test_metrics_measured_passthrough(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_json(logs / "metrics 本场.json", {
        "detection_mAP": 0.62, "MOTA": 0.71, "IDF1": 0.68, "pose_OKS": 0.81,
        "effective_fps": 27.5,
        "scene_confusion": {"game_wide": {"game_wide": 90, "closeup": 10}}})
    metrics = _build(logs=logs)["metrics"]
    assert metrics["detection_mAP"] == {"status": "MEASURED", "value": 0.62,
                                        "source": "metrics 本场.json"}
    assert metrics["tracking_MOTA_IDF1"]["value"] == {"MOTA": 0.71, "IDF1": 0.68}
    assert metrics["pose_OKS"]["value"] == 0.81
    assert metrics["effective_fps"]["value"] == 27.5
    assert metrics["scene_confusion"]["value"]["game_wide"]["closeup"] == 10
    assert metrics["queue_backlog"] == {"status": "NOT_RUN"}


def test_queue_backlog_measured_from_review_rows(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "review_queue.jsonl",
             _review_rows(["human_confirmed"] * 7))  # below warn threshold
    metrics = _build(logs=logs)["metrics"]
    assert metrics["queue_backlog"]["status"] == "MEASURED"
    assert metrics["queue_backlog"]["value"] == 7


# -------------------------------------------------------------- reconciliation
def test_reconciliation_fail_pass_not_run_unmatched(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "stats.jsonl", [{"stat": "amen_oncourt_frames", "value": 800}])
    cfg = {"reconciliation_targets": {"amen_oncourt_frames": 1000}}

    rep = _build(logs=logs, config=cfg)  # 20% off -> FAIL
    c = _check(rep, "reconciliation")
    assert c["status"] == "FAIL"
    assert c["evidence"]["failed"][0]["stat"] == "amen_oncourt_frames"
    assert c["evidence"]["failed"][0]["rel_diff"] == 0.2
    assert rep["status"] == "FAIL"

    _w_jsonl(logs / "stats.jsonl", [{"stat": "amen_oncourt_frames", "value": 980}])
    rep2 = _build(logs=logs, config=cfg)  # 2% off -> PASS
    assert _check(rep2, "reconciliation")["status"] == "PASS"

    rep3 = _build(logs=logs, config={})  # no targets -> NOT_RUN
    assert _check(rep3, "reconciliation")["status"] == "NOT_RUN"

    rep4 = _build(logs=logs, config={"reconciliation_targets": {
        "amen_oncourt_frames": 1000, "unmeasured_stat": 5}})
    c4 = _check(rep4, "reconciliation")  # target with no measurement -> WARN
    assert c4["status"] == "WARN"
    assert c4["evidence"]["unmatched_targets"] == ["unmeasured_stat"]


# ---------------------------------------------------------------- aggregation
def test_overall_status_aggregation(tmp_path):
    ok = tmp_path / "ok"
    ok.mkdir()
    _w_jsonl(ok / "detections.jsonl", _det_rows(0, 20, 40))
    assert _build(logs=ok, config={"thresholds": {"bucket_frames": 10}})["status"] == "PASS"

    warn = tmp_path / "warn"
    warn.mkdir()
    _w_jsonl(warn / "detections.jsonl", _det_rows(0, 20, 40))
    _w_jsonl(warn / "review_queue.jsonl",
             _review_rows(["human_confirmed"] * 8 + ["reconfirm_needed"] * 2))
    rep_w = _build(logs=warn, config={"thresholds": {"bucket_frames": 10}})
    assert rep_w["status"] == "WARN"  # any WARN, no FAIL

    fail = tmp_path / "fail"
    fail.mkdir()
    _w_jsonl(fail / "detections.jsonl", _det_rows(0, 10, 100) + _det_rows(10, 20, 10))
    _w_jsonl(fail / "review_queue.jsonl",
             _review_rows(["human_confirmed"] * 8 + ["reconfirm_needed"] * 2))
    rep_f = _build(logs=fail, config={"thresholds": {"bucket_frames": 10}})
    assert rep_f["status"] == "FAIL"  # FAIL dominates WARN


# ----------------------------------------------------------------- thresholds
def test_thresholds_provisional_marks(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "detections.jsonl", _det_rows(0, 20, 40))
    rep = _build(logs=logs, config={"thresholds": {"bucket_frames": 10}})
    eff = rep["thresholds_effective"]
    assert eff["bucket_frames"] == {"value": 10, "provisional": False}
    assert eff["detection_drop_ratio"] == {"value": 0.5, "provisional": True}
    used = _check(rep, "detection_drop")["thresholds_used"]
    assert used["bucket_frames"]["provisional"] is False
    assert used["detection_drop_ratio"] == {"value": 0.5, "provisional": True}

    rep_all_default = _build(config=None)
    assert all(v["provisional"] for v in rep_all_default["thresholds_effective"].values())

    rep_bad = _build(logs=logs, config={"thresholds": {"bucket_frames": "bogus"}})
    assert rep_bad["thresholds_effective"]["bucket_frames"]["provisional"] is True
    assert "note" in rep_bad["thresholds_effective"]["bucket_frames"]


# ----------------------------------------------------------------- bad inputs
def test_bad_inputs_missing_and_zero_byte(tmp_path):
    missing_dir = tmp_path / "missing 帧 目录"
    zero_model = tmp_path / "model 空.pt"
    zero_model.write_bytes(b"")
    good_dir = tmp_path / "good"
    good_dir.mkdir()
    m = _manifest(inputs={
        "frames_dir": {"path": str(missing_dir), "kind": "dir", "sha256": "UNVERIFIED"},
        "model_path": {"path": str(zero_model), "kind": "file", "sha256": "x"},
    })
    rep = _build(manifest=m)
    c = _check(rep, "bad_inputs")
    assert c["status"] == "FAIL"
    assert c["evidence"]["bad_count"] == 2
    assert c["evidence"]["missing_paths"][0]["input"] == "manifest:frames_dir"
    assert c["evidence"]["zero_byte_files"][0]["path"] == str(zero_model)

    m_ok = _manifest(inputs={"frames_dir": {"path": str(good_dir), "kind": "dir"}})
    assert _check(_build(manifest=m_ok), "bad_inputs")["status"] == "PASS"


# ----------------------------------------------------------------------- CLI
def test_cli_report_and_overwrite_refusal(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "detections.jsonl", _det_rows(0, 20, 40))
    manifest_path = tmp_path / "manifest.json"
    _w_json(manifest_path, _manifest(inputs={}))
    state_path = tmp_path / "state t-1.json"
    _w_json(state_path, {"schema_version": "batch_task_state.v1",
                         "task_id": "t-1", "run_id": "run-质检-1",
                         "status": "succeeded", "attempts": 1,
                         "dataset_version": "abcd0123abcd4567",
                         "output_dir": str(tmp_path / "out")})
    config_path = tmp_path / "config.json"
    _w_json(config_path, {"thresholds": {"bucket_frames": 10}})
    out_dir = tmp_path / "artifacts 质检"

    rc = qr.main(["report", "--manifest", str(manifest_path), "--state", str(state_path),
                  "--logs-dir", str(logs), "--config", str(config_path), "-o", str(out_dir)])
    assert rc == 0
    target = out_dir / "quality_report.json"
    doc = json.loads(target.read_text(encoding="utf-8"))
    assert doc["schema_version"] == "quality_report.v1"
    assert doc["provenance"]["run_id"] == "run-质检-1"
    assert doc["state_summary"]["by_status"] == {"succeeded": 1}

    before = target.read_bytes()
    rc2 = qr.main(["report", "--manifest", str(manifest_path), "--state", str(state_path),
                   "--logs-dir", str(logs), "--config", str(config_path), "-o", str(out_dir)])
    assert rc2 == 3  # refuses to overwrite
    assert target.read_bytes() == before


def test_cli_subprocess_smoke(tmp_path):
    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "ffmpeg.jsonl", [{"exit_code": 3, "cmd": "ffmpeg -i x.mp4"}])
    out_dir = tmp_path / "out 子进程"
    argv = [PY, str(SCRIPT), "report", "--logs-dir", str(logs), "-o", str(out_dir)]
    r1 = subprocess.run(argv, capture_output=True, text=True, shell=False)
    assert r1.returncode == 1, r1.stdout + r1.stderr  # ffmpeg FAIL -> exit 1
    assert (out_dir / "quality_report.json").exists()
    r2 = subprocess.run(argv, capture_output=True, text=True, shell=False)
    assert r2.returncode == 3  # overwrite refused
    assert "refusing to overwrite" in r2.stderr


# ------------------------------------------------- T1/T2 schema handshake smoke
def test_t1_t2_products_schema_smoke(tmp_path):
    # real T1 RunManifest over Chinese/space-named inputs
    frames = tmp_path / "帧 数据" / "frames"
    labels = tmp_path / "标注 快照"
    model = tmp_path / "模型 dir" / "best.pt"
    for d in (frames, labels, model.parent):
        d.mkdir(parents=True, exist_ok=True)
    (frames / "f0001.jpg").write_bytes(b"\xff\xd8" + b"A" * 512)
    (labels / "labels.json").write_text('{"v": 1}', encoding="utf-8")
    model.write_bytes(b"MODEL-BYTES" * 32)
    config = {"class_prior": {"game_wide": 0.9, "closeup": 0.1},
              "thresholds": {"bucket_frames": 5},
              "reconciliation_targets": {}}
    m = rm.build_run_manifest(frames_dir=frames, labels_dir=labels, model_path=model,
                              config=config, code_sha="a" * 40, run_id="smoke-run")
    assert m["status"] == "PASS"

    # real T2 task execution -> batch_task_state.v1 on disk
    out_dir = tmp_path / "输出 目录"
    state_dir = tmp_path / "状态 目录"
    task = {"task_id": "smoke-任务 甲", "argv": [PY, "-c", "print('ok')"],
            "output_dir": str(out_dir), "fingerprint": "fp-1",
            "dataset_version": m["dataset_version"]}
    result = br.run_task(task, state_dir=str(state_dir), run_id="smoke-run",
                         backoff_base=0.0, sleep=lambda s: None,
                         echo=lambda *a, **k: None)
    assert result["outcome"] == "succeeded"

    logs = tmp_path / "logs"
    logs.mkdir()
    _w_jsonl(logs / "scene_gate.jsonl",
             _gate_rows(["game_wide"] * 8 + ["unknown"] * 2))  # unknown .2 ok

    rep = qr.build_quality_report(m, state_dir, logs, config)
    assert rep["schema_version"] == "quality_report.v1"
    assert rep["status"] == "PASS"
    assert rep["provenance"]["run_id"] == "smoke-run"
    assert rep["provenance"]["dataset_version"] == m["dataset_version"]
    assert rep["provenance"]["input_sha256"]["frames_dir"] == \
        m["inputs"]["frames_dir"]["sha256"]
    assert rep["provenance"]["output_sha256"] == "MISSING"  # T2 state has none
    assert rep["state_summary"]["by_status"] == {"succeeded": 1}
    assert rep["decode_errors"]["count"] == 0
    json.loads(json.dumps(rep))  # fully parseable
