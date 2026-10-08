#!/usr/bin/env python3
"""Run the repository quality gates as one retained, auditable workflow.

This is an orchestration layer.  Coverage, complexity, Gherkin compilation,
pytest execution, and mutation semantics remain owned by their dedicated
tools.  The runner records their evidence and applies one conservative status
policy:

``FAIL`` > ``NOT_RUN`` > ``DEGRADED`` > ``PASS``.

No result is inferred from a missing report, an unavailable optional dependency,
or a coverage target configured in policy.  A 100 percent target is an
acceptance condition, not a claim about the current repository.

Examples::

    python -m tools.quality.qa_runner --root . --phase all
    python -m tools.quality.qa_runner --root . --phase dependencies,architecture
    python -m tools.quality.qa_runner --root . --phase all --output artifacts/quality/qa-run.json
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence


ROOT = Path(__file__).resolve().parents[2]
SCHEMA_VERSION = "quality.qa-run.v1"
PHASE_ORDER = (
    "dependencies",
    "specifications",
    "tests",
    "metrics",
    "mutation",
    "architecture",
    "browser",
    "release_evidence",
)
VALID_PHASES = set(PHASE_ORDER)
STATUS_RANK = {"PASS": 0, "DEGRADED": 1, "NOT_RUN": 2, "FAIL": 3}


def _posix(path: str | Path) -> str:
    return str(path).replace("\\", "/")


def _relative(path: Path, root: Path) -> str:
    try:
        return _posix(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return _posix(path)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _git_sha(root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = proc.stdout.strip()
    return value if proc.returncode == 0 and value else None


def _status_from(value: Any, default: str = "NOT_RUN") -> str:
    if isinstance(value, str) and value in STATUS_RANK:
        return value
    return default


def _last_json_line(text: str) -> dict[str, Any] | None:
    for line in reversed((text or "").splitlines()):
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _phase_status(report: Mapping[str, Any] | None, returncode: int | None, launch_error: str | None = None) -> str:
    if launch_error:
        return "NOT_RUN"
    # A failed process is authoritative.  A stale or optimistic report must
    # never turn a non-zero exit code into PASS.
    if returncode is not None and returncode != 0:
        return "FAIL"
    if report is not None:
        reported = _status_from(report.get("status"), "")
        if reported:
            return reported
        # A phase report may expose nested statuses instead of a top-level one.
        nested = [
            _status_from(value.get("status"), "")
            for value in report.values()
            if isinstance(value, Mapping) and value.get("status") in STATUS_RANK
        ]
        if nested:
            return max(nested, key=lambda item: STATUS_RANK[item])
    if returncode is None:
        return "NOT_RUN"
    return "PASS" if returncode == 0 else "FAIL"


def _result_path(root: Path, path: Path | None) -> str | None:
    return _relative(path, root) if path else None


def _phase_result_base(
    root: Path,
    phase: str,
    command: Sequence[str],
    stdout_path: Path,
    stderr_path: Path,
    report_path: Path | None,
) -> dict[str, Any]:
    return {
        "phase": phase,
        "command": [str(item) for item in command],
        "command_text": shlex.join([str(item) for item in command]),
        "status": "NOT_RUN",
        "exit_code": None,
        "report": _result_path(root, report_path),
        "stdout_log": _result_path(root, stdout_path),
        "stderr_log": _result_path(root, stderr_path),
        "report_summary": None,
        "error": None,
    }


def _decode_output(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value or ""


def _run_phase_command(
    root: Path,
    command: Sequence[str],
    timeout: float,
    stdout_path: Path,
    stderr_path: Path,
    result: dict[str, Any],
) -> None:
    try:
        proc = subprocess.run(
            list(command),
            cwd=root,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=timeout,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
        )
        stdout, stderr = proc.stdout or "", proc.stderr or ""
        result["exit_code"] = proc.returncode
        result["status"] = _phase_status(_last_json_line(stdout), proc.returncode)
    except subprocess.TimeoutExpired as exc:
        stdout, stderr = _decode_output(exc.stdout), _decode_output(exc.stderr)
        result["error"] = f"timeout after {timeout:g}s"
    except OSError as exc:
        stdout, stderr = "", str(exc)
        result["error"] = f"could not execute command: {exc}"
    stdout_path.write_text(stdout, encoding="utf-8")
    stderr_path.write_text(stderr, encoding="utf-8")


def _junit_summary(report_path: Path) -> dict[str, int]:
    root_node = ET.parse(report_path).getroot()
    cases = list(root_node.iter("testcase"))
    summary = {
        "tests": len(cases),
        "failures": sum(case.find("failure") is not None for case in cases),
        "errors": sum(case.find("error") is not None for case in cases),
        "skipped": sum(case.find("skipped") is not None for case in cases),
    }
    summary["passed"] = (
        summary["tests"] - summary["failures"] - summary["errors"] - summary["skipped"]
    )
    return summary


def _junit_status(summary: Mapping[str, int]) -> str:
    if summary["failures"] or summary["errors"]:
        return "FAIL"
    if summary["skipped"]:
        return "DEGRADED"
    return "PASS" if summary["tests"] else "NOT_RUN"


def _apply_junit_report(report_path: Path, result: dict[str, Any]) -> None:
    try:
        summary = _junit_summary(report_path)
        result["report_summary"] = summary
        result["status"] = _phase_status(
            {"status": _junit_status(summary)}, result["exit_code"], result["error"]
        )
    except (OSError, ET.ParseError) as exc:
        result["error"] = f"JUnit report unreadable: {exc}"
        result["status"] = "FAIL"


def _apply_json_report(report_path: Path, result: dict[str, Any]) -> None:
    try:
        loaded = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError("report must be a JSON object")
        has_status = loaded.get("status") in STATUS_RANK or any(
            isinstance(value, Mapping) and value.get("status") in STATUS_RANK
            for value in loaded.values()
        )
        if not has_status:
            raise ValueError("report has no recognized status")
        result["report_summary"] = _compact_report(loaded)
        result["status"] = _phase_status(
            loaded, result["exit_code"], result["error"]
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        result["error"] = f"report unreadable: {exc}"
        result["status"] = "FAIL"


def _apply_declared_report(report_path: Path | None, result: dict[str, Any]) -> None:
    if report_path and report_path.is_file():
        if report_path.suffix.lower() == ".xml":
            _apply_junit_report(report_path, result)
        else:
            _apply_json_report(report_path, result)
    elif result["status"] == "PASS" and report_path:
        result["error"] = "phase exited successfully but produced no declared report"
        result["status"] = "FAIL"


def _invoke(
    root: Path,
    phase: str,
    command: Sequence[str],
    log_dir: Path,
    report_path: Path | None = None,
    timeout: float = 1800.0,
) -> dict[str, Any]:
    """Run a phase command and return a stable evidence record."""
    log_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = log_dir / f"{phase}.stdout.log"
    stderr_path = log_dir / f"{phase}.stderr.log"
    result = _phase_result_base(
        root, phase, command, stdout_path, stderr_path, report_path
    )
    _run_phase_command(
        root, command, timeout, stdout_path, stderr_path, result
    )
    _apply_declared_report(report_path, result)
    return result


def _compact_report(report: Mapping[str, Any]) -> dict[str, Any]:
    """Retain high-signal fields in the top-level manifest, not full logs."""
    keys = (
        "schema_version", "kind", "status", "counts", "summary", "phases",
        "totals", "target_percent", "source_files", "violations", "cycle_scope",
        "source_root_cycles", "checks",
        "uncovered", "errors", "limitations", "mutation_count", "killed",
        "survived", "invalid", "timeout",
    )
    value: dict[str, Any] = {}
    for key in keys:
        if key in report:
            item = report[key]
            if key in {"violations", "source_root_cycles", "uncovered", "errors", "limitations"} and isinstance(item, list):
                value[key] = item[:100]
            else:
                value[key] = item
    return value


def _phase_args(phases: str) -> list[str]:
    if phases.strip().lower() == "all":
        return list(PHASE_ORDER)
    requested = {item.strip().lower() for item in phases.split(",") if item.strip()}
    unknown = sorted(requested - VALID_PHASES)
    if unknown:
        raise ValueError(f"unknown phase(s): {', '.join(unknown)}")
    return [phase for phase in PHASE_ORDER if phase in requested]


def _phase_output(root: Path, base: Path, phase: str, suffix: str = "json") -> Path:
    path = base / phase
    path.mkdir(parents=True, exist_ok=True)
    return path / f"{phase}.{suffix}"


PhaseHandler = Callable[[Path, Path, Path, float, float], dict[str, Any]]


def _run_dependencies(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    target = _phase_output(root, evidence_dir, "dependencies")
    command = [
        sys.executable, "tools/quality/check_dependencies.py", "--repo", str(root),
        "--format", "json", "--output", str(target), "--check",
    ]
    return _invoke(root, "dependencies", command, log_dir, target, timeout)


def _run_specifications(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    spec_dir = evidence_dir / "specifications"
    target = spec_dir / "specification-manifest.json"
    command = [
        sys.executable, "-m", "tools.quality.specifications", "run", "--root", str(root),
        "--specs", str(root / "quality/specs"),
        "--features", str(spec_dir / "features"),
        "--qa", str(spec_dir / "qa"), "--output", str(target),
    ]
    return _invoke(root, "specifications", command, log_dir, target, timeout)


def _run_tests(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    target = _phase_output(root, evidence_dir, "tests", "xml")
    command = [
        sys.executable, "-m", "tools.quality.test_suite", "--junit", str(target)
    ]
    return _invoke(root, "tests", command, log_dir, target, timeout)


def _attach_metrics_report(root: Path, log_dir: Path, result: dict[str, Any]) -> None:
    stdout_path = log_dir / "metrics.stdout.log"
    parsed = _last_json_line(
        stdout_path.read_text(encoding="utf-8") if stdout_path.is_file() else ""
    )
    if parsed and isinstance(parsed.get("report"), str):
        candidate = Path(parsed["report"])
        report_path = candidate if candidate.is_absolute() else root / candidate
        result["report"] = _result_path(root, report_path)
        if report_path.is_file():
            _apply_json_report(report_path, result)
            if result["error"]:
                result["error"] = f"metrics {result['error']}"
        else:
            result["status"] = "FAIL"
            result["error"] = f"metrics report does not exist: {report_path}"
    elif result["status"] == "PASS":
        result["status"] = "FAIL"
        result["error"] = "metrics command produced no report path"


def _run_metrics(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    command = [
        sys.executable, "-m", "tools.quality.metrics", "all", "--root", str(root),
        "--output", str(evidence_dir / "metrics"),
    ]
    result = _invoke(root, "metrics", command, log_dir, None, timeout)
    _attach_metrics_report(root, log_dir, result)
    return result


def _run_mutation(
    root: Path, evidence_dir: Path, log_dir: Path, _timeout: float, mutation_timeout: float,
) -> dict[str, Any]:
    target = _phase_output(root, evidence_dir, "mutation")
    command = [
        sys.executable, "-m", "tools.quality.mutation", "run", "--root", str(root),
        "--target-manifest", str(root / "quality/mutation_targets.json"),
        "--output", str(target), "--run-root", str(evidence_dir / "mutation-runs"),
    ]
    return _invoke(root, "mutation", command, log_dir, target, mutation_timeout)


def _run_architecture(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    target = _phase_output(root, evidence_dir, "architecture", "html")
    graph = target.with_suffix(".json")
    command = [
        sys.executable, "tools/quality/architecture_viewer.py", "--repo", str(root),
        "--output", str(target), "--graph-output", str(graph), "--check",
    ]
    result = _invoke(root, "architecture", command, log_dir, graph, timeout)
    result["html"] = _result_path(root, target)
    return result


def _run_browser(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    target = evidence_dir / "browser" / "report.json"
    architecture_html = evidence_dir / "architecture" / "architecture.html"
    if not architecture_html.is_file():
        return {
            "phase": "browser",
            "status": "NOT_RUN",
            "exit_code": None,
            "report": _result_path(root, target),
            "error": "architecture HTML is unavailable; browser QA was not run",
        }
    command = [
        sys.executable, "tools/quality/browser_qa.py", "--root", str(root),
        "--html", str(architecture_html),
        "--spec", str(root / "quality/qa/architecture_viewer.json"),
        "--output", str(target),
    ]
    return _invoke(root, "browser", command, log_dir, target, timeout)


def _run_release_evidence(
    root: Path, evidence_dir: Path, log_dir: Path, timeout: float, _mutation_timeout: float,
) -> dict[str, Any]:
    target = _phase_output(root, evidence_dir, "release_evidence")
    command = [
        sys.executable, "-m", "tools.quality.release_evidence",
        "--root", str(root), "--output", str(target),
    ]
    return _invoke(root, "release_evidence", command, log_dir, target, timeout)


PHASE_HANDLERS: dict[str, PhaseHandler] = {
    "dependencies": _run_dependencies,
    "specifications": _run_specifications,
    "tests": _run_tests,
    "metrics": _run_metrics,
    "mutation": _run_mutation,
    "architecture": _run_architecture,
    "browser": _run_browser,
    "release_evidence": _run_release_evidence,
}


def _unique_evidence_dir(output: Path, generated_at: datetime) -> Path:
    stamp = generated_at.strftime("%Y%m%dT%H%M%S%fZ")
    candidate = output.parent / f"{output.stem}-evidence-{stamp}-{os.getpid()}"
    suffix = 1
    while candidate.exists():
        candidate = output.parent / (
            f"{output.stem}-evidence-{stamp}-{os.getpid()}-{suffix}"
        )
        suffix += 1
    return candidate


def _coverage_target(root: Path, limitations: list[str]) -> Any:
    try:
        policy_path = root / "quality/policy.json"
        if policy_path.is_file():
            policy = json.loads(policy_path.read_text(encoding="utf-8"))
            if isinstance(policy, Mapping):
                return policy.get("coverage_target_percent")
    except (OSError, json.JSONDecodeError):
        limitations.append(
            "quality/policy.json could not be read; coverage target is unknown."
        )
    return None


def run(
    root: Path,
    phases: Iterable[str],
    output: Path,
    timeout: float = 1800.0,
    mutation_timeout: float = 300.0,
) -> dict[str, Any]:
    root = root.resolve()
    output = output if output.is_absolute() else root / output
    output.parent.mkdir(parents=True, exist_ok=True)
    # Every invocation gets its own evidence directory.  Existing reports and
    # logs are retained so a later run cannot overwrite audit evidence.
    generated_at = datetime.now(timezone.utc)
    evidence_dir = _unique_evidence_dir(output, generated_at)
    log_dir = evidence_dir / "logs"
    requested_phases = list(phases)
    phase_set = set(requested_phases)
    complete_suite = phase_set == VALID_PHASES
    limitations = [
        "Coverage and mutation status are evidence from their dedicated runners; this orchestrator never infers success.",
        "Unavailable GPU, cloud, real-video, Blender, and external-service checks remain NOT_RUN unless a phase explicitly runs them.",
    ]
    if not complete_suite:
        limitations.append(
            "This is a partial phase run; status summarizes only requested phases and cannot establish release eligibility."
        )
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "kind": "repository_quality_run",
        "generated_at": generated_at.isoformat().replace("+00:00", "Z"),
        "git_sha": _git_sha(root),
        "root": _posix(root),
        "evidence_dir": _result_path(root, evidence_dir),
        "requested_phases": requested_phases,
        "complete_suite": complete_suite,
        "release_eligible": False,
        "policy": _result_path(root, root / "quality/policy.json"),
        "coverage_target_percent": None,
        "phases": {},
        "limitations": limitations,
        "status": "NOT_RUN",
    }
    report["coverage_target_percent"] = _coverage_target(root, report["limitations"])
    # Stable command order is part of the evidence contract.
    for phase in PHASE_ORDER:
        if phase in phase_set:
            report["phases"][phase] = PHASE_HANDLERS[phase](
                root, evidence_dir, log_dir, timeout, mutation_timeout
            )

    statuses = [_status_from(value.get("status"), "NOT_RUN") for value in report["phases"].values()]
    report["status"] = max(statuses, key=lambda item: STATUS_RANK[item]) if statuses else "NOT_RUN"
    report["release_eligible"] = complete_suite and report["status"] == "PASS"
    _write_json(output, report)
    return report


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--phase", default="all", help="all or comma-separated phases")
    parser.add_argument("--output", type=Path, default=Path("artifacts/quality/qa-run.json"))
    parser.add_argument("--timeout", type=float, default=1800.0)
    parser.add_argument("--mutation-timeout", type=float, default=300.0)
    args = parser.parse_args(argv)
    try:
        phases = _phase_args(args.phase)
        report = run(args.root, phases, args.output, args.timeout, args.mutation_timeout)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "status": "FAIL", "error": str(exc)}, ensure_ascii=False, sort_keys=True))
        return 1
    print(json.dumps({
        "schema_version": report["schema_version"],
        "status": report["status"],
        "complete_suite": report["complete_suite"],
        "release_eligible": report["release_eligible"],
        "output": _result_path(Path(args.root).resolve(), args.output if args.output.is_absolute() else Path(args.root).resolve() / args.output),
        "phases": {name: value["status"] for name, value in report["phases"].items()},
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
