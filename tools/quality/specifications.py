"""Compile and execute the repository's small behaviour specification slice.

The source of truth is an intentionally small JSON/Markdown contract format in
``quality/specs``.  A step is executable only when it names one of the
explicit bindings below; prose is never guessed or silently converted into a
step definition.  Compilation emits normal Gherkin text and a machine-readable
QA manifest.  The manifest then runs the referenced pytest node ids and keeps
the command output as evidence.

This module uses ``gherkin-official`` when it is available.  It does not ship a
home-grown Gherkin parser: a missing parser is a validation error (or an
explicitly reported degraded result from ``--allow-no-parser``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SPEC_SCHEMA = "quality-spec/v1"
MANIFEST_SCHEMA = "quality-manifest/v1"
MANIFEST_KIND = "specification_qa"
DEFAULT_FEATURE_DIR = Path("quality/features")
DEFAULT_QA_DIR = Path("quality/qa")
DEFAULT_OUTPUT = Path("artifacts/quality/specification-manifest.json")
KNOWN_CONTRACTS = {
    "future_isolation",
    "unknown_preservation",
    "claim_withdrawal",
    "pointer_cas",
}

# A binding is a deliberate interface, not a fuzzy natural-language matcher.
# The text is frozen so an accidental edit cannot create an untested step.
STEP_BINDINGS: dict[str, dict[str, str]] = {
    "node_declared": {
        "keyword": "Given",
        "text": "the pytest node \"{pytest_node}\" is declared",
    },
    "node_executed": {
        "keyword": "When",
        "text": "the pytest node is executed",
    },
    "node_passes": {
        "keyword": "Then",
        "text": "the pytest node passes without skips",
    },
}
_STEP_BY_TEXT = {(v["keyword"], v["text"]): k for k, v in STEP_BINDINGS.items()}
_TAG_RE = re.compile(r"^@[A-Za-z0-9][A-Za-z0-9_-]*$")
_NODE_RE = re.compile(r"^(?P<path>[^:]+\.py)(?P<rest>::.+)$")
DOMAIN_TEST_MODULE = "tests/quality/test_domain_bdd.py"
DOMAIN_STEP_BINDINGS = {
    "a synthetic frame at 10 seconds": "state_frame_at_ten",
    "an event at 11.5 seconds": "state_future_event",
    "the FrameState builder reads the decision prefix": "state_build_prefix",
    "the future event is absent from the FrameState": "state_future_absent",
    "a player observation without possession evidence": "state_observation_without_possession",
    "the FrameState builder creates schema v2": "state_build_v2",
    "possession state is unknown rather than false": "state_unknown_preserved",
    "a current pointer at revision r0001": "pointer_current_revision",
    "a stale pointer ETag": "pointer_stale_etag",
    "an update to revision r0002 is attempted": "pointer_attempt_update",
    "the pointer update is rejected": "pointer_rejected",
    "the current pointer remains revision r0001": "pointer_unchanged",
    "a synthetic active claim with corridor defender evidence": "claim_active_corridor",
    "the corridor defender evidence is removed": "claim_remove_corridor",
    "the dependent scenario claim is withdrawn": "claim_dependent_withdrawn",
    "no withdrawn claim remains displayable": "claim_withdrawn_hidden",
}


class SpecificationError(ValueError):
    """A specification is malformed or contains an unbound step."""


class GherkinUnavailable(SpecificationError):
    """The official parser is not installed in the executing environment."""


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _portable_path(path: Path, root: Path) -> str:
    resolved = path.resolve()
    return str(resolved.relative_to(root.resolve()) if resolved.is_relative_to(root.resolve()) else resolved)


def _git_sha(root: Path) -> str | None:
    try:
        p = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    value = p.stdout.strip()
    return value if p.returncode == 0 and value else None


def _load_gherkin_parser():
    try:
        from gherkin.parser import Parser  # type: ignore
    except Exception as exc:  # pragma: no cover - exercised in dependency checks
        raise GherkinUnavailable(
            "gherkin-official is required to validate generated feature files; "
            "install the quality requirements or pass --allow-no-parser"
        ) from exc
    return Parser


def parse_feature(text: str) -> tuple[dict[str, Any], str]:
    """Parse standard Gherkin with the official parser and return its AST."""
    Parser = _load_gherkin_parser()
    try:
        document = Parser().parse(text)
    except Exception as exc:
        raise SpecificationError(f"invalid Gherkin feature: {exc}") from exc
    feature = document.get("feature") if isinstance(document, dict) else None
    if not isinstance(feature, dict) or not feature.get("name"):
        raise SpecificationError("Gherkin parser returned no Feature")
    return document, "gherkin-official"


def _read_markdown_spec(path: Path) -> dict[str, Any]:
    """Read only an explicit ``quality-spec`` JSON fence from Markdown.

    Markdown prose is documentation.  It is never interpreted as a step or
    scenario; a machine-readable fence is required for a Markdown spec.
    """
    text = path.read_text(encoding="utf-8")
    matches = re.findall(r"```(?:quality-spec|json)\s*\n(.*?)\n```", text, flags=re.S | re.I)
    if not matches:
        raise SpecificationError(
            f"{path}: Markdown specs must contain exactly one ```quality-spec JSON fence"
        )
    if len(matches) != 1:
        raise SpecificationError(f"{path}: expected one machine-readable spec fence")
    try:
        value = json.loads(matches[0])
    except json.JSONDecodeError as exc:
        raise SpecificationError(f"{path}: invalid JSON in quality-spec fence: {exc}") from exc
    if not isinstance(value, dict):
        raise SpecificationError(f"{path}: fenced specification must be a JSON object")
    return value


def load_spec_file(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".json":
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SpecificationError(f"{path}: invalid JSON: {exc}") from exc
    elif path.suffix.lower() in {".md", ".markdown"}:
        value = _read_markdown_spec(path)
    else:
        raise SpecificationError(f"unsupported specification format: {path}")
    if not isinstance(value, dict):
        raise SpecificationError(f"{path}: top-level specification must be an object")
    value["_source_path"] = str(path)
    return value


def discover_specs(spec_dir: Path) -> list[Path]:
    if not spec_dir.exists():
        raise SpecificationError(f"specification directory does not exist: {spec_dir}")
    # README/documentation markdown is deliberately ignored unless it carries
    # the explicit quality-spec fence; this keeps prose from becoming code.
    paths = []
    for p in spec_dir.iterdir():
        if not p.is_file() or p.suffix.lower() not in {".json", ".md", ".markdown"}:
            continue
        if p.suffix.lower() == ".json" or re.search(
            r"^```quality-spec\s*$", p.read_text(encoding="utf-8"), flags=re.M | re.I
        ):
            paths.append(p)
    paths.sort()
    if not paths:
        raise SpecificationError(f"no JSON or fenced Markdown specifications found in {spec_dir}")
    return paths


def _fail(path: Path, message: str) -> None:
    raise SpecificationError(f"{path}: {message}")


def _require_keys(value: dict[str, Any], allowed: set[str], required: set[str], path: Path, where: str) -> None:
    unknown = sorted(set(value) - allowed - {"_source_path"})
    if unknown:
        _fail(path, f"{where} has unknown field(s): {', '.join(unknown)}")
    missing = sorted(required - set(value))
    if missing:
        _fail(path, f"{where} is missing required field(s): {', '.join(missing)}")


def _validate_node(root: Path, node: str, path: Path, where: str) -> None:
    if not isinstance(node, str) or not node.strip():
        _fail(path, f"{where}.pytest_node must be a non-empty node id")
    m = _NODE_RE.match(node)
    if not m:
        _fail(path, f"{where}.pytest_node must be a relative path.py::node id")
    source = (root / m.group("path")).resolve()
    try:
        source.relative_to(root.resolve())
    except ValueError:
        _fail(path, f"{where}.pytest_node escapes repository root")
    if not source.is_file():
        _fail(path, f"{where}.pytest_node source does not exist: {m.group('path')}")
    if "::" not in node[m.end("path") - len(m.group("path")):]:
        _fail(path, f"{where}.pytest_node has no test selector")


def _validate_spec_header(
    spec: dict[str, Any], source: Path,
) -> tuple[str, str, list[dict[str, Any]]]:
    _require_keys(
        spec,
        {"schema_version", "id", "title", "description", "feature", "language", "cases", "metadata", "_source_path"},
        {"schema_version", "id", "title", "cases"},
        source,
        "specification",
    )
    if spec["schema_version"] != SPEC_SCHEMA:
        _fail(source, f"schema_version must be {SPEC_SCHEMA!r}")
    if not isinstance(spec["id"], str) or not re.match(r"^[a-z0-9][a-z0-9_-]*$", spec["id"]):
        _fail(source, "id must match [a-z0-9][a-z0-9_-]*")
    if not isinstance(spec["title"], str) or not spec["title"].strip():
        _fail(source, "title must be non-empty")
    feature = spec.get("feature") or f"{spec['id']}.feature"
    if not isinstance(feature, str) or Path(feature).name != feature or not feature.endswith(".feature"):
        _fail(source, "feature must be a basename ending in .feature")
    language = spec.get("language", "en")
    if language != "en":
        _fail(source, "only language='en' is supported by the generated feature slice")
    cases = spec["cases"]
    if not isinstance(cases, list) or not cases:
        _fail(source, "cases must be a non-empty list")
    return feature, language, cases


def _validate_case_identity(
    case: dict[str, Any], root: Path, source: Path, where: str, seen_ids: set[str],
) -> tuple[str, str]:
    cid = case["id"]
    if not isinstance(cid, str) or not re.match(r"^[a-z0-9][a-z0-9_-]*$", cid):
        _fail(source, f"{where}.id has invalid format")
    if cid in seen_ids:
        _fail(source, f"duplicate case id: {cid}")
    seen_ids.add(cid)
    if case["contract"] not in KNOWN_CONTRACTS:
        _fail(source, f"{where}.contract is unknown: {case['contract']!r}")
    if not isinstance(case["name"], str) or not case["name"].strip():
        _fail(source, f"{where}.name must be non-empty")
    _validate_node(root, case["pytest_node"], source, where)
    expected = case.get("expected", "pass")
    if expected != "pass":
        _fail(source, f"{where}.expected must be 'pass' for executable contract cases")
    return cid, expected


def _validate_case_tags(
    case: dict[str, Any], source: Path, where: str,
) -> list[str]:
    tags = case.get("tags", [])
    if not isinstance(tags, list) or not all(
        isinstance(tag, str) and _TAG_RE.match(tag) for tag in tags
    ):
        _fail(
            source,
            f"{where}.tags must contain only Gherkin tags such as @future_isolation",
        )
    if not any(tag == f"@{case['contract']}" for tag in tags):
        _fail(source, f"{where}.tags must include @{case['contract']}")
    return tags


def _validate_step(
    step: object, source: Path, where: str,
) -> tuple[dict[str, str], str]:
    if not isinstance(step, dict):
        _fail(source, f"{where} must be an object")
    _require_keys(
        step, {"keyword", "binding", "text"}, {"keyword", "binding", "text"},
        source, where,
    )
    keyword, binding, text = step["keyword"], step["binding"], step["text"]
    if keyword not in {"Given", "When", "Then", "And", "But"}:
        _fail(source, f"{where}.keyword is not a Gherkin keyword")
    if binding not in STEP_BINDINGS:
        _fail(source, f"{where}.binding is unknown/unbound: {binding!r}")
    expected_keyword = STEP_BINDINGS[binding]["keyword"]
    expected_text = STEP_BINDINGS[binding]["text"]
    if text != expected_text:
        _fail(
            source,
            f"{where}.text does not match binding {binding!r}; natural language is not inferred",
        )
    if keyword not in {expected_keyword, "And", "But"}:
        _fail(source, f"{where}.keyword does not match binding {binding!r}")
    return {"keyword": keyword, "binding": binding, "text": text}, expected_keyword


def _validate_case_steps(
    case: dict[str, Any], source: Path, where: str,
) -> list[dict[str, str]]:
    steps = case["steps"]
    if not isinstance(steps, list) or not steps:
        _fail(source, f"{where}.steps must be a non-empty list")
    normalized = []
    phases = set()
    for index, step in enumerate(steps):
        value, canonical_phase = _validate_step(
            step, source, f"{where}.steps[{index}]"
        )
        normalized.append(value)
        phases.add(canonical_phase)
    if "When" not in phases or "Then" not in phases:
        _fail(source, f"{where}.steps must include bound When and Then steps")
    return normalized


def _normalize_case(
    case_value: object,
    index: int,
    root: Path,
    source: Path,
    seen_ids: set[str],
) -> dict[str, Any]:
    where = f"case[{index}]"
    if not isinstance(case_value, dict):
        _fail(source, f"{where} must be an object")
    case = case_value
    _require_keys(
        case,
        {"id", "name", "description", "contract", "pytest_node", "tags", "steps", "expected", "metadata"},
        {"id", "name", "contract", "pytest_node", "steps"},
        source,
        where,
    )
    cid, expected = _validate_case_identity(case, root, source, where, seen_ids)
    tags = _validate_case_tags(case, source, where)
    steps = _validate_case_steps(case, source, where)
    return {
        "id": cid,
        "name": case["name"],
        "description": case.get("description", ""),
        "contract": case["contract"],
        "pytest_node": case["pytest_node"],
        "tags": list(dict.fromkeys(tags)),
        "steps": steps,
        "expected": expected,
        "metadata": case.get("metadata", {}),
    }


def validate_spec(spec: dict[str, Any], root: Path) -> dict[str, Any]:
    """Validate and normalize one loaded specification."""
    source = Path(spec.get("_source_path", "<spec>"))
    feature, language, cases = _validate_spec_header(spec, source)
    seen_ids: set[str] = set()
    normalized_cases = [
        _normalize_case(case, index, root, source, seen_ids)
        for index, case in enumerate(cases)
    ]

    normalized = {
        "schema_version": SPEC_SCHEMA,
        "id": spec["id"],
        "title": spec["title"],
        "description": spec.get("description", ""),
        "feature": feature,
        "language": language,
        "cases": normalized_cases,
        "metadata": spec.get("metadata", {}),
        "_source_path": str(source),
    }
    return normalized


def _feature_text(spec: dict[str, Any]) -> str:
    lines = [f"# language: {spec['language']}", f"Feature: {spec['title']}"]
    if spec.get("description"):
        lines.extend(f"  {line}" for line in str(spec["description"]).splitlines())
    for case in spec["cases"]:
        lines.append("")
        tags = " ".join(case["tags"])
        if tags:
            lines.append(f"  {tags}")
        lines.append(f"  Scenario: {case['id']} {case['name']}")
        for step in case["steps"]:
            text = step["text"].format(pytest_node=case["pytest_node"])
            lines.append(f"    {step['keyword']} {text}")
    return "\n".join(lines) + "\n"


def _feature_ast_cases(document: dict[str, Any]) -> list[dict[str, Any]]:
    feature = document.get("feature") or {}
    children = feature.get("children") or []
    return [c["scenario"] for c in children if isinstance(c, dict) and "scenario" in c]


def _validate_feature_matches(feature_text: str, spec: dict[str, Any]) -> str:
    document, parser_name = parse_feature(feature_text)
    scenarios = _feature_ast_cases(document)
    if len(scenarios) != len(spec["cases"]):
        raise SpecificationError(
            f"feature {spec['feature']} scenario count {len(scenarios)} != spec count {len(spec['cases'])}"
        )
    for expected, actual in zip(spec["cases"], scenarios):
        if actual.get("name") != f"{expected['id']} {expected['name']}":
            raise SpecificationError(f"feature scenario name mismatch for case {expected['id']}")
        actual_steps = actual.get("steps") or []
        if len(actual_steps) != len(expected["steps"]):
            raise SpecificationError(f"feature step count mismatch for case {expected['id']}")
        for s_expected, s_actual in zip(expected["steps"], actual_steps):
            actual_keyword = str(s_actual.get("keyword", "")).strip()
            actual_text = s_actual.get("text", "")
            expected_text = s_expected["text"].format(pytest_node=expected["pytest_node"])
            if actual_keyword != s_expected["keyword"] or actual_text != expected_text:
                raise SpecificationError(f"feature contains an unbound or altered step in case {expected['id']}")
            if actual_keyword not in {"And", "But"}:
                canonical = STEP_BINDINGS[s_expected["binding"]]
                if actual_keyword != canonical["keyword"]:
                    raise SpecificationError(f"feature contains unknown/unbound step: {actual_keyword} {actual_text}")
    return parser_name


def _case_record(spec: dict[str, Any], case: dict[str, Any], feature_path: Path, source_hash: str) -> dict[str, Any]:
    return {
        "id": case["id"],
        "contract": case["contract"],
        "feature": str(feature_path),
        "scenario": f"{case['id']} {case['name']}",
        "pytest_node": case["pytest_node"],
        "tags": case["tags"],
        "steps": [
            {**step, "bound": True, "binding_id": step["binding"]}
            for step in case["steps"]
        ],
        "expected": case["expected"],
        "source_sha256": source_hash,
        "execution_kind": "pytest_node_adapter",
        "status": "NOT_RUN",
    }


def _bdd_module_text(feature_paths: list[Path]) -> str:
    scenario_calls = "\n".join(f'scenarios("{p.as_posix()}")' for p in feature_paths)
    return f'''"""Generated pytest-bdd bindings for compiled quality features.

Do not edit this file by hand.  Edit ``quality/specs`` and run the compiler.
Each scenario executes one explicit existing pytest node.  This is a narrow
contract adapter, not a claim that arbitrary prose was converted to tests.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when


ROOT = Path(os.environ.get("QUALITY_REPO_ROOT", Path(__file__).resolve().parents[2])).resolve()
{scenario_calls}


@pytest.fixture
def behavior_context():
    return {{}}


@given(parsers.parse('the pytest node "{{node}}" is declared'))
def declared_node(node, behavior_context):
    source = node.split("::", 1)[0]
    path = (ROOT / source).resolve()
    assert "::" in node, "a bound node must include a pytest selector"
    assert path.is_relative_to(ROOT), "bound test path escapes the repository"
    assert path.is_file(), f"bound test source does not exist: {{source}}"
    behavior_context["node"] = node


@when("the pytest node is executed")
def execute_node(behavior_context):
    node = behavior_context.get("node")
    assert node, "Given step did not bind a pytest node"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", node, "-q", "-rA"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        env={{**os.environ, "PYTHONUTF8": "1"}},
        timeout=120,
    )
    behavior_context["result"] = proc


@then("the pytest node passes without skips")
def node_passes(behavior_context):
    proc = behavior_context.get("result")
    assert proc is not None, "When step did not execute pytest"
    evidence = (proc.stdout or "") + "\\n" + (proc.stderr or "")
    assert proc.returncode == 0, evidence
    assert re.search(r"\\b1 passed\\b", evidence), evidence
    assert not re.search(r"\\b[1-9]\\d* skipped\\b", evidence), evidence
'''


def _domain_contract(source: Path, case_id: str, tags: list[Any]) -> str:
    if "@domain" not in tags:
        raise SpecificationError(f"{source}: domain scenario {case_id} is missing @domain")
    contracts = [
        tag[1:] for tag in tags
        if isinstance(tag, str) and tag[1:] in KNOWN_CONTRACTS
    ]
    if len(contracts) != 1:
        raise SpecificationError(
            f"{source}: domain scenario {case_id} must have exactly one known contract tag"
        )
    return contracts[0]


def _bind_domain_steps(
    source: Path, case_id: str, scenario: dict[str, Any],
) -> list[dict[str, Any]]:
    bound_steps = []
    for step in scenario.get("steps") or []:
        keyword = str(step.get("keyword") or "").strip()
        step_text = str(step.get("text") or "")
        binding = DOMAIN_STEP_BINDINGS.get(step_text)
        if binding is None:
            raise SpecificationError(
                f"{source}: unknown/unbound domain step in {case_id}: {keyword} {step_text}"
            )
        bound_steps.append({
            "keyword": keyword,
            "text": step_text,
            "binding": binding,
            "binding_id": binding,
            "bound": True,
        })
    if not bound_steps:
        raise SpecificationError(f"{source}: domain scenario {case_id} has no steps")
    return bound_steps


def _domain_case(
    root: Path,
    source: Path,
    copied: Path,
    source_hash: str,
    scenario: dict[str, Any],
) -> dict[str, Any]:
    name = str(scenario.get("name") or "")
    case_id = name.split(" ", 1)[0]
    if not re.match(r"^domain_[a-z0-9_]+$", case_id):
        raise SpecificationError(
            f"{source}: domain scenario name must start with domain_<id>: {name!r}"
        )
    tags = [tag.get("name") for tag in scenario.get("tags") or []]
    contract = _domain_contract(source, case_id, tags)
    bound_steps = _bind_domain_steps(source, case_id, scenario)
    return {
        "id": case_id,
        "contract": contract,
        "feature": _portable_path(copied, root),
        "scenario": name,
        "pytest_node": DOMAIN_TEST_MODULE,
        "tags": tags,
        "steps": bound_steps,
        "expected": "pass",
        "source_sha256": source_hash,
        "execution_kind": "domain_pytest_bdd",
        "status": "NOT_RUN",
    }


def _compile_domain_file(
    root: Path, source: Path, feature_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    text = source.read_text(encoding="utf-8")
    document, parser_name = parse_feature(text)
    scenarios = _feature_ast_cases(document)
    if not scenarios:
        raise SpecificationError(f"{source}: domain feature contains no scenarios")
    copied = feature_dir / source.name
    copied.write_text(text, encoding="utf-8")
    source_hash = _sha256_file(source)
    cases = [
        _domain_case(root, source, copied, source_hash, scenario)
        for scenario in scenarios
    ]
    detail = {
        "id": source.stem,
        "path": _portable_path(copied, root),
        "source": _portable_path(source, root),
        "source_sha256": source_hash,
        "parser": parser_name,
        "scenario_count": len(scenarios),
        "execution_kind": "domain_pytest_bdd",
        "human_authored": True,
    }
    return cases, detail


def _compile_domain_features(
    root: Path,
    spec_dir: Path,
    feature_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate human-authored domain Gherkin against explicit step bindings."""
    source_paths = sorted(spec_dir.glob("*.feature"))
    if source_paths and not (root / DOMAIN_TEST_MODULE).is_file():
        raise SpecificationError(f"domain step module does not exist: {DOMAIN_TEST_MODULE}")
    cases: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []
    for source in source_paths:
        source_cases, detail = _compile_domain_file(root, source, feature_dir)
        cases.extend(source_cases)
        details.append(detail)
    return cases, details


def _manifest_base(root: Path, command: str) -> dict[str, Any]:
    return {
        "schema_version": MANIFEST_SCHEMA,
        "kind": MANIFEST_KIND,
        # Null is deliberate: the compile result is reproducible. Runtime
        # timestamps belong in the retained log directory, not the contract.
        "generated_at": None,
        "git_sha": _git_sha(root),
        "command": command,
        "status": "NOT_RUN",
        "counts": {
            "specifications": 0,
            "features": 0,
            "scenarios": 0,
            "steps": 0,
            "bound_steps": 0,
            "passed": 0,
            "failed": 0,
            "skipped": 0,
            "errors": 0,
        },
        "cases": [],
        "results": [],
        "features_detail": [],
        "errors": [],
        "limitations": [],
    }


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _validated_specs(
    root: Path, spec_dir: Path,
) -> tuple[list[dict[str, Any]], set[str]]:
    specs = []
    all_case_ids: set[str] = set()
    for path in discover_specs(spec_dir):
        spec = validate_spec(load_spec_file(path), root)
        duplicate = all_case_ids.intersection(case["id"] for case in spec["cases"])
        if duplicate:
            raise SpecificationError(
                f"duplicate case id across specs: {sorted(duplicate)}"
            )
        all_case_ids.update(case["id"] for case in spec["cases"])
        specs.append(spec)
    return specs, all_case_ids


def _compile_adapter_feature(
    root: Path,
    spec: dict[str, Any],
    feature_dir: Path,
    qa_dir: Path,
    manifest: dict[str, Any],
    allow_no_parser: bool,
) -> None:
    feature_path = feature_dir / spec["feature"]
    feature_text = _feature_text(spec)
    parser_name = "unvalidated"
    try:
        parser_name = _validate_feature_matches(feature_text, spec)
    except GherkinUnavailable:
        if not allow_no_parser:
            raise
        manifest["limitations"].append(
            "gherkin-official unavailable; feature text was emitted but not parser-validated"
        )
    feature_path.write_text(feature_text, encoding="utf-8")
    source_path = Path(spec["_source_path"])
    source_hash = _sha256_file(source_path)
    case_records = [
        _case_record(
            spec, case, Path(_portable_path(feature_path, root)), source_hash
        )
        for case in spec["cases"]
    ]
    source_name = (
        str(source_path.relative_to(root)) if source_path.is_relative_to(root)
        else spec["_source_path"]
    )
    feature_detail = {
        "id": spec["id"],
        "path": _portable_path(feature_path, root),
        "source": source_name,
        "source_sha256": source_hash,
        "parser": parser_name,
        "scenario_count": len(case_records),
    }
    manifest["features_detail"].append(feature_detail)
    manifest["cases"].extend(case_records)
    _write_json(qa_dir / f"{Path(spec['feature']).stem}.json", {
        "schema_version": MANIFEST_SCHEMA,
        "kind": MANIFEST_KIND,
        "feature": feature_detail,
        "cases": case_records,
        "status": "PASS",
    })


def _add_domain_features(
    root: Path,
    spec_dir: Path,
    feature_dir: Path,
    all_case_ids: set[str],
    manifest: dict[str, Any],
) -> list[dict[str, Any]]:
    domain_cases, domain_details = _compile_domain_features(root, spec_dir, feature_dir)
    duplicate = all_case_ids.intersection(case["id"] for case in domain_cases)
    if duplicate:
        raise SpecificationError(f"duplicate domain case id: {sorted(duplicate)}")
    manifest["cases"].extend(domain_cases)
    manifest["features_detail"].extend(domain_details)
    return domain_details


def _write_bdd_binding(
    root: Path, qa_dir: Path, specs: list[dict[str, Any]], manifest: dict[str, Any],
) -> None:
    bdd_module = qa_dir / "test_behavior_contracts_bdd.py"
    relative_features = [Path("../features") / spec["feature"] for spec in specs]
    bdd_module.write_text(_bdd_module_text(relative_features), encoding="utf-8")
    manifest["bdd_binding"] = {
        "framework": "pytest-bdd",
        "path": _portable_path(bdd_module, root),
        "domain_path": DOMAIN_TEST_MODULE,
        "generated": True,
        "execution_model": {
            "pytest_node_adapter": "one explicit existing pytest node per generated adapter scenario",
            "domain_pytest_bdd": "human-authored Gherkin executes direct domain step definitions",
        },
        "limitation": "Adapter scenarios do not infer executable meaning from prose; domain scenarios use explicit domain steps.",
    }


def _finalize_compile_counts(
    manifest: dict[str, Any], specs: list[dict[str, Any]], domain_details: list[dict[str, Any]],
) -> None:
    feature_count = len(specs) + len(domain_details)
    manifest["counts"]["specifications"] = feature_count
    manifest["counts"]["features"] = feature_count
    manifest["counts"]["scenarios"] = len(manifest["cases"])
    manifest["counts"]["steps"] = sum(
        len(case["steps"]) for case in manifest["cases"]
    )
    manifest["counts"]["bound_steps"] = manifest["counts"]["steps"]
    manifest["status"] = "PASS"


def compile_specs(
    root: Path,
    spec_dir: Path | None = None,
    feature_dir: Path | None = None,
    qa_dir: Path | None = None,
    output: Path | None = None,
    allow_no_parser: bool = False,
    command: str = "",
) -> dict[str, Any]:
    root = root.resolve()
    spec_dir = (spec_dir or root / "quality/specs").resolve()
    feature_dir = (feature_dir or root / DEFAULT_FEATURE_DIR).resolve()
    qa_dir = (qa_dir or root / DEFAULT_QA_DIR).resolve()
    manifest = _manifest_base(root, command or "compile")
    try:
        specs, all_case_ids = _validated_specs(root, spec_dir)
        feature_dir.mkdir(parents=True, exist_ok=True)
        qa_dir.mkdir(parents=True, exist_ok=True)
        for spec in specs:
            _compile_adapter_feature(
                root, spec, feature_dir, qa_dir, manifest, allow_no_parser
            )
        domain_details = _add_domain_features(
            root, spec_dir, feature_dir, all_case_ids, manifest
        )
        _write_bdd_binding(root, qa_dir, specs, manifest)
        _finalize_compile_counts(manifest, specs, domain_details)
    except SpecificationError as exc:
        manifest["status"] = "DEGRADED" if allow_no_parser and isinstance(exc, GherkinUnavailable) else "FAIL"
        manifest["errors"].append({"type": type(exc).__name__, "message": str(exc)})
    if output is not None:
        output = output.resolve()
        target = output / "specification-manifest.json" if output.suffix.lower() != ".json" else output
        _write_json(target, manifest)
    return manifest


def _runtime_log_dir(root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = root / "artifacts/quality/specification-runs"
    candidate = base / f"run-{stamp}"
    index = 1
    while candidate.exists():
        candidate = base / f"run-{stamp}-{index:02d}"
        index += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate


def _decode_stream(value: str | bytes | None) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value or ""


def _case_binding(case: dict[str, Any], manifest: dict[str, Any]) -> str:
    if case.get("execution_kind") == "domain_pytest_bdd":
        return manifest["bdd_binding"]["domain_path"]
    return manifest["bdd_binding"]["path"]


def _run_bound_case(
    case: dict[str, Any],
    manifest: dict[str, Any],
    root: Path,
    log_dir: Path,
    timeout_s: float,
) -> dict[str, Any] | None:
    started = time.perf_counter()
    binding = _case_binding(case, manifest)
    argv = [
        sys.executable, "-m", "pytest", binding, "-q", "-rA", "-k", case["id"]
    ]
    status = "ERROR"
    stdout = stderr = ""
    error_message = None
    try:
        proc = subprocess.run(
            argv,
            cwd=root,
            text=False,
            capture_output=True,
            timeout=timeout_s,
            env={**os.environ, "PYTHONUTF8": "1", "QUALITY_REPO_ROOT": str(root)},
            check=False,
        )
        stdout = _decode_stream(proc.stdout)
        stderr = _decode_stream(proc.stderr)
        if proc.returncode == 0:
            status = "PASS"
        elif proc.returncode == 5:
            status = "SKIPPED"
        else:
            status = "FAIL"
            error_message = f"pytest exited with code {proc.returncode}"
    except subprocess.TimeoutExpired as exc:
        error_message = f"pytest timeout after {timeout_s}s"
        stdout = _decode_stream(exc.stdout)
        stderr = _decode_stream(exc.stderr)
    except OSError as exc:
        error_message = f"could not execute pytest: {exc}"

    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", case["id"])
    out_path = log_dir / f"{stem}.stdout.log"
    err_path = log_dir / f"{stem}.stderr.log"
    out_path.write_text(stdout, encoding="utf-8", errors="replace")
    err_path.write_text(stderr, encoding="utf-8", errors="replace")
    case.update({
        "status": status,
        "duration_s": round(time.perf_counter() - started, 6),
        "command": shlex.join(argv),
        "stdout_log": str(out_path.relative_to(root)),
        "stderr_log": str(err_path.relative_to(root)),
    })
    if not error_message:
        return None
    case["error"] = error_message
    return {"case_id": case["id"], "type": status.lower(), "message": error_message}


def _finalize_bound_results(manifest: dict[str, Any]) -> None:
    counts = manifest["counts"]
    counts["passed"] = sum(case["status"] == "PASS" for case in manifest["cases"])
    counts["failed"] = sum(case["status"] == "FAIL" for case in manifest["cases"])
    counts["skipped"] = sum(case["status"] == "SKIPPED" for case in manifest["cases"])
    counts["errors"] = sum(case["status"] == "ERROR" for case in manifest["cases"])
    if counts["failed"] or counts["errors"]:
        manifest["status"] = "FAIL"
    elif counts["passed"] == counts["scenarios"]:
        manifest["status"] = "PASS"
    else:
        manifest["status"] = "DEGRADED"


def run_bound_tests(manifest: dict[str, Any], root: Path, timeout_s: float = 120.0) -> dict[str, Any]:
    """Run each scenario through its generated pytest-bdd binding."""
    if manifest.get("status") != "PASS":
        manifest["status"] = "NOT_RUN"
        manifest["errors"].append({"type": "compile_failed", "message": "bound tests were not run"})
        return manifest
    log_dir = _runtime_log_dir(root)
    errors: list[dict[str, Any]] = list(manifest.get("errors") or [])
    for case in manifest["cases"]:
        error = _run_bound_case(case, manifest, root, log_dir, timeout_s)
        if error:
            errors.append(error)
    manifest["errors"] = errors
    manifest["results"] = manifest["cases"]
    manifest["runtime_log_dir"] = str(log_dir.relative_to(root))
    _finalize_bound_results(manifest)
    return manifest


def _resolve_arg_path(root: Path, value: str | None, default: Path) -> Path:
    path = Path(value) if value else root / default
    return path if path.is_absolute() else root / path


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Strict quality spec -> Gherkin -> pytest compiler")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("validate", "compile", "run"):
        p = sub.add_parser(name, help=f"{name} quality specifications")
        p.add_argument("--root", default=".")
        p.add_argument("--specs", default="quality/specs")
        p.add_argument("--features", default="quality/features")
        p.add_argument("--qa", default="quality/qa")
        p.add_argument("--output", default=str(DEFAULT_OUTPUT))
        p.add_argument("--timeout", type=float, default=120.0)
        p.add_argument("--allow-no-parser", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    root = Path(args.root).resolve()
    command = " ".join(sys.argv if argv is None else ["python", "-m", "tools.quality.specifications", *argv])
    manifest = compile_specs(
        root,
        spec_dir=_resolve_arg_path(root, args.specs, Path("quality/specs")),
        feature_dir=_resolve_arg_path(root, args.features, DEFAULT_FEATURE_DIR),
        qa_dir=_resolve_arg_path(root, args.qa, DEFAULT_QA_DIR),
        output=_resolve_arg_path(root, args.output, DEFAULT_OUTPUT),
        allow_no_parser=args.allow_no_parser,
        command=command,
    )
    if args.command == "run":
        manifest = run_bound_tests(manifest, root, timeout_s=args.timeout)
        output = _resolve_arg_path(root, args.output, DEFAULT_OUTPUT)
        _write_json(output / "specification-manifest.json" if output.suffix.lower() != ".json" else output, manifest)
    print(json.dumps({"status": manifest["status"], "counts": manifest["counts"], "errors": manifest["errors"]}, ensure_ascii=False, sort_keys=True))
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
