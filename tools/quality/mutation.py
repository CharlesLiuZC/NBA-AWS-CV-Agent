"""Retained-overlay AST mutation runner for a narrow critical-code slice.

The runner never writes a mutated byte to the repository source.  For every
mutation it creates a retained, minimal workspace below
``artifacts/quality/mutation-runs`` and runs the declared pytest nodes there.
It first proves the unmodified baseline passes and that coverage reaches every
mutation site.  Only JUnit assertion failures classify a mutant as KILLED;
collection/import errors, runtime errors and timeouts are reported separately.

This is deliberately scoped mutation testing.  ``quality/mutation_targets.json``
names the modules, functions, line ranges, operators and tests.  The report is
not a whole-repository mutation score.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


TARGET_SCHEMA = "mutation-targets/v1"
REPORT_SCHEMA = "mutation-report/v1"
DEFAULT_TARGET_MANIFEST = Path("quality/mutation_targets.json")
DEFAULT_OUTPUT = Path("artifacts/quality/mutation-report.json")
DEFAULT_RUN_ROOT = Path("artifacts/quality/mutation-runs")
MUTANT_STATES = ("KILLED", "SURVIVED", "INVALID", "TIMEOUT", "ERROR", "NOT_COVERED")
SUPPORTED_OPERATORS = {
    "comparison_boundary",
    "comparison_negation",
    "boolean_connector",
    "unary_not",
    "quantifier",
}


class MutationConfigError(ValueError):
    pass


@dataclass(frozen=True)
class MutationPoint:
    ordinal: int
    kind: str
    line: int
    column: int
    subindex: int | None
    before: str
    after: str
    function: str | None
    statement_start: int
    statement_end: int


_COMPARE_MUTATIONS: dict[type[ast.cmpop], tuple[type[ast.cmpop], str, str, str]] = {
    ast.Lt: (ast.LtE, "comparison_boundary", "<", "<="),
    ast.LtE: (ast.Lt, "comparison_boundary", "<=", "<"),
    ast.Gt: (ast.GtE, "comparison_boundary", ">", ">="),
    ast.GtE: (ast.Gt, "comparison_boundary", ">=", ">"),
    ast.Eq: (ast.NotEq, "comparison_negation", "==", "!="),
    ast.NotEq: (ast.Eq, "comparison_negation", "!=", "=="),
    ast.In: (ast.NotIn, "comparison_negation", "in", "not in"),
    ast.NotIn: (ast.In, "comparison_negation", "not in", "in"),
    ast.Is: (ast.IsNot, "comparison_negation", "is", "is not"),
    ast.IsNot: (ast.Is, "comparison_negation", "is not", "is"),
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _git_sha(root: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True,
            capture_output=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = proc.stdout.strip()
    return value if proc.returncode == 0 and value else None


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _unique_run_dir(root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = root / f"run-{stamp}"
    candidate = base
    index = 1
    while candidate.exists():
        candidate = Path(f"{base}-{index:02d}")
        index += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def _within(root: Path, value: Path, label: str) -> Path:
    resolved = value.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise MutationConfigError(f"{label} escapes repository root: {value}") from exc
    return resolved


def _node_source(node: str) -> str:
    if not isinstance(node, str) or "::" not in node:
        raise MutationConfigError(f"pytest node must include a selector: {node!r}")
    source = node.split("::", 1)[0]
    if not source.endswith(".py"):
        raise MutationConfigError(f"pytest node source must be a .py file: {node!r}")
    return source


def _read_target_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MutationConfigError(f"cannot read mutation target manifest {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != TARGET_SCHEMA:
        raise MutationConfigError(f"target manifest schema_version must be {TARGET_SCHEMA!r}")
    allowed_top = {"schema_version", "scope", "limitations", "targets"}
    unknown_top = set(data) - allowed_top
    if unknown_top:
        raise MutationConfigError(f"unknown target manifest field(s): {sorted(unknown_top)}")
    targets = data.get("targets")
    if not isinstance(targets, list) or not targets:
        raise MutationConfigError("target manifest must contain a non-empty targets list")
    return data


def _validate_target_shape(target: object, where: str) -> dict[str, Any]:
    if not isinstance(target, dict):
        raise MutationConfigError(f"{where} must be an object")
    allowed = {"id", "path", "tests", "functions", "line_ranges", "operators", "description"}
    required = {"id", "path", "tests", "functions", "operators"}
    unknown = set(target) - allowed
    missing = required - set(target)
    if unknown or missing:
        raise MutationConfigError(f"{where} unknown={sorted(unknown)} missing={sorted(missing)}")
    return target


def _target_id(target: Mapping[str, Any], where: str, seen: set[str]) -> str:
    target_id = target["id"]
    if not isinstance(target_id, str) or not re.match(r"^[a-z0-9][a-z0-9_-]*$", target_id):
        raise MutationConfigError(f"{where}.id has invalid format")
    if target_id in seen:
        raise MutationConfigError(f"duplicate target id: {target_id}")
    seen.add(target_id)
    return target_id


def _target_source(target: Mapping[str, Any], root: Path, where: str) -> tuple[Path, Path]:
    relpath = Path(target["path"])
    source = _within(root, root / relpath, f"{where}.path")
    if not source.is_file() or source.suffix != ".py":
        raise MutationConfigError(f"{where}.path must identify an existing Python file")
    return relpath, source


def _target_tests(target: Mapping[str, Any], root: Path, where: str) -> list[str]:
    tests = target["tests"]
    if not isinstance(tests, list) or not tests:
        raise MutationConfigError(f"{where}.tests must be non-empty (empty harness is forbidden)")
    for node in tests:
        test_source = _within(root, root / _node_source(node), f"{where}.tests")
        if not test_source.is_file():
            raise MutationConfigError(f"bound test source does not exist: {node}")
    return tests


def _target_functions(target: Mapping[str, Any], where: str) -> list[str]:
    functions = target["functions"]
    if not isinstance(functions, list) or not functions or not all(
        isinstance(item, str) and item for item in functions
    ):
        raise MutationConfigError(f"{where}.functions must be a non-empty string list")
    return functions


def _derived_ranges(source: Path, functions: list[str], where: str) -> list[list[int]]:
    try:
        source_tree = ast.parse(source.read_text(encoding="utf-8-sig"), filename=str(source))
    except SyntaxError as exc:
        raise MutationConfigError(f"{where}.path is not parseable: {exc}") from exc
    function_nodes = [
        node for node in ast.walk(source_tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in functions
    ]
    ranges = [[int(node.lineno), int(node.end_lineno or node.lineno)] for node in function_nodes]
    if len(ranges) != len(set(functions)):
        found = {node.name for node in function_nodes}
        raise MutationConfigError(
            f"{where}.functions not found uniquely: {sorted(set(functions) - found)}"
        )
    return ranges


def _normalized_ranges(
    target: Mapping[str, Any], source: Path, functions: list[str], where: str,
) -> tuple[list[list[int]], str]:
    ranges = target.get("line_ranges")
    origin = "explicit"
    if ranges is None:
        origin = "derived_function_body"
        ranges = _derived_ranges(source, functions, where)
    if not isinstance(ranges, list) or not ranges:
        raise MutationConfigError(f"{where}.line_ranges must be non-empty when supplied")
    normalized = []
    for value in ranges:
        if not (isinstance(value, list) and len(value) == 2 and all(
            isinstance(number, int) and number > 0 for number in value
        )):
            raise MutationConfigError(
                f"{where}.line_ranges entries must be [positive_start, positive_end]"
            )
        if value[0] > value[1]:
            raise MutationConfigError(f"{where}.line_ranges start exceeds end")
        normalized.append(value)
    return normalized, origin


def _target_operators(target: Mapping[str, Any], where: str) -> list[str]:
    operators = target["operators"]
    if not isinstance(operators, list) or not operators:
        raise MutationConfigError(f"{where}.operators must be non-empty")
    unsupported = set(operators) - SUPPORTED_OPERATORS
    if unsupported:
        raise MutationConfigError(f"{where} unsupported operators: {sorted(unsupported)}")
    return operators


def _normalize_target(
    target_value: object, index: int, root: Path, seen: set[str],
) -> dict[str, Any]:
    where = f"targets[{index}]"
    target = _validate_target_shape(target_value, where)
    target_id = _target_id(target, where, seen)
    relpath, source = _target_source(target, root, where)
    tests = _target_tests(target, root, where)
    functions = _target_functions(target, where)
    ranges, ranges_origin = _normalized_ranges(target, source, functions, where)
    operators = _target_operators(target, where)
    return {
        "id": target_id,
        "path": relpath.as_posix(),
        "tests": tests,
        "functions": functions,
        "line_ranges": ranges,
        "line_ranges_origin": ranges_origin,
        "operators": operators,
        "description": target.get("description", ""),
    }


def load_target_manifest(path: Path, root: Path) -> dict[str, Any]:
    data = _read_target_manifest(path)
    seen: set[str] = set()
    normalized = [
        _normalize_target(target, index, root, seen)
        for index, target in enumerate(data["targets"])
    ]
    return {
        "schema_version": TARGET_SCHEMA,
        "scope": data.get("scope", ""),
        "limitations": data.get("limitations", []),
        "targets": normalized,
    }


def _line_allowed(line: int, ranges: Iterable[list[int]]) -> bool:
    return any(start <= line <= end for start, end in ranges)


class _MutationCollector(ast.NodeVisitor):
    def __init__(self, functions: set[str], ranges: list[list[int]], operators: set[str]):
        self.functions = functions
        self.ranges = ranges
        self.operators = operators
        self.function_stack: list[str] = []
        self.statement_stack: list[tuple[int, int]] = []
        self.points: list[MutationPoint] = []

    def visit(self, node: ast.AST) -> Any:
        is_statement = isinstance(node, ast.stmt)
        if is_statement:
            start = int(getattr(node, "lineno", 0) or 0)
            end = int(getattr(node, "end_lineno", start) or start)
            self.statement_stack.append((start, end))
        try:
            return super().visit(node)
        finally:
            if is_statement:
                self.statement_stack.pop()

    @property
    def current_function(self) -> str | None:
        return self.function_stack[-1] if self.function_stack else None

    def _allowed(self, node: ast.AST, kind: str) -> bool:
        line = int(getattr(node, "lineno", 0) or 0)
        return kind in self.operators and self.current_function in self.functions and _line_allowed(line, self.ranges)

    def _add(self, node: ast.AST, kind: str, before: str, after: str, subindex: int | None = None) -> None:
        statement_start, statement_end = self.statement_stack[-1] if self.statement_stack else (
            int(getattr(node, "lineno", 0) or 0), int(getattr(node, "end_lineno", 0) or 0)
        )
        self.points.append(MutationPoint(
            ordinal=len(self.points) + 1,
            kind=kind,
            line=int(getattr(node, "lineno", 0) or 0),
            column=int(getattr(node, "col_offset", 0) or 0),
            subindex=subindex,
            before=before,
            after=after,
            function=self.current_function,
            statement_start=statement_start,
            statement_end=statement_end,
        ))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.function_stack.append(node.name)
        self.generic_visit(node)
        self.function_stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Compare(self, node: ast.Compare) -> None:
        for index, op in enumerate(node.ops):
            mutation = _COMPARE_MUTATIONS.get(type(op))
            if mutation and self._allowed(node, mutation[1]):
                _, kind, before, after = mutation
                self._add(node, kind, before, after, index)
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if self._allowed(node, "boolean_connector"):
            before, after = ("and", "or") if isinstance(node.op, ast.And) else ("or", "and")
            self._add(node, "boolean_connector", before, after)
        self.generic_visit(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if isinstance(node.op, ast.Not) and self._allowed(node, "unary_not"):
            self._add(node, "unary_not", "not expression", "expression")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in {"all", "any"}
            and self._allowed(node, "quantifier")
        ):
            after = "any" if node.func.id == "all" else "all"
            self._add(node, "quantifier", node.func.id, after)
        self.generic_visit(node)


def collect_mutation_points(source_text: str, target: dict[str, Any]) -> tuple[ast.Module, list[MutationPoint]]:
    tree = ast.parse(source_text, filename=target["path"], type_comments=True)
    collector = _MutationCollector(set(target["functions"]), target["line_ranges"], set(target["operators"]))
    collector.visit(tree)
    return tree, collector.points


class _ApplyMutation(ast.NodeTransformer):
    def __init__(self, point: MutationPoint):
        self.point = point
        self.function_stack: list[str] = []
        self.applied = False

    @property
    def current_function(self) -> str | None:
        return self.function_stack[-1] if self.function_stack else None

    def _match(self, node: ast.AST, kind: str, subindex: int | None = None) -> bool:
        return (
            not self.applied
            and kind == self.point.kind
            and int(getattr(node, "lineno", 0) or 0) == self.point.line
            and int(getattr(node, "col_offset", 0) or 0) == self.point.column
            and self.current_function == self.point.function
            and subindex == self.point.subindex
        )

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        self.function_stack.append(node.name)
        result = self.generic_visit(node)
        self.function_stack.pop()
        return result

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        node = self.generic_visit(node)
        for index, op in enumerate(node.ops):
            mutation = _COMPARE_MUTATIONS.get(type(op))
            if mutation and self._match(node, mutation[1], index):
                node.ops[index] = mutation[0]()
                self.applied = True
                break
        return node

    def visit_BoolOp(self, node: ast.BoolOp) -> ast.AST:
        node = self.generic_visit(node)
        if self._match(node, "boolean_connector"):
            node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            self.applied = True
        return node

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        node = self.generic_visit(node)
        if isinstance(node.op, ast.Not) and self._match(node, "unary_not"):
            self.applied = True
            return ast.copy_location(node.operand, node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.AST:
        node = self.generic_visit(node)
        if isinstance(node.func, ast.Name) and node.func.id in {"all", "any"} and self._match(node, "quantifier"):
            node.func.id = "any" if node.func.id == "all" else "all"
            self.applied = True
        return node


def render_mutant(tree: ast.Module, point: MutationPoint) -> str:
    copied = copy.deepcopy(tree)
    transformer = _ApplyMutation(point)
    mutated = transformer.visit(copied)
    if not transformer.applied:
        raise RuntimeError(f"could not apply mutation point {point}")
    ast.fix_missing_locations(mutated)
    return ast.unparse(mutated) + "\n"


def _run_command(argv: list[str], cwd: Path, timeout_s: float, stdout_path: Path, stderr_path: Path) -> dict[str, Any]:
    started = time.perf_counter()
    stdout = stderr = ""
    timed_out = False
    error = None
    returncode: int | None = None
    try:
        proc = subprocess.run(
            argv,
            cwd=cwd,
            text=False,
            capture_output=True,
            timeout=timeout_s,
            check=False,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
        returncode = proc.returncode
        stdout = (proc.stdout or b"").decode("utf-8", errors="replace")
        stderr = (proc.stderr or b"").decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        error = f"timeout after {timeout_s}s"
    except OSError as exc:
        error = str(exc)
    duration = round(time.perf_counter() - started, 6)
    stdout_path.parent.mkdir(parents=True, exist_ok=True)
    stdout_path.write_text(stdout, encoding="utf-8", errors="replace")
    stderr_path.write_text(stderr, encoding="utf-8", errors="replace")
    return {
        "command": shlex.join(argv),
        "returncode": returncode,
        "timed_out": timed_out,
        "duration_s": duration,
        "stdout_log": str(stdout_path),
        "stderr_log": str(stderr_path),
        "error": error,
    }


def _junit_counts(path: Path) -> dict[str, int] | None:
    if not path.is_file():
        return None
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None
    cases = list(root.iter("testcase"))
    failures = sum(c.find("failure") is not None for c in cases)
    errors = sum(c.find("error") is not None for c in cases)
    skipped = sum(c.find("skipped") is not None for c in cases)
    return {
        "tests": len(cases),
        "passed": len(cases) - failures - errors - skipped,
        "failures": failures,
        "errors": errors,
        "skipped": skipped,
    }


def _coverage_lines(root: Path, coverage_json: Path, target_path: Path) -> set[int]:
    try:
        data = json.loads(coverage_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    target = target_path.resolve()
    for key, detail in (data.get("files") or {}).items():
        candidate = Path(key)
        if not candidate.is_absolute():
            candidate = root / candidate
        if candidate.resolve() == target:
            return {int(n) for n in detail.get("executed_lines", [])}
    return set()


def _run_baseline(root: Path, run_dir: Path, target: dict[str, Any], timeout_s: float) -> dict[str, Any]:
    target_dir = run_dir / "baseline" / target["id"]
    target_dir.mkdir(parents=True, exist_ok=False)
    junit = target_dir / "junit.xml"
    coverage_data = target_dir / ".coverage"
    coverage_json = target_dir / "coverage.json"
    argv = [
        sys.executable, "-m", "coverage", "run", "--branch",
        f"--data-file={coverage_data}", "-m", "pytest", *target["tests"],
        "-q", f"--junitxml={junit}",
    ]
    execution = _run_command(argv, root, timeout_s, target_dir / "stdout.log", target_dir / "stderr.log")
    counts = _junit_counts(junit)
    result = {
        "target_id": target["id"],
        "status": "ERROR",
        "tests": target["tests"],
        "junit": str(junit),
        "junit_counts": counts,
        **execution,
    }
    if execution["timed_out"]:
        result["status"] = "TIMEOUT"
        return result
    if execution["error"]:
        return result
    if counts is None:
        result["error"] = "baseline produced no readable JUnit report"
        return result
    if execution["returncode"] != 0 or counts["failures"] or counts["errors"]:
        result["status"] = "FAIL"
        result["error"] = "baseline tests did not pass"
        return result
    if counts["tests"] == 0 or counts["passed"] == 0 or counts["skipped"]:
        result["status"] = "FAIL"
        result["error"] = "BAD_HARNESS: baseline selected no passing tests or included skips"
        return result
    cov_exec = _run_command(
        [sys.executable, "-m", "coverage", "json", f"--data-file={coverage_data}", "-o", str(coverage_json)],
        root,
        timeout_s,
        target_dir / "coverage.stdout.log",
        target_dir / "coverage.stderr.log",
    )
    result["coverage_command"] = cov_exec
    if cov_exec["returncode"] != 0 or not coverage_json.is_file():
        result["status"] = "ERROR"
        result["error"] = "coverage evidence could not be generated"
        return result
    lines = _coverage_lines(root, coverage_json, root / target["path"])
    result["covered_lines"] = sorted(lines)
    result["coverage_json"] = str(coverage_json)
    if not lines:
        result["status"] = "FAIL"
        result["error"] = "BAD_HARNESS: tests passed but never imported/executed the mutation target"
        return result
    result["status"] = "PASS"
    return result


def _copy_workspace(root: Path, workspace: Path, target: dict[str, Any]) -> None:
    target_rel = Path(target["path"])
    source_parent = root / target_rel.parent
    dest_parent = workspace / target_rel.parent
    shutil.copytree(
        source_parent,
        dest_parent,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc", "*.pyo"),
    )
    copied_tests: set[str] = set()
    for node in target["tests"]:
        rel = _node_source(node)
        if rel in copied_tests:
            continue
        copied_tests.add(rel)
        src = root / rel
        dst = workspace / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    # The no-bypass contract reads this source as data.  Keep that explicit
    # dependency in the minimal overlay when it exists.
    make_demo = root / "tools/make_demo.py"
    if make_demo.is_file():
        copied = workspace / "tools/make_demo.py"
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(make_demo, copied)


def _mutant_record_base(
    root: Path,
    target: dict[str, Any],
    point: MutationPoint,
    mutant_id: str,
    artifact_dir: Path,
    original_hash: str,
) -> dict[str, Any]:
    return {
        "id": mutant_id,
        "target_id": target["id"],
        "target_path": target["path"],
        "mutation": asdict(point),
        "tests": target["tests"],
        "status": "ERROR",
        "source_sha256_before": original_hash,
        "source_sha256_mutated": None,
        "source_sha256_after": None,
        "artifact_dir": str(artifact_dir.relative_to(root) if artifact_dir.is_relative_to(root) else artifact_dir),
        "workspace_retained": True,
        "commands": {},
        "junit_counts": None,
        "error": None,
    }


def _run_mutant(
    root: Path,
    run_dir: Path,
    target: dict[str, Any],
    tree: ast.Module,
    point: MutationPoint,
    index: int,
    timeout_s: float,
    original_hash: str,
) -> dict[str, Any]:
    mutant_id = f"{target['id']}-m{index:04d}"
    artifact_dir = run_dir / "mutants" / mutant_id
    workspace = artifact_dir / "workspace"
    artifact_dir.mkdir(parents=True, exist_ok=False)
    _copy_workspace(root, workspace, target)
    overlay_source = workspace / target["path"]
    record = _mutant_record_base(root, target, point, mutant_id, artifact_dir, original_hash)
    try:
        mutant_text = render_mutant(tree, point)
        overlay_source.write_text(mutant_text, encoding="utf-8")
        record["source_sha256_mutated"] = _sha256_file(overlay_source)
        (artifact_dir / "mutation.diff.txt").write_text(
            f"{target['path']}:{point.line}:{point.column} {point.before} -> {point.after}\n",
            encoding="utf-8",
        )
    except Exception as exc:
        record["status"] = "INVALID"
        record["error"] = f"mutation could not be rendered: {exc}"
        record["source_sha256_after"] = _sha256_file(root / target["path"])
        return record

    compile_exec = _run_command(
        [sys.executable, "-m", "py_compile", str(overlay_source)],
        workspace,
        timeout_s,
        artifact_dir / "compile.stdout.log",
        artifact_dir / "compile.stderr.log",
    )
    record["commands"]["compile"] = compile_exec
    if compile_exec["timed_out"]:
        record["status"] = "TIMEOUT"
        record["error"] = "mutant compile timed out"
    elif compile_exec["returncode"] != 0 or compile_exec["error"]:
        record["status"] = "INVALID"
        record["error"] = "mutant does not compile"
    else:
        collect_exec = _run_command(
            [sys.executable, "-m", "pytest", *target["tests"], "--collect-only", "-q"],
            workspace,
            timeout_s,
            artifact_dir / "collect.stdout.log",
            artifact_dir / "collect.stderr.log",
        )
        record["commands"]["collect"] = collect_exec
        if collect_exec["timed_out"]:
            record["status"] = "TIMEOUT"
            record["error"] = "mutant test collection timed out"
        elif collect_exec["returncode"] != 0 or collect_exec["error"]:
            # Import and collection failures are invalid mutants/harnesses. They
            # are never counted as test kills.
            record["status"] = "INVALID"
            record["error"] = "mutant failed test collection/import"
        else:
            junit = artifact_dir / "junit.xml"
            test_exec = _run_command(
                [sys.executable, "-m", "pytest", *target["tests"], "-q", f"--junitxml={junit}"],
                workspace,
                timeout_s,
                artifact_dir / "test.stdout.log",
                artifact_dir / "test.stderr.log",
            )
            record["commands"]["test"] = test_exec
            counts = _junit_counts(junit)
            record["junit"] = str(junit.relative_to(root) if junit.is_relative_to(root) else junit)
            record["junit_counts"] = counts
            if test_exec["timed_out"]:
                record["status"] = "TIMEOUT"
                record["error"] = "mutant test timed out"
            elif test_exec["error"]:
                record["status"] = "ERROR"
                record["error"] = test_exec["error"]
            elif counts is None:
                record["status"] = "ERROR"
                record["error"] = "mutant test produced no readable JUnit report"
            elif counts["errors"]:
                record["status"] = "ERROR"
                record["error"] = "pytest reported runtime/setup/teardown errors"
            elif counts["failures"]:
                record["status"] = "KILLED"
            elif test_exec["returncode"] == 0 and counts["passed"] > 0 and counts["skipped"] == 0:
                record["status"] = "SURVIVED"
            else:
                record["status"] = "ERROR"
                record["error"] = "pytest result was neither an assertion failure nor a clean pass"

    record["source_sha256_after"] = _sha256_file(root / target["path"])
    if record["source_sha256_after"] != original_hash:
        record["status"] = "ERROR"
        record["error"] = "repository source hash changed during isolated mutation run"
    return record


def _report_base(root: Path, command: str, config: dict[str, Any], run_dir: Path) -> dict[str, Any]:
    return {
        "schema_version": REPORT_SCHEMA,
        "kind": "scoped_ast_mutation",
        "generated_at": None,
        "git_sha": _git_sha(root),
        "command": command,
        "status": "NOT_RUN",
        "mode": "partial",
        "scope": config.get("scope", ""),
        "coverage_scope": {
            "mode": "partial",
            "target_paths": [target["path"] for target in config.get("targets", [])],
            "line_ranges": {target["id"]: target["line_ranges"] for target in config.get("targets", [])},
            "operators": sorted({op for target in config.get("targets", []) for op in target["operators"]}),
            "whole_repository": False,
        },
        "limitations": list(config.get("limitations") or []) + [
            "This is a declared critical-module slice, not whole-repository mutation testing.",
            "Only the operators and line ranges in quality/mutation_targets.json are generated.",
        ],
        "run_metadata": {
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "run_dir": str(run_dir.relative_to(root) if run_dir.is_relative_to(root) else run_dir),
            "artifacts_retained": True,
        },
        "counts": {
            "targets": 0,
            "mutants": 0,
            "killed": 0,
            "survived": 0,
            "invalid": 0,
            "timeout": 0,
            "error": 0,
            "not_covered": 0,
        },
        "baseline": [],
        "targets": [],
        "results": [],
        "errors": [],
    }


def _baseline_for_target(
    root: Path, run_dir: Path, target: dict[str, Any], timeout_s: float,
) -> tuple[dict[str, Any], tuple[ast.Module, list[MutationPoint], str, set[int]], bool]:
    source_path = root / target["path"]
    source_text = source_path.read_text(encoding="utf-8-sig")
    source_hash = _sha256_file(source_path)
    tree, points = collect_mutation_points(source_text, target)
    if not points:
        baseline = {
            "target_id": target["id"],
            "status": "FAIL",
            "error": "BAD_HARNESS: declared scope generated zero supported mutation points",
            "tests": target["tests"],
            "covered_lines": [],
        }
        return baseline, (tree, points, source_hash, set()), True

    baseline = _run_baseline(root, run_dir, target, timeout_s)
    covered_lines = set(baseline.get("covered_lines") or [])
    uncovered_points = [
        point for point in points
        if not any(line in covered_lines for line in range(
            point.statement_start, point.statement_end + 1
        ))
    ]
    uncovered_ordinals = {point.ordinal for point in uncovered_points}
    uncovered = sorted({point.line for point in uncovered_points})
    baseline["mutation_points"] = len(points)
    baseline["mutation_lines"] = sorted({point.line for point in points})
    baseline["uncovered_mutation_lines"] = uncovered
    baseline["covered_mutation_points"] = len(points) - len(uncovered_points)
    baseline["uncovered_mutation_points"] = len(uncovered_points)
    if baseline["status"] == "PASS" and uncovered:
        baseline["status"] = "FAIL"
        baseline["partial_execution_allowed"] = True
        baseline["error"] = (
            f"BAD_HARNESS: mutation line(s) not executed by baseline: {uncovered}"
        )
    fatal = baseline["status"] != "PASS" and not baseline.get("partial_execution_allowed")
    return baseline, (tree, points, source_hash, uncovered_ordinals), fatal


def _prepare_baselines(
    root: Path,
    run_dir: Path,
    selected: list[dict[str, Any]],
    timeout_s: float,
    report: dict[str, Any],
) -> tuple[bool, dict[str, tuple[ast.Module, list[MutationPoint], str, set[int]]]]:
    fatal_baseline = False
    target_points: dict[str, tuple[ast.Module, list[MutationPoint], str, set[int]]] = {}
    for target in selected:
        baseline, prepared, fatal = _baseline_for_target(root, run_dir, target, timeout_s)
        report["baseline"].append(baseline)
        if baseline["status"] != "PASS":
            report["errors"].append({
                "target_id": target["id"],
                "type": (
                    "BAD_HARNESS" if "BAD_HARNESS" in str(baseline.get("error"))
                    else "BASELINE_FAILED"
                ),
                "message": baseline.get("error") or baseline["status"],
            })
        target_points[target["id"]] = prepared
        fatal_baseline = fatal_baseline or fatal
    return fatal_baseline, target_points


def _target_result(
    target: dict[str, Any], points: list[MutationPoint], source_hash: str,
    uncovered_ordinals: set[int],
) -> dict[str, Any]:
    return {
        "id": target["id"],
        "path": target["path"],
        "description": target["description"],
        "source_sha256": source_hash,
        "tests": target["tests"],
        "operators": target["operators"],
        "line_ranges": target["line_ranges"],
        "mutation_count": len(points),
        "covered_mutation_count": len(points) - len(uncovered_ordinals),
        "not_covered_mutation_count": len(uncovered_ordinals),
    }


def _not_covered_result(
    root: Path,
    run_dir: Path,
    target: dict[str, Any],
    point: MutationPoint,
    mutant_id: str,
    source_hash: str,
) -> dict[str, Any]:
    artifact_dir = run_dir / "mutants" / mutant_id
    artifact_dir.mkdir(parents=True, exist_ok=False)
    (artifact_dir / "NOT_COVERED.txt").write_text(
        f"{target['path']}:{point.line} baseline did not execute "
        f"statement span {point.statement_start}-{point.statement_end}\n",
        encoding="utf-8",
    )
    record = _mutant_record_base(root, target, point, mutant_id, artifact_dir, source_hash)
    record["status"] = "NOT_COVERED"
    record["error"] = "baseline coverage did not reach this mutation point"
    record["source_sha256_after"] = _sha256_file(root / target["path"])
    return record


def _execute_campaign_mutants(
    root: Path,
    run_dir: Path,
    selected: list[dict[str, Any]],
    timeout_s: float,
    target_points: Mapping[str, tuple[ast.Module, list[MutationPoint], str, set[int]]],
    report: dict[str, Any],
) -> None:
    global_index = 0
    for target in selected:
        tree, points, source_hash, uncovered_ordinals = target_points[target["id"]]
        report["targets"].append(
            _target_result(target, points, source_hash, uncovered_ordinals)
        )
        for point in points:
            global_index += 1
            if point.ordinal in uncovered_ordinals:
                mutant_id = f"{target['id']}-m{global_index:04d}"
                record = _not_covered_result(
                    root, run_dir, target, point, mutant_id, source_hash
                )
            else:
                record = _run_mutant(
                    root, run_dir, target, tree, point, global_index, timeout_s, source_hash
                )
            report["results"].append(record)


def _finalize_campaign_status(report: dict[str, Any], fatal_baseline: bool) -> None:
    counts = report["counts"]
    counts["mutants"] = len(report["results"])
    for state in MUTANT_STATES:
        counts[state.lower()] = sum(
            result["status"] == state for result in report["results"]
        )
    if fatal_baseline or counts["error"] or counts["timeout"]:
        report["status"] = "FAIL"
    elif counts["survived"]:
        report["status"] = "FAIL"
        report["errors"].append({
            "type": "SURVIVED_MUTANTS",
            "message": f"{counts['survived']} mutant(s) survived the declared harness",
        })
    elif counts["invalid"]:
        report["status"] = "FAIL"
        report["errors"].append({
            "type": "INVALID_MUTANTS",
            "message": f"{counts['invalid']} mutant(s) were invalid and were not counted as killed",
        })
    elif counts["not_covered"]:
        report["status"] = "FAIL"
        report["errors"].append({
            "type": "NOT_COVERED_MUTANTS",
            "message": (
                f"{counts['not_covered']} mutation point(s) were not executed by the baseline harness"
            ),
        })
    else:
        report["status"] = "PASS" if counts["mutants"] else "NOT_RUN"


def _record_source_integrity(
    root: Path,
    selected: list[dict[str, Any]],
    target_points: Mapping[str, tuple[ast.Module, list[MutationPoint], str, set[int]]],
    report: dict[str, Any],
) -> None:
    report["run_metadata"]["finished_at"] = datetime.now(timezone.utc).isoformat(
        timespec="seconds"
    )
    report["run_metadata"]["source_integrity"] = all(
        _sha256_file(root / target["path"]) == target_points[target["id"]][2]
        for target in selected
    )
    if not report["run_metadata"]["source_integrity"]:
        report["status"] = "FAIL"
        report["errors"].append({
            "type": "SOURCE_INTEGRITY", "message": "a repository source hash changed"
        })


def run_mutation_campaign(
    root: Path,
    target_manifest: Path,
    output: Path | None = None,
    max_targets: int | None = None,
    timeout_s: float = 120.0,
    run_root: Path | None = None,
    command: str = "",
) -> dict[str, Any]:
    root = root.resolve()
    config = load_target_manifest(target_manifest.resolve(), root)
    selected = config["targets"][:max_targets] if max_targets and max_targets > 0 else config["targets"]
    run_root = (run_root or root / DEFAULT_RUN_ROOT).resolve()
    run_dir = _unique_run_dir(run_root)
    report = _report_base(root, command or "mutation run", config, run_dir)
    report["counts"]["targets"] = len(selected)

    # Baseline tests must pass before any mutant runs.  A partially covered
    # function does not suppress useful results: uncovered points are emitted
    # as NOT_COVERED and make the campaign fail, while covered points still run.
    fatal_baseline, target_points = _prepare_baselines(
        root, run_dir, selected, timeout_s, report
    )

    if not fatal_baseline:
        _execute_campaign_mutants(
            root, run_dir, selected, timeout_s, target_points, report
        )
    else:
        report["limitations"].append(
            "Mutation execution was aborted because the required baseline/harness gate failed."
        )

    _finalize_campaign_status(report, fatal_baseline)
    _record_source_integrity(root, selected, target_points, report)
    if output is not None:
        output = output.resolve()
        target_output = output / "mutation-report.json" if output.suffix.lower() != ".json" else output
        _write_json(target_output, report)
    return report


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Retained-overlay scoped AST mutation runner")
    sub = ap.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--root", default=".")
    run.add_argument("--target-manifest", default=str(DEFAULT_TARGET_MANIFEST))
    run.add_argument("--output", default=str(DEFAULT_OUTPUT))
    run.add_argument("--max-targets", type=int, default=None)
    run.add_argument("--timeout", type=float, default=120.0)
    run.add_argument("--run-root", default=str(DEFAULT_RUN_ROOT))
    return ap


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    manifest_path = Path(args.target_manifest)
    if not manifest_path.is_absolute():
        manifest_path = root / manifest_path
    output = Path(args.output)
    if not output.is_absolute():
        output = root / output
    run_root = Path(args.run_root)
    if not run_root.is_absolute():
        run_root = root / run_root
    command = " ".join(sys.argv if argv is None else ["python", "-m", "tools.quality.mutation", *argv])
    try:
        report = run_mutation_campaign(
            root,
            manifest_path,
            output=output,
            max_targets=args.max_targets,
            timeout_s=args.timeout,
            run_root=run_root,
            command=command,
        )
    except MutationConfigError as exc:
        report = {
            "schema_version": REPORT_SCHEMA,
            "kind": "scoped_ast_mutation",
            "generated_at": None,
            "git_sha": _git_sha(root),
            "command": command,
            "status": "FAIL",
            "counts": {"targets": 0, "mutants": 0, "killed": 0, "survived": 0, "invalid": 0, "timeout": 0, "error": 1},
            "baseline": [], "targets": [], "results": [],
            "errors": [{"type": type(exc).__name__, "message": str(exc)}],
            "limitations": ["Mutation execution did not start because the target manifest was invalid."],
        }
        _write_json(output / "mutation-report.json" if output.suffix.lower() != ".json" else output, report)
    print(json.dumps({"status": report["status"], "counts": report["counts"], "errors": report["errors"]}, ensure_ascii=False, sort_keys=True))
    return 0 if report["status"] in {"PASS", "DEGRADED"} else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
