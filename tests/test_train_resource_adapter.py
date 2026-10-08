"""Tests for tools/riskfix/train_resource_adapter.py (TrainResourceAdapter v1).

Pure pytest + stdlib + tmp_path; no GPU required, green on Windows / Linux / macOS.
Covers: TrainingSpec fully caller-provided (no magic defaults), probe_budget
NOT_RUN without nvidia-smi, plan_batch tier selection + OOM backoff sequence
(8→4→2→1 with floor), grad_accum ceiling, CheckpointTracker save/resume
roundtrip + atomicity + CORRUPT path, WallTimeGuard timeout semantics (timeout
never reported as COMPLETED), mock_train end-to-end (save→resume→early stop),
run_manifest_line field completeness, and the CLI --mock-train smoke run.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOLS_RISKFIX = Path(__file__).resolve().parents[1] / "tools" / "riskfix"
sys.path.insert(0, str(TOOLS_RISKFIX))

import train_resource_adapter as tra  # noqa: E402

PY = sys.executable
SCRIPT = TOOLS_RISKFIX / "train_resource_adapter.py"
CODE_SHA = "c" * 40


# ------------------------------------------------------------------- TrainingSpec

def test_spec_all_params_external_via_config():
    cfg = {"batch": 7, "imgsz": 960, "device": "cuda:1", "max_runtime_s": 3600,
           "grad_accum": 3, "resume_from": "last"}
    spec = tra.TrainingSpec.from_config(cfg)
    assert spec.batch == 7 and spec.imgsz == 960
    assert spec.device == "cuda:1" and spec.max_runtime_s == 3600
    assert spec.grad_accum == 3 and spec.resume_from == "last"
    # a second, completely different set of values is honoured identically
    cfg2 = {"batch": 2, "imgsz": 576, "device": "cpu", "max_runtime_s": 60,
            "grad_accum": 8, "resume_from": "best"}
    spec2 = tra.TrainingSpec.from_config(cfg2)
    assert (spec2.batch, spec2.imgsz, spec2.device, spec2.max_runtime_s,
            spec2.grad_accum, spec2.resume_from) == (2, 576, "cpu", 60.0, 8, "best")


def test_spec_from_cli_args():
    spec = tra.TrainingSpec.from_args(
        ["--batch", "4", "--imgsz", "640", "--device", "cpu",
         "--max-runtime-s", "120", "--grad-accum", "2", "--resume-from", "best"])
    assert spec.batch == 4 and spec.imgsz == 640 and spec.device == "cpu"
    assert spec.max_runtime_s == 120.0 and spec.grad_accum == 2
    assert spec.resume_from == "best"


def test_spec_requires_batch_and_imgsz_no_magic_defaults():
    with pytest.raises(ValueError, match="batch"):
        tra.TrainingSpec.from_config({"imgsz": 640})
    with pytest.raises(ValueError, match="imgsz"):
        tra.TrainingSpec.from_config({"batch": 8})
    # optional fields default to None (unspecified), never to a magic value
    spec = tra.TrainingSpec.from_config({"batch": 8, "imgsz": 640})
    assert spec.device is None and spec.max_runtime_s is None
    assert spec.grad_accum is None and spec.resume_from is None


def test_spec_rejects_invalid_values():
    with pytest.raises(ValueError):
        tra.TrainingSpec(batch=0, imgsz=640)
    with pytest.raises(ValueError):
        tra.TrainingSpec(batch=8, imgsz=-1)
    with pytest.raises(ValueError):
        tra.TrainingSpec(batch=8, imgsz=640, max_runtime_s=-5)
    with pytest.raises(ValueError):
        tra.TrainingSpec(batch=8, imgsz=640, grad_accum=0)
    with pytest.raises(ValueError):
        tra.TrainingSpec(batch=8, imgsz=640, resume_from="")


# -------------------------------------------------------------------- probe_budget

def test_probe_budget_not_run_without_nvidia_smi(tmp_path, monkeypatch):
    # PATH without nvidia-smi anywhere -> deterministic NOT_RUN on any host
    monkeypatch.setenv("PATH", str(tmp_path))
    result = tra.probe_budget()
    assert result["status"] == "NOT_RUN"
    assert result["reason"] == "no_nvidia_smi"
    assert "vram_total_mb" not in result  # never fabricates numbers


def test_probe_budget_parses_nvidia_smi_csv(monkeypatch):
    class FakeProc:
        returncode = 0
        stdout = "8188 MiB, 6623 MiB\n"
        stderr = ""
    def fake_run(cmd, **kwargs):
        assert cmd[0] == "nvidia-smi" and "memory.total,memory.free" in cmd[1]
        return FakeProc()
    import shutil as _shutil
    monkeypatch.setattr(_shutil, "which", lambda name: "C:/fake/nvidia-smi.exe")
    monkeypatch.setattr(tra.subprocess, "run", fake_run)
    result = tra.probe_budget()
    assert result["status"] == "OK"
    assert result["vram_total_mb"] == 8188 and result["vram_free_mb"] == 6623
    assert result["source"] == "nvidia_smi"


def test_probe_budget_nvidia_smi_nonzero_exit(monkeypatch):
    import shutil as _shutil
    monkeypatch.setattr(_shutil, "which", lambda name: "x")
    class FakeProc:
        returncode = 1
        stdout = ""
        stderr = "err"
    monkeypatch.setattr(tra.subprocess, "run", lambda cmd, **kw: FakeProc())
    result = tra.probe_budget()
    assert result["status"] == "NOT_RUN"
    assert result["reason"] == "nvidia_smi_exit_1"


# ---------------------------------------------------------------------- plan_batch

def test_plan_batch_vram_tier_selection():
    policy = {"8GB": 4, "16GB": 12}
    # 8188 MiB card (RTX 4070) -> 8GB tier
    r = tra.plan_batch(8, vram_total_mb=8188, vram_free_mb=6600, policy=policy)
    assert r["batch"] == 4 and r["tier"] == "8GB"
    # 16384 MiB card -> largest qualifying tier
    r16 = tra.plan_batch(8, vram_total_mb=16384, policy=policy)
    assert r16["batch"] == 12 and r16["tier"] == "16GB"
    # card smaller than every declared tier -> smallest declared batch (conservative)
    r_small = tra.plan_batch(8, vram_total_mb=4096, policy=policy)
    assert r_small["batch"] == 4 and r_small["tier_note"] == "below_smallest_tier_used_smallest_batch"
    # no VRAM info -> caller's base batch kept untouched (no magic pick)
    r_novram = tra.plan_batch(8, policy=policy)
    assert r_novram["batch"] == 8 and r_novram["tier_note"] == "no_vram_info_base_batch_kept"
    # no policy -> pure passthrough of base_batch
    assert tra.plan_batch(6, vram_total_mb=8188)["batch"] == 6


def test_plan_batch_bad_policy_raises():
    with pytest.raises(ValueError):
        tra.plan_batch(8, policy={"8GB": 0})
    with pytest.raises(ValueError):
        tra.plan_batch(8, policy={"banana": 4})
    with pytest.raises(ValueError):
        tra.plan_batch(8, policy={"effective_batch": 0})


def test_grad_accum_ceiling():
    # effective 16 / batch 4 -> 4
    r = tra.plan_batch(8, vram_total_mb=8188, policy={"8GB": 4, "effective_batch": 16})
    assert r["grad_accum"] == 4
    # effective 18 / batch 4 -> ceil(4.5) = 5
    r2 = tra.plan_batch(8, vram_total_mb=8188, policy={"8GB": 4, "effective_batch": 18})
    assert r2["grad_accum"] == 5
    # batch >= effective -> no accumulation
    r3 = tra.plan_batch(16, policy={"effective_batch": 8})
    assert r3["grad_accum"] == 1


def test_oom_backoff_sequence_8_4_2_then_floor():
    bo = tra.OOMBackoff(coefficient=0.5, min_batch=1)
    assert bo.next_batch(8) == 4
    assert bo.next_batch(4) == 2
    assert bo.next_batch(2) == 1
    last = bo.next_batch(1)
    assert last == 1 and bo.trail[-1]["floor"] is True
    assert [(e["from"], e["to"]) for e in bo.trail] == [(8, 4), (4, 2), (2, 1), (1, 1)]


def test_batch_planner_oom_updates_batch_and_accum():
    planner = tra.BatchPlanner({"oom_backoff": 0.5, "effective_batch": 16})
    plan = planner.initial(8, vram_total_mb=None)
    assert plan["batch"] == 8 and plan["grad_accum"] == 2
    nxt = planner.on_oom()  # caller reported OOM at batch 8
    assert nxt == 4
    assert planner.plan["batch"] == 4 and planner.plan["grad_accum"] == 4
    assert planner.on_oom(4) == 2
    assert len(planner.trail) == 2


# ---------------------------------------------------------------- CheckpointTracker

def _tracker_dir(tmp_path: Path) -> Path:
    d = tmp_path / "ckpt"
    d.mkdir()
    return d


def test_checkpoint_save_resume_roundtrip(tmp_path):
    d = _tracker_dir(tmp_path)
    tracker = tra.CheckpointTracker(d)
    meta = tracker.save(step=120, seed=42, dataset_version="ds-abc123",
                        config_sha256="f" * 64, code_sha=CODE_SHA,
                        optimizer={"lr": 1e-4}, scheduler={"name": "cos"},
                        global_step=120, extra={"imgsz": 960})
    assert meta["schema_version"] == tra.CHECKPOINT_META_SCHEMA
    assert meta["created_at_utc"]  # UTC timestamp present
    assert (d / tra.CheckpointTracker.META_FILENAME).is_file()
    (d / tra.CheckpointTracker.HISTORY_FILENAME).is_file()

    resumed = tra.CheckpointTracker().resume(d)
    assert resumed["status"] == "OK"
    # field names preserved (values are caller-provided)
    for key, expected in [("step", 120), ("global_step", 120), ("seed", 42),
                          ("dataset_version", "ds-abc123"),
                          ("config_sha256", "f" * 64), ("code_sha", CODE_SHA)]:
        assert resumed[key] == expected
    assert resumed["optimizer"] == {"lr": 1e-4}
    assert resumed["scheduler"] == {"name": "cos"}
    assert resumed["extra"] == {"imgsz": 960}


def test_checkpoint_save_is_atomic_no_tmp_leftovers(tmp_path):
    d = _tracker_dir(tmp_path)
    tracker = tra.CheckpointTracker(str(d))
    for step in (1, 2, 3):
        tracker.save(dir=str(d), step=step, seed=0, dataset_version="v",
                     config_sha256="a", code_sha="b")
    leftovers = [p.name for p in d.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []
    resumed = tracker.resume(str(d))
    assert resumed["status"] == "OK" and resumed["step"] == 3  # most recent


def test_checkpoint_resume_corrupt_json_returns_corrupt_not_crash(tmp_path):
    d = _tracker_dir(tmp_path)
    (d / tra.CheckpointTracker.META_FILENAME).write_text("{not valid json!!", encoding="utf-8")
    out = tra.CheckpointTracker().resume(d)
    assert out["status"] == "CORRUPT"
    assert out["path"].endswith(tra.CheckpointTracker.META_FILENAME)
    # wrong schema_version is also corrupt, not a silent accept
    (d / tra.CheckpointTracker.META_FILENAME).write_text(
        json.dumps({"schema_version": "something.else", "step": 1}), encoding="utf-8")
    assert tra.CheckpointTracker().resume(d)["status"] == "CORRUPT"


def test_checkpoint_resume_missing_dir_and_best_kind(tmp_path):
    out = tra.CheckpointTracker().resume(tmp_path / "nope")
    assert out["status"] == "NOT_FOUND"
    d = _tracker_dir(tmp_path)
    tracker = tra.CheckpointTracker(d)
    tracker.save(step=5, seed=1, dataset_version="v", config_sha256="a", code_sha="b",
                 kind="best")
    assert not (d / tra.CheckpointTracker.META_FILENAME).exists()
    assert tracker.resume(d, which="last")["status"] == "NOT_FOUND"
    best = tracker.resume(d, which="best")
    assert best["status"] == "OK" and best["step"] == 5


def test_resolve_resume_maps_spec_keywords(tmp_path):
    d = _tracker_dir(tmp_path)
    tracker = tra.CheckpointTracker(d)
    tracker.save(step=9, seed=1, dataset_version="v", config_sha256="a", code_sha="b")
    assert tra.resolve_resume(tracker, d, None)["status"] == "NO_RESUME"
    assert tra.resolve_resume(tracker, d, "last")["status"] == "OK"
    # a concrete path string is read directly
    meta_path = d / tra.CheckpointTracker.META_FILENAME
    assert tra.resolve_resume(tracker, d, str(meta_path))["step"] == 9


# -------------------------------------------------------------------- WallTimeGuard

def test_wall_time_guard_timeout_never_completed():
    guard = tra.WallTimeGuard(0.0)  # deadline already reached
    assert guard.should_stop() is True
    guard.mark_completed()  # late completion attempt must NOT become COMPLETED
    assert guard.final_status() == "TIME_BUDGET_EXHAUSTED"


def test_wall_time_guard_real_sleep_timeout():
    guard = tra.WallTimeGuard(0.05)
    assert guard.should_stop() is False
    assert guard.final_status() == "RUNNING"
    time.sleep(0.08)
    assert guard.should_stop() is True
    assert guard.final_status() == "TIME_BUDGET_EXHAUSTED"


def test_wall_time_guard_completed_within_budget():
    guard = tra.WallTimeGuard(10.0)
    guard.mark_completed()
    assert guard.final_status() == "COMPLETED"
    assert guard.elapsed_s() >= 0.0


def test_wall_time_guard_no_deadline_and_validation():
    guard = tra.WallTimeGuard(None)
    assert guard.should_stop() is False
    guard.mark_completed()
    assert guard.final_status() == "COMPLETED"
    with pytest.raises(ValueError):
        tra.WallTimeGuard(-1)


# ---------------------------------------------------------------- run_manifest_line

def test_run_manifest_line_fields_complete(tmp_path):
    d = _tracker_dir(tmp_path)
    tracker = tra.CheckpointTracker(d)
    tracker.save(step=10, seed=7, dataset_version="ds-v1",
                 config_sha256="e" * 64, code_sha=CODE_SHA)
    spec = tra.TrainingSpec.from_config(
        {"batch": 4, "imgsz": 960, "device": "cuda", "max_runtime_s": 600,
         "grad_accum": 4, "resume_from": "last"})
    probe_stub = {"status": "NOT_RUN", "reason": "no_nvidia_smi"}
    line = tra.run_manifest_line(spec, tracker, probe=probe_stub)
    assert line["schema_version"] == tra.RUN_MANIFEST_LINE_SCHEMA
    assert line["args"] == spec.to_dict()
    assert line["dataset_version"] == "ds-v1"
    assert line["config_sha256"] == "e" * 64
    assert line["code_sha"] == CODE_SHA
    assert line["seed"] == 7
    assert line["probe"] == probe_stub  # pre-computed probe passed through verbatim
    assert line["checkpoint_sha256"] and len(line["checkpoint_sha256"]) == 64


def test_run_manifest_line_without_checkpoint(tmp_path):
    tracker = tra.CheckpointTracker(tmp_path / "empty")
    spec = tra.TrainingSpec(batch=8, imgsz=640)
    line = tra.run_manifest_line(spec, tracker, probe={"status": "NOT_RUN",
                                                       "reason": "no_nvidia_smi"})
    assert line["dataset_version"] is None
    assert line["checkpoint_sha256"] is None
    assert line["probe"]["status"] == "NOT_RUN"


# ------------------------------------------------------------------- mock-train

def test_mock_train_completed_run_with_oom_backoff(tmp_path):
    summary = tra.mock_train(steps=6, base_batch=8, imgsz=960,
                             ckpt_dir=str(tmp_path / "ck"), device="cpu",
                             oom_at=[2], policy={"oom_backoff": 0.5,
                                                 "effective_batch": 8},
                             dataset_version="ds-mock", config={"a": 1},
                             code_sha=CODE_SHA, seed=42)
    assert summary["final_status"] == "COMPLETED"
    assert summary["steps_executed"] == 6
    assert summary["batch_initial"] == 8
    assert summary["batch_final"] == 4  # OOM at step 2 -> 8→4
    assert [(e["from"], e["to"]) for e in summary["oom_backoff_trail"]] == [(8, 4)]
    assert summary["resume_status"] == "OK"
    assert summary["manifest"]["dataset_version"] == "ds-mock"
    assert summary["manifest"]["checkpoint_sha256"]
    # checkpoint file really on disk with full schema
    meta = json.loads((tmp_path / "ck" / tra.CheckpointTracker.META_FILENAME)
                      .read_text(encoding="utf-8"))
    assert meta["seed"] == 42 and meta["dataset_version"] == "ds-mock"
    assert meta["config_sha256"] == tra.hash_config({"a": 1})


def test_mock_train_early_stop_on_deadline(tmp_path):
    summary = tra.mock_train(steps=50, base_batch=4, imgsz=640,
                             ckpt_dir=str(tmp_path / "ck2"), device="cpu",
                             max_runtime_s=0.05, step_delay_s=0.02, ckpt_every=1,
                             dataset_version="ds-t", config=None, code_sha="",
                             seed=1)
    assert summary["final_status"] == "TIME_BUDGET_EXHAUSTED"
    assert summary["stopped_early"] is True
    assert 0 < summary["steps_executed"] < 50  # some progress, then wall-time stop
    assert summary["resume_status"] == "OK"  # latest checkpoint still resumable
    assert summary["resumed_step"] == summary["steps_executed"]


def test_mock_train_cli_smoke(tmp_path):
    ckpt = tmp_path / "ck3"
    cmd = [PY, str(SCRIPT), "--mock-train", "--steps", "4", "--base-batch", "8",
           "--imgsz", "640", "--device", "cpu", "--ckpt-dir", str(ckpt),
           "--oom-at", "1", "--dataset-version", "ds-cli",
           "--config-json", '{"k": 1}', "--code-sha", CODE_SHA, "--seed", "3",
           "--policy-json", '{"oom_backoff": 0.5}']
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    summary = json.loads(proc.stdout)
    assert summary["final_status"] == "COMPLETED"
    assert summary["batch_final"] == 4
    assert summary["manifest"]["args"]["imgsz"] == 640
    assert summary["manifest"]["code_sha"] == CODE_SHA


def test_probe_cli_smoke():
    proc = subprocess.run([PY, str(SCRIPT), "probe"], capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0
    out = json.loads(proc.stdout)
    assert out["status"] in ("OK", "NOT_RUN")  # host-dependent, both are honest
