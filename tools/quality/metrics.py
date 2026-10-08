"""Measure all first-party code; missing evidence and failed gates never pass.

Usage: python -m tools.quality.metrics all --output artifacts/quality/metrics
Every run writes to a new directory, so evidence is retained without cleanup.
"""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def inventory(root: Path, policy: dict) -> dict:
    result = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=root, capture_output=True, check=True)
    files, excluded = [], []
    for name in sorted(set(result.stdout.decode("utf-8").split("\0")) - {""}):
        path = root / name
        if path.suffix not in {".py", ".js", ".cjs", ".mjs", ".ts", ".tsx"} or not path.is_file():
            continue
        reason = next((why for prefix, why in policy["excluded_paths"].items() if name.startswith(prefix)), None)
        if reason is None and any(part in policy["excluded_directory_names"] for part in path.relative_to(root).parts):
            reason = "Excluded directory name (policy.json)"
        if reason is None and (".min." in name or name.startswith("tools/hero_scene/vendor/")):
            reason = "Vendored/minified browser library"
        if reason:
            excluded.append({"path": name, "reason": reason})
        else:
            parts = Path(name).parts
            is_test = "tests" in parts or path.name.startswith("test_") or path.name.endswith("_test.py")
            files.append({"path": name, "test": is_test, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    return {"files": files, "excluded": excluded}


def invoke(command: list[str], root: Path, out: Path, label: str, env: dict | None = None, timeout: int = 900) -> dict:
    try:
        run = subprocess.run(command, cwd=root, capture_output=True, encoding="utf-8", errors="replace",
                             env=env, timeout=timeout)
        (out / f"{label}.stdout.log").write_text(run.stdout, encoding="utf-8")
        (out / f"{label}.stderr.log").write_text(run.stderr, encoding="utf-8")
        return {"command": command, "exit_code": run.returncode, "status": "PASS" if run.returncode == 0 else "FAIL"}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": command, "exit_code": None, "status": "NOT_RUN", "error": str(exc)}


def _syntax_findings(root: Path, python: list[str]) -> list[dict]:
    errors = []
    for name in python:
        try:
            ast.parse((root / name).read_text(encoding="utf-8-sig"), filename=name)
        except (SyntaxError, UnicodeError) as exc:
            errors.append({"path": name, "error": str(exc)})
    return errors


def _lint_findings(root: Path, out: Path, python: list[str]) -> tuple[str, list[dict]]:
    if importlib.util.find_spec("ruff") is None:
        return "NOT_RUN", []
    findings = []
    # Batch commands keep the Windows command line comfortably below its limit.
    for index in range(0, len(python), 50):
        run = invoke(
            [sys.executable, "-m", "ruff", "check", "--select", "E9,F821,F822,F823",
             "--output-format", "json", *python[index:index + 50]],
            root, out, f"lint-{index}",
        )
        if run["exit_code"] in (0, 1):
            findings.extend(json.loads((out / f"lint-{index}.stdout.log").read_text(encoding="utf-8")))
        else:
            findings.append({"error": run})
    return ("FAIL" if findings else "PASS"), findings


def _complexity_findings(
    root: Path, files: list[dict], python: list[str], limit: int,
) -> tuple[str, list[dict], list[dict]]:
    try:
        from radon.complexity import cc_visit
    except ImportError:
        return "NOT_RUN", [], []
    test_paths = {item["path"] for item in files if item["test"]}
    complexity = []
    for name in python:
        if name in test_paths:
            continue
        try:
            blocks = cc_visit((root / name).read_text(encoding="utf-8-sig"))
            blocks += [method for block in list(blocks) for method in getattr(block, "methods", [])]
            complexity.extend(
                {"path": name, "name": block.name, "line": block.lineno,
                 "complexity": block.complexity}
                for block in blocks
            )
        except (SyntaxError, UnicodeError):
            pass  # Already a hard syntax failure above.
    complexity.sort(key=lambda row: (-row["complexity"], row["path"], row["line"]))
    violations = [row for row in complexity if row["complexity"] > limit]
    return ("FAIL" if violations else "PASS"), violations, complexity


def _javascript_findings(root: Path, out: Path, files: list[dict]) -> list[dict]:
    scripts = (item for item in files if Path(item["path"]).suffix in {".js", ".cjs", ".mjs"})
    return [
        {"path": item["path"], **invoke(
            ["node", "--check", item["path"]], root, out, f"javascript-{index}"
        )}
        for index, item in enumerate(scripts)
    ]


def static_checks(root: Path, out: Path, files: list[dict], policy: dict) -> dict:
    python = [f["path"] for f in files if f["path"].endswith(".py")]
    syntax_errors = _syntax_findings(root, python)
    lint_status, lint = _lint_findings(root, out, python)
    complexity_status, violations, complexity = _complexity_findings(
        root, files, python, policy["max_cyclomatic_complexity"]
    )
    javascript = _javascript_findings(root, out, files)
    result = {"syntax": {"status": "FAIL" if syntax_errors else "PASS", "errors": syntax_errors, "files": len(python)},
              "lint": {"status": lint_status, "findings": lint},
              "complexity": {"status": complexity_status, "limit": policy["max_cyclomatic_complexity"], "violations": violations, "blocks": complexity},
              "javascript": {"status": "PASS" if all(r["status"] == "PASS" for r in javascript) else "FAIL", "files": javascript}}
    write_json(out / "static.json", result)
    return result


def coverage_checks(root: Path, out: Path, files: list[dict], policy: dict) -> dict:
    if importlib.util.find_spec("coverage") is None:
        return {"status": "NOT_RUN", "reason": "Install requirements-quality.txt"}
    from coverage import Coverage
    database = out / ".coverage"
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "COVERAGE_FILE": str(database)}
    command = [sys.executable, "-m", "coverage", "run", "--branch", "-m", "tools.quality.test_suite", "--junit", str(out / "tests.xml")]
    run = invoke(command, root, out, "tests", env)
    if not database.exists():
        return {"status": "FAIL", "reason": "No coverage database", "test_run": run}
    coverage = Coverage(data_file=str(database), branch=True)
    coverage.load()
    # Explicit morfs include files never imported. This prevents inflated totals.
    source = [str(root / f["path"]) for f in files if f["path"].endswith(".py") and not f["test"]]
    try:
        coverage.json_report(morfs=source, outfile=str(out / "coverage.json"))
        coverage.html_report(morfs=source, directory=str(out / "coverage-html"))
    except Exception as exc:
        return {"status": "FAIL", "reason": f"Coverage report failed: {exc}", "test_run": run}
    data = json.loads((out / "coverage.json").read_text(encoding="utf-8"))
    totals = data["totals"]
    missing = [{"path": name, **value["summary"]} for name, value in data["files"].items() if value["summary"]["missing_lines"] or value["summary"].get("missing_branches", 0)]
    missing.sort(key=lambda row: (-row["missing_lines"], row["path"]))
    junit = ET.parse(out / "tests.xml").getroot() if (out / "tests.xml").exists() else None
    counts = {key: sum(int(s.get(key, 0)) for s in junit.iter("testsuite")) if junit is not None else 0 for key in ("tests", "failures", "errors", "skipped")}
    result = {"status": "PASS" if run["status"] == "PASS" and totals["percent_covered"] >= policy["coverage_target_percent"] and counts["skipped"] == 0 else "FAIL",
              "target_percent": policy["coverage_target_percent"], "totals": totals, "source_files": len(source), "test_run": run, "test_counts": counts, "uncovered": missing,
              "scope": "All inventoried first-party Python source. GPU/cloud/media readiness is separate; subprocess coverage is not implicitly assumed."}
    write_json(out / "coverage-gate.json", result)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["all", "static", "coverage", "inventory"])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("artifacts/quality/metrics"))
    args = parser.parse_args()
    root = args.root.resolve()
    base = args.output if args.output.is_absolute() else root / args.output
    out = base / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8])
    out.mkdir(parents=True, exist_ok=False)
    policy = json.loads((root / "quality/policy.json").read_text(encoding="utf-8"))
    inv = inventory(root, policy)
    write_json(out / "inventory.json", inv)
    report = {"schema_version": "quality.metrics.v1", "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
              "working_tree_sha256": hashlib.sha256(json.dumps(inv["files"], sort_keys=True).encode()).hexdigest(), "policy_sha256": hashlib.sha256((root / "quality/policy.json").read_bytes()).hexdigest(),
              "python": sys.version, "evidence_dir": str(out), "phases": {}}
    if args.phase in {"all", "static"}:
        report["phases"].update(static_checks(root, out, inv["files"], policy))
    if args.phase in {"all", "coverage"}:
        report["phases"]["coverage"] = coverage_checks(root, out, inv["files"], policy)
    statuses = [phase["status"] for phase in report["phases"].values()]
    report["status"] = "FAIL" if "FAIL" in statuses else "DEGRADED" if "NOT_RUN" in statuses else "PASS"
    write_json(out / "report.json", report)
    print(json.dumps({"status": report["status"], "report": str(out / "report.json"), "source_files": len(inv["files"]), "phases": {name: p["status"] for name, p in report["phases"].items()}}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
