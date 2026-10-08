#!/usr/bin/env python3
"""batch_manifest.v1 batch runner: serial-first, resumable, atomic-state execution.

Pure standard library. subprocess is only ever executed from an argv *list*
(shell=False); never shell=True, never string concatenation. Nothing is ever
deleted: failure logs, state files and outputs are always kept (删除禁令).

Input JSON ``batch_manifest.v1``::

    {"run_id": str,
     "tasks": [{"task_id": str,
                "argv": ["python", "train.py", "--x", "1"],
                "output_dir": str,
                "fingerprint": str,            # task-level input content hash / explicit
                "dataset_version": str,        # RunManifest v1 semantics (below)
                "eval_argv": ["python", ...],  # optional
                "max_attempts": 2}],           # default 2 (per run budget)
     "state_dir": str}

- Relative ``state_dir`` / ``output_dir`` resolve against the manifest file's
  directory, never against the process cwd. Chinese / space path names are
  first-class (state files keep the raw task_id; only filesystem-unsafe
  characters are percent-escaped).
- Per-attempt evidence: ``<output_dir>/attempt-N.stdout.log`` and
  ``attempt-N.stderr.log`` (eval: ``attempt-N.eval.stdout.log`` / ``.stderr.log``).
  N is the *cumulative* attempt number across runs, so failed attempts are never
  overwritten by a later resume run.
- State: ``state_dir/<task_id>.json``, written atomically (temp file in the same
  directory + ``os.replace``). Fields: status
  (pending|running|succeeded|failed|needs_review), attempts (cumulative),
  last_error, started_at / finished_at (UTC ISO), dataset_version, fingerprint,
  output_dir, returncode (+ task_id, run_id, schema_version, eval_returncode).
  ``pending`` is the contract's pre-run state for external orchestrators; this
  runner itself writes ``running`` once a task starts executing.

RunManifest v1 consumption (tools/riskfix/run_manifest.py — read-only upstream):
``dataset_version`` is the opaque 16-hex identity over (input tree content
hashes + config_sha256 + code_sha) built by ``dataset_version_from``; any
changed input byte must change it. This module never recomputes or rewrites
that value; it trusts it — paired with the task ``fingerprint`` and
``output_dir`` — as the exact triple identifying a previously succeeded run:

    resume rule: skip (SKIPPED_CACHED) only when state.status == "succeeded"
    AND dataset_version, fingerprint and output_dir all match exactly.
    Any change to any of the three forces a rerun.

Batch semantics: a single failed or needs_review task makes the whole batch
return a non-zero exit code with an explicit FAILED / NEEDS_REVIEW list — one
task's failure can never masquerade as batch success.

Exit codes: 0 = every task succeeded or SKIPPED_CACHED; 1 = at least one task
failed or needs_review; 2 = invalid / unreadable manifest.

CLI::

    python batch_runner.py run MANIFEST.json [--dry-run] [--concurrency N]
                                        [--backoff-base SECONDS]

``--concurrency`` defaults to 1 (serial). ``--backoff-base`` defaults to 1.0
(exponential backoff 1s, 2s, 4s ... between retries); it exists so tests can
shrink it — production invocations should not need it.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

BATCH_SCHEMA_VERSION = "batch_manifest.v1"
TASK_STATE_SCHEMA_VERSION = "batch_task_state.v1"
DEFAULT_MAX_ATTEMPTS = 2
DEFAULT_BACKOFF_BASE = 1.0
DEFAULT_CONCURRENCY = 1

# status enum of the state file
STATUS_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"
STATUS_NEEDS_REVIEW = "needs_review"

# characters that are unsafe in a filename on at least one of Windows/Linux/macOS
_UNSAFE_FILENAME_CHARS = set('/\\:*?"<>|\x00')


class BatchManifestError(ValueError):
    """Invalid batch_manifest.v1 document (structure / missing fields)."""


# --------------------------------------------------------------------- helpers

def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _resolve(base: str, p: str | None) -> str | None:
    """Resolve *p* against *base* (the manifest directory) — never the cwd."""
    if p is None or str(p) == "":
        return None
    q = os.fspath(p)
    if not os.path.isabs(q):
        q = os.path.join(base, q)
    return os.path.normpath(q)


def _same_path(a: Any, b: Any) -> bool:
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def state_filename(task_id: str) -> str:
    """``<task_id>.json`` with filesystem-unsafe characters percent-escaped.

    Chinese characters, spaces, dots and dashes pass through untouched; path
    separators and Windows-reserved characters are escaped so two distinct
    task_ids can never collide on the same state file.
    """
    out: list[str] = []
    for ch in task_id:
        if ch in _UNSAFE_FILENAME_CHARS or ord(ch) < 32 or ord(ch) == 127:
            out.append("%%%02X" % ord(ch))
        else:
            out.append(ch)
    name = "".join(out).rstrip(" .")  # Windows: no trailing dot/space
    return (name or "task") + ".json"


def load_state(path: str) -> dict[str, Any] | None:
    """Load a task state file; None when missing or corrupt (rerun is safe)."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_state_atomic(path: str, state: Mapping[str, Any]) -> None:
    """Write JSON via temp file in the same directory + os.replace (atomic)."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".batch-state-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _exec(argv: Sequence[str], output_dir: str, attempt_no: int, tag: str) -> tuple[int | None, str | None]:
    """Run argv (list form, shell=False), capturing stdout/stderr to attempt logs.

    Returns (returncode, None) on a completed process, or (None, error) when the
    process could not even be spawned. Logs are opened per unique attempt number
    so no earlier attempt's evidence is ever overwritten.
    """
    out_path = os.path.join(output_dir, f"attempt-{attempt_no}{tag}.stdout.log")
    err_path = os.path.join(output_dir, f"attempt-{attempt_no}{tag}.stderr.log")
    try:
        with open(out_path, "wb") as out_fh, open(err_path, "wb") as err_fh:
            proc = subprocess.run(list(argv), stdout=out_fh, stderr=err_fh, shell=False)
        return proc.returncode, None
    except OSError as exc:
        try:
            with open(err_path, "ab") as err_fh:
                err_fh.write(f"[batch_runner] spawn failed: {exc}\n".encode("utf-8", "replace"))
        except OSError:
            pass
        return None, f"spawn failed: {exc}"


# ------------------------------------------------------------------- manifest

def load_batch_manifest(path: str) -> dict[str, Any]:
    """Read + validate a batch_manifest.v1 JSON and resolve all paths.

    Raises BatchManifestError (a ValueError) or OSError on failure.
    """
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise BatchManifestError("manifest root must be a JSON object")
    schema = raw.get("schema_version", BATCH_SCHEMA_VERSION)
    if schema != BATCH_SCHEMA_VERSION:
        raise BatchManifestError(f"schema_version {schema!r} != {BATCH_SCHEMA_VERSION!r}")

    base = os.path.dirname(os.path.abspath(path))
    state_dir = _resolve(base, raw.get("state_dir"))
    if not state_dir:
        raise BatchManifestError("state_dir is required")
    run_id = str(raw.get("run_id") or "batch")

    raw_tasks = raw.get("tasks")
    if not isinstance(raw_tasks, list):
        raise BatchManifestError("tasks must be a list")

    tasks: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    seen_files: set[str] = set()
    for i, item in enumerate(raw_tasks):
        if not isinstance(item, dict):
            raise BatchManifestError(f"tasks[{i}] must be an object")
        for field in ("task_id", "argv", "output_dir", "fingerprint", "dataset_version"):
            if item.get(field) in (None, ""):
                raise BatchManifestError(f"tasks[{i}] missing required field {field!r}")
        argv = item["argv"]
        if (not isinstance(argv, list) or not argv
                or not all(isinstance(a, str) for a in argv)):
            raise BatchManifestError(f"tasks[{i}].argv must be a non-empty list of strings")
        task_id = str(item["task_id"])
        if task_id in seen_ids:
            raise BatchManifestError(f"duplicate task_id {task_id!r}")
        seen_ids.add(task_id)
        fname = state_filename(task_id)
        if fname in seen_files:
            raise BatchManifestError(f"task_id {task_id!r} collides on state file {fname}")
        seen_files.add(fname)
        output_dir = _resolve(base, item["output_dir"])
        if not output_dir:
            raise BatchManifestError(f"tasks[{i}].output_dir invalid")
        eval_argv = item.get("eval_argv")
        if eval_argv is not None:
            if (not isinstance(eval_argv, list) or not eval_argv
                    or not all(isinstance(a, str) for a in eval_argv)):
                raise BatchManifestError(f"tasks[{i}].eval_argv must be a non-empty list of strings")
        try:
            max_attempts = int(item.get("max_attempts", DEFAULT_MAX_ATTEMPTS))
        except (TypeError, ValueError):
            raise BatchManifestError(f"tasks[{i}].max_attempts must be an integer") from None
        tasks.append({
            "task_id": task_id,
            "argv": list(argv),
            "output_dir": output_dir,
            "fingerprint": str(item["fingerprint"]),
            "dataset_version": str(item["dataset_version"]),
            "eval_argv": list(eval_argv) if eval_argv else None,
            "max_attempts": max(1, max_attempts),
        })

    return {"schema_version": schema, "run_id": run_id, "state_dir": state_dir, "tasks": tasks}


# ------------------------------------------------------------------ task exec

def _result(task_id: str, outcome: str, attempts: int, last_error: str | None) -> dict[str, Any]:
    return {"task_id": task_id, "outcome": outcome, "attempts": attempts, "last_error": last_error}


def _cached_success(prev: Mapping[str, Any] | None, task: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The exact-triple resume rule: succeeded AND dataset_version+fingerprint+output_dir match."""
    if not prev or prev.get("status") != STATUS_SUCCEEDED:
        return None
    if (str(prev.get("dataset_version")) == task["dataset_version"]
            and str(prev.get("fingerprint")) == task["fingerprint"]
            and _same_path(prev.get("output_dir"), task["output_dir"])):
        return prev
    return None


def run_task(task: Mapping[str, Any], *, state_dir: str, run_id: str,
             backoff_base: float = DEFAULT_BACKOFF_BASE,
             sleep: Callable[[float], None] = time.sleep,
             echo: Callable[..., None] = print) -> dict[str, Any]:
    """Execute one task with retries, eval gate and atomic state transitions."""
    task_id = task["task_id"]
    output_dir = task["output_dir"]
    state_path = os.path.join(state_dir, state_filename(task_id))

    prev = load_state(state_path)
    if prev is None and os.path.exists(state_path):
        echo(f"[warn] {task_id}: state file unreadable -> rerun")
    cached = _cached_success(prev, task)
    if cached is not None:
        return _result(task_id, "skipped_cached", int(prev.get("attempts") or 0), None)

    attempts_done = int(prev.get("attempts") or 0) if prev else 0
    max_attempts = int(task.get("max_attempts") or DEFAULT_MAX_ATTEMPTS)
    state: dict[str, Any] = {
        "schema_version": TASK_STATE_SCHEMA_VERSION,
        "task_id": task_id,
        "run_id": run_id,
        "status": STATUS_RUNNING,
        "attempts": attempts_done,
        "last_error": None,
        "started_at": _utcnow(),
        "finished_at": None,
        "dataset_version": task["dataset_version"],
        "fingerprint": task["fingerprint"],
        "output_dir": output_dir,
        "returncode": None,
    }
    write_state_atomic(state_path, state)
    os.makedirs(output_dir, exist_ok=True)

    run_attempts = 0
    while True:
        run_attempts += 1
        state["attempts"] = attempts_done + run_attempts
        write_state_atomic(state_path, state)  # crash-safe progress record
        attempt_no = state["attempts"]

        rc, err = _exec(task["argv"], output_dir, attempt_no, "")
        if err is None and rc == 0:
            eval_argv = task.get("eval_argv")
            if eval_argv:
                ev_rc, ev_err = _exec(eval_argv, output_dir, attempt_no, ".eval")
                if ev_err is not None or ev_rc != 0:
                    detail = ev_err if ev_err is not None else f"eval exit {ev_rc}"
                    state.update(status=STATUS_NEEDS_REVIEW, returncode=0,
                                 eval_returncode=None if ev_err is not None else ev_rc,
                                 last_error=detail, finished_at=_utcnow())
                    write_state_atomic(state_path, state)
                    return _result(task_id, "needs_review", state["attempts"], detail)
            state.update(status=STATUS_SUCCEEDED, returncode=0,
                         last_error=None, finished_at=_utcnow())
            write_state_atomic(state_path, state)
            return _result(task_id, "succeeded", state["attempts"], None)

        detail = err if err is not None else f"exit {rc}"
        state["returncode"] = rc
        state["last_error"] = detail
        if run_attempts >= max_attempts:
            state["status"] = STATUS_FAILED
            state["finished_at"] = _utcnow()
            write_state_atomic(state_path, state)
            return _result(task_id, "failed", state["attempts"], detail)
        sleep(backoff_base * (2 ** (run_attempts - 1)))  # 1s, 2s, 4s ... scaled by base


def _result_line(r: Mapping[str, Any]) -> str:
    head = f"[{r['task_id']}]"
    outcome = r["outcome"]
    if outcome == "succeeded":
        return f"[ok]{head} succeeded (attempts={r['attempts']})"
    if outcome == "skipped_cached":
        return f"[skip]{head} SKIPPED_CACHED (attempts={r['attempts']})"
    if outcome == "needs_review":
        return f"[review]{head} NEEDS_REVIEW ({r['last_error']}; attempts={r['attempts']})"
    return f"[fail]{head} FAILED ({r['last_error']}; attempts={r['attempts']})"


# ----------------------------------------------------------------- batch runner

def run_batch(manifest: Mapping[str, Any], *, dry_run: bool = False,
              concurrency: int = DEFAULT_CONCURRENCY,
              backoff_base: float = DEFAULT_BACKOFF_BASE,
              sleep: Callable[[float], None] = time.sleep,
              echo: Callable[..., None] = print) -> int:
    """Run a loaded batch manifest. Returns a process exit code (0/1).

    ``dry_run`` prints the plan (RUN vs SKIPPED_CACHED per task) without
    creating state files, output directories or subprocesses.
    """
    tasks = list(manifest["tasks"])
    state_dir = manifest["state_dir"]
    run_id = manifest.get("run_id") or "batch"
    echo(f"[batch] run_id={run_id} tasks={len(tasks)} state_dir={state_dir}"
         + (" dry-run" if dry_run else ""))

    if dry_run:
        for task in tasks:
            state_path = os.path.join(state_dir, state_filename(task["task_id"]))
            if _cached_success(load_state(state_path), task) is not None:
                echo(f"[dry-run] SKIPPED_CACHED {task['task_id']} "
                     "(succeeded state matches dataset_version+fingerprint+output_dir)")
            else:
                echo(f"[dry-run] RUN {task['task_id']} "
                     f"max_attempts={task['max_attempts']} argv={task['argv']}")
        echo(f"[dry-run] plan complete: {len(tasks)} task(s), nothing executed, nothing written")
        return 0

    os.makedirs(state_dir, exist_ok=True)
    if concurrency <= 1:
        results = []
        for task in tasks:
            r = run_task(task, state_dir=state_dir, run_id=run_id,
                         backoff_base=backoff_base, sleep=sleep, echo=echo)
            results.append(r)
            echo(_result_line(r))
    else:
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = [pool.submit(run_task, task, state_dir=state_dir, run_id=run_id,
                                   backoff_base=backoff_base, sleep=sleep, echo=echo)
                       for task in tasks]
            results = [f.result() for f in futures]  # submission order
        for r in results:
            echo(_result_line(r))

    counts = {"succeeded": 0, "skipped_cached": 0, "failed": 0, "needs_review": 0}
    for r in results:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    echo(f"[summary] run_id={run_id} total={len(results)} "
         f"succeeded={counts['succeeded']} skipped_cached={counts['skipped_cached']} "
         f"failed={counts['failed']} needs_review={counts['needs_review']}")
    failed_ids = [r["task_id"] for r in results if r["outcome"] == "failed"]
    review_ids = [r["task_id"] for r in results if r["outcome"] == "needs_review"]
    if failed_ids:
        echo("FAILED: " + ", ".join(failed_ids))
    if review_ids:
        echo("NEEDS_REVIEW: " + ", ".join(review_ids))
    return 1 if (failed_ids or review_ids) else 0


# ------------------------------------------------------------------------ CLI

def main(argv: Sequence[str] | None = None) -> int:
    try:  # keep Chinese task ids decodable on every OS/console codepage
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):  # pragma: no cover
        pass

    parser = argparse.ArgumentParser(
        prog="batch_runner.py",
        description="batch_manifest.v1 runner: serial-first, resumable, atomic state. "
                    "Pure stdlib; no AWS calls; never deletes artifacts.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run_p = sub.add_parser("run", help="execute (or resume) a batch manifest")
    run_p.add_argument("manifest", help="path to batch_manifest.v1 JSON")
    run_p.add_argument("--dry-run", dest="dry_run", action="store_true",
                       help="print the plan only; write nothing, execute nothing")
    run_p.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY,
                       help=f"parallel workers (default {DEFAULT_CONCURRENCY} = serial)")
    run_p.add_argument("--backoff-base", dest="backoff_base", type=float,
                       default=DEFAULT_BACKOFF_BASE,
                       help="exponential backoff base in seconds (default 1.0; "
                            "tests shrink it — production should not need it)")
    args = parser.parse_args(argv)

    try:
        manifest = load_batch_manifest(args.manifest)
    except (OSError, ValueError) as exc:
        print(f"error: cannot load manifest {args.manifest}: {exc}", file=sys.stderr)
        return 2
    return run_batch(manifest, dry_run=args.dry_run,
                     concurrency=max(1, args.concurrency),
                     backoff_base=max(0.0, args.backoff_base))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
