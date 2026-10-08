"""Tests for basketjev/train/batch_runner.py (batch_manifest.v1 runner).

Pure pytest + stdlib + tmp_path; green on Windows / Linux / macOS.
Child processes use sys.executable with ``-c`` micro-scripts (argv list form,
never shell). Covers: mixed success/failure batch semantics + state fields,
resume via SKIPPED_CACHED (only failed tasks re-executed, attempt logs never
overwritten), identity triple change (fingerprint / dataset_version /
output_dir) forcing a rerun, eval failure -> needs_review (and not cached),
Chinese/space paths end-to-end, dry-run writing nothing, CLI relative-path
resolution against the manifest directory, retry with exponential backoff
sequence + atomic (json.load-able) state, spawn failure handling.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BASKETJEV_TRAIN = Path(__file__).resolve().parents[1] / "basketjev" / "train"
sys.path.insert(0, str(BASKETJEV_TRAIN))

import batch_runner as br  # noqa: E402

PY = sys.executable
SCRIPT = BASKETJEV_TRAIN / "batch_runner.py"

# appends one line per invocation, exit code driven by `mode` ("ok" -> 0, else 3)
MARK_SCRIPT = (
    "import sys\n"
    "path, mode = sys.argv[1], sys.argv[2]\n"
    "with open(path, 'a', encoding='utf-8') as fh:\n"
    "    fh.write('x\\n')\n"
    "sys.exit(0 if mode == 'ok' else 3)\n"
)
# appends one line per invocation; succeeds only once the file has >= need lines
FLAKY_SCRIPT = (
    "import sys\n"
    "path, need = sys.argv[1], int(sys.argv[2])\n"
    "with open(path, 'a', encoding='utf-8') as fh:\n"
    "    fh.write('x\\n')\n"
    "with open(path, 'r', encoding='utf-8') as fh:\n"
    "    n = sum(1 for _ in fh)\n"
    "sys.exit(0 if n >= need else 1)\n"
)
WRITE_SCRIPT = (
    "import sys\n"
    "with open(sys.argv[1], 'w', encoding='utf-8') as fh:\n"
    "    fh.write('model')\n"
)


def _task(task_id, argv, output_dir, fingerprint="fp-1", dataset_version="dsv-1", **kw):
    task = {"task_id": task_id, "argv": argv, "output_dir": str(output_dir),
            "fingerprint": fingerprint, "dataset_version": dataset_version}
    task.update(kw)
    return task


def _write_manifest(tmp_path, tasks, state_dir=None, run_id="rb-test", name="batch manifest.json"):
    doc = {"schema_version": "batch_manifest.v1", "run_id": run_id,
           "state_dir": str(state_dir if state_dir is not None else tmp_path / "状态 state dir"),
           "tasks": tasks}
    path = tmp_path / name
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _run(manifest_path, **kw):
    loaded = br.load_batch_manifest(str(manifest_path))
    kw.setdefault("backoff_base", 0.0)
    rc = br.run_batch(loaded, **kw)
    return rc, loaded


def _count(marker: Path) -> int:
    return marker.read_text(encoding="utf-8").count("x\n")


def _state(loaded, task_id) -> dict:
    path = Path(loaded["state_dir"]) / br.state_filename(task_id)
    assert path.exists(), f"missing state file {path}"
    return json.loads(path.read_text(encoding="utf-8"))  # atomic -> always loadable


# ----------------------------------------------------------- batch semantics

def test_one_success_one_fail_batch_nonzero(tmp_path, capsys):
    marker = tmp_path / "mark ok.txt"
    tasks = [
        _task("ok-task", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], tmp_path / "out ok"),
        _task("fail-task", [PY, "-c", "raise SystemExit(3)"], tmp_path / "out fail",
              max_attempts=1),
    ]
    rc, loaded = _run(_write_manifest(tmp_path, tasks))
    assert rc == 1  # one failure can never masquerade as batch success

    s_ok = _state(loaded, "ok-task")
    assert s_ok["status"] == "succeeded" and s_ok["attempts"] == 1 and s_ok["returncode"] == 0
    assert s_ok["last_error"] is None
    assert "T" in s_ok["started_at"] and s_ok["finished_at"] >= s_ok["started_at"]

    s_fail = _state(loaded, "fail-task")
    assert s_fail["status"] == "failed" and s_fail["attempts"] == 1
    assert s_fail["returncode"] == 3 and "3" in s_fail["last_error"]
    assert s_fail["dataset_version"] == "dsv-1" and s_fail["fingerprint"] == "fp-1"
    assert s_fail["output_dir"] == str(tmp_path / "out fail")

    for out_dir in ("out ok", "out fail"):
        d = tmp_path / out_dir
        assert (d / "attempt-1.stdout.log").exists()
        assert (d / "attempt-1.stderr.log").exists()

    out = capsys.readouterr().out
    assert "FAILED: fail-task" in out and "ok-task" in out


# ------------------------------------------------------------------- resume

def test_resume_second_run_executes_only_the_failed_task(tmp_path, capsys):
    marker_a = tmp_path / "mark 甲.txt"
    marker_b = tmp_path / "mark 乙.txt"
    tasks = [
        _task("task-a", [PY, "-c", MARK_SCRIPT, str(marker_a), "ok"], tmp_path / "out a"),
        _task("task-b", [PY, "-c", MARK_SCRIPT, str(marker_b), "fail"], tmp_path / "out b",
              max_attempts=1),
    ]
    rc1, loaded = _run(_write_manifest(tmp_path, tasks))
    assert rc1 == 1
    capsys.readouterr()

    # fix task-b's command; identity triple (dataset_version/fingerprint/output_dir) unchanged
    tasks[1]["argv"] = [PY, "-c", MARK_SCRIPT, str(marker_b), "ok"]
    rc2, loaded = _run(_write_manifest(tmp_path, tasks))
    assert rc2 == 0

    assert _count(marker_a) == 1  # succeeded task NOT re-executed
    assert _count(marker_b) == 2  # run1 failed attempt + run2 rerun = 2 invocations

    s_a = _state(loaded, "task-a")
    assert s_a["status"] == "succeeded" and s_a["attempts"] == 1
    s_b = _state(loaded, "task-b")
    assert s_b["status"] == "succeeded" and s_b["attempts"] == 2  # 1 failed + 1 ok

    # failed attempt evidence preserved (no overwrite by the resume run)
    for n in ("attempt-1", "attempt-2"):
        assert (tmp_path / "out b" / f"{n}.stdout.log").exists()
        assert (tmp_path / "out b" / f"{n}.stderr.log").exists()

    out2 = capsys.readouterr().out
    assert "SKIPPED_CACHED" in out2 and "task-a" in out2


def test_identity_change_forces_rerun(tmp_path):
    marker = tmp_path / "mark 计数.txt"
    out1, out2 = tmp_path / "out v1", tmp_path / "out v2"

    rc, _ = _run(_write_manifest(tmp_path, [
        _task("t", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], out1)]))
    assert rc == 0 and _count(marker) == 1

    # fingerprint change -> rerun
    rc, _ = _run(_write_manifest(tmp_path, [
        _task("t", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], out1, fingerprint="fp-2")]))
    assert rc == 0 and _count(marker) == 2

    # dataset_version change -> rerun
    rc, _ = _run(_write_manifest(tmp_path, [
        _task("t", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], out1, dataset_version="dsv-2")]))
    assert rc == 0 and _count(marker) == 3

    # output_dir change -> rerun even with the original fingerprint/dataset_version
    rc, loaded = _run(_write_manifest(tmp_path, [
        _task("t", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], out2)]))
    assert rc == 0 and _count(marker) == 4
    assert _state(loaded, "t")["output_dir"] == str(out2)


# ------------------------------------------------------------- eval gate

def test_eval_failure_is_needs_review_and_not_cached(tmp_path, capsys):
    marker = tmp_path / "mark 评估.txt"
    out = tmp_path / "out 评估"
    tasks = [_task("t-eval",
                   [PY, "-c", WRITE_SCRIPT, str(out / "模型 best.pt")],
                   out,
                   eval_argv=[PY, "-c", "raise SystemExit(2)"],
                   max_attempts=2)]
    rc, loaded = _run(_write_manifest(tmp_path, tasks))
    assert rc == 1  # needs_review is not success -> batch fails

    s = _state(loaded, "t-eval")
    assert s["status"] == "needs_review"
    assert s["returncode"] == 0 and s["eval_returncode"] == 2
    assert "eval" in s["last_error"]
    assert (out / "attempt-1.eval.stdout.log").exists()
    assert (out / "attempt-1.eval.stderr.log").exists()
    assert "NEEDS_REVIEW: t-eval" in capsys.readouterr().out

    # needs_review must NOT be skipped on the next run
    capsys.readouterr()
    rc2, _ = _run(_write_manifest(tmp_path, tasks))
    assert rc2 == 1
    assert "SKIPPED_CACHED" not in capsys.readouterr().out
    s2 = _state(loaded, "t-eval")
    assert s2["status"] == "needs_review" and s2["attempts"] == 2


# -------------------------------------------------------- Chinese/space paths

def test_chinese_and_space_paths_end_to_end(tmp_path):
    marker = tmp_path / "标记 目录" / "计数 文件.txt"
    marker.parent.mkdir(parents=True)
    task_id = "训练 任务 甲-1"
    out = tmp_path / "输出 目录 甲"
    rc, loaded = _run(_write_manifest(
        tmp_path, [_task(task_id, [PY, "-c", MARK_SCRIPT, str(marker), "ok"], out)],
        state_dir=tmp_path / "状态 目录 乙"))
    assert rc == 0 and _count(marker) == 1

    state_path = Path(loaded["state_dir"]) / br.state_filename(task_id)
    assert state_path.exists()
    assert state_path.name == "训练 任务 甲-1.json"  # Chinese/space kept verbatim
    s = json.loads(state_path.read_text(encoding="utf-8"))
    assert s["task_id"] == task_id and s["status"] == "succeeded"

    # filesystem-unsafe characters are escaped, never dropped
    assert br.state_filename("a/b\\c") == "a%2Fb%5Cc.json"


# ------------------------------------------------------------------ dry-run

def test_dry_run_writes_nothing(tmp_path, capsys):
    marker = tmp_path / "mark dry.txt"
    tasks = [
        _task("dry-ok", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], tmp_path / "out dry"),
        _task("dry-fail", [PY, "-c", "raise SystemExit(1)"], tmp_path / "out dry2", max_attempts=1),
    ]
    manifest = _write_manifest(tmp_path, tasks)
    rc, _ = _run(manifest, dry_run=True)
    assert rc == 0
    assert not (tmp_path / "状态 state dir").exists()  # no state dir created
    assert not marker.exists()                          # nothing executed
    assert not (tmp_path / "out dry").exists()          # no output dirs created
    out = capsys.readouterr().out
    assert "RUN dry-ok" in out and "RUN dry-fail" in out

    # after a real run, dry-run reports the cache hit
    _run(manifest)
    capsys.readouterr()
    rc, _ = _run(manifest, dry_run=True)
    assert rc == 0
    assert "SKIPPED_CACHED dry-ok" in capsys.readouterr().out


# ---------------------------------------------------------------------- CLI

def test_cli_relative_paths_resolve_against_manifest_dir(tmp_path):
    sub = tmp_path / "项目 目录"
    sub.mkdir()
    marker = tmp_path / "mark cli.txt"
    doc = {"schema_version": "batch_manifest.v1", "run_id": "cli-run",
           "state_dir": "状态 rel",  # relative -> must resolve against sub/, not cwd
           "tasks": [_task("cli-t", [PY, "-c", MARK_SCRIPT, str(marker), "ok"], "输出 rel")]}
    manifest = sub / "batch.json"
    manifest.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")

    proc = subprocess.run([PY, str(SCRIPT), "run", str(manifest)],
                          capture_output=True, cwd=os.path.dirname(__file__))
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert _count(marker) == 1
    assert (sub / "状态 rel" / "cli-t.json").exists()
    assert (sub / "输出 rel" / "attempt-1.stdout.log").exists()

    # second CLI run: cached, marker not incremented
    proc2 = subprocess.run([PY, str(SCRIPT), "run", str(manifest)],
                           capture_output=True, cwd=str(tmp_path))
    assert proc2.returncode == 0 and _count(marker) == 1
    assert "SKIPPED_CACHED" in proc2.stdout.decode("utf-8", "replace")


def test_cli_invalid_manifest_exits_two(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"tasks": [{"task_id": "x"}], "state_dir": str(tmp_path)}),
                   encoding="utf-8")
    proc = subprocess.run([PY, str(SCRIPT), "run", str(bad)], capture_output=True)
    assert proc.returncode == 2
    with pytest.raises(br.BatchManifestError):
        br.load_batch_manifest(str(bad))
    # wrong schema version is rejected too
    other = tmp_path / "schema.json"
    other.write_text(json.dumps({"schema_version": "batch_manifest.v0", "tasks": [],
                                 "state_dir": str(tmp_path)}), encoding="utf-8")
    with pytest.raises(br.BatchManifestError):
        br.load_batch_manifest(str(other))


# ------------------------------------------------ retry, backoff, atomic state

def test_retry_backoff_sequence_and_atomic_state(tmp_path):
    flaky = tmp_path / "flaky 计数.txt"
    sleeps: list[float] = []
    rc, loaded = _run(_write_manifest(tmp_path, [
        _task("t-flaky", [PY, "-c", FLAKY_SCRIPT, str(flaky), "3"],
              tmp_path / "out flaky", max_attempts=3)]),
        backoff_base=1.0, sleep=sleeps.append)
    assert rc == 0
    assert sleeps == pytest.approx([1.0, 2.0])  # exponential: 1s then 2s (4s would follow)
    s = _state(loaded, "t-flaky")
    assert s["status"] == "succeeded" and s["attempts"] == 3 and s["returncode"] == 0
    for n in (1, 2, 3):  # every failed attempt kept its own log pair
        assert (tmp_path / "out flaky" / f"attempt-{n}.stdout.log").exists()
        assert (tmp_path / "out flaky" / f"attempt-{n}.stderr.log").exists()


def test_max_attempts_exhausted(tmp_path):
    marker = tmp_path / "mark 耗尽.txt"
    sleeps: list[float] = []
    rc, loaded = _run(_write_manifest(tmp_path, [
        _task("t-dead", [PY, "-c", MARK_SCRIPT, str(marker), "fail"],
              tmp_path / "out dead", max_attempts=2)]),
        backoff_base=1.0, sleep=sleeps.append)
    assert rc == 1
    assert sleeps == pytest.approx([1.0])  # no sleep after the final attempt
    s = _state(loaded, "t-dead")
    assert s["status"] == "failed" and s["attempts"] == 2 and s["returncode"] == 3
    assert _count(marker) == 2


def test_spawn_failure_is_failed_not_crash(tmp_path):
    rc, loaded = _run(_write_manifest(tmp_path, [
        _task("t-missing", ["definitely-missing-exe-xyz", "--boom"],
              tmp_path / "out missing", max_attempts=1)]))
    assert rc == 1
    s = _state(loaded, "t-missing")
    assert s["status"] == "failed" and s["attempts"] == 1
    assert "spawn failed" in s["last_error"] and s["returncode"] is None
    assert (tmp_path / "out missing" / "attempt-1.stderr.log").exists()
