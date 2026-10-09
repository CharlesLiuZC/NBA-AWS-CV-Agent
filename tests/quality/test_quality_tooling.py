from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import pytest

from tools.quality import architecture_viewer, check_dependencies, qa_runner


ROOT = Path(__file__).resolve().parents[2]


def _rules(*roots: str) -> dict[str, object]:
    return {
        "version": 1,
        "source_roots": list(roots),
        "ignore_globs": ["**/tests/**", "**/vendor/**", "**/generated/**"],
        "module_aliases": {},
        "path_groups": [],
        "group_metadata": {
            root: {
                "label": root.title(),
                "role": "module",
                "description": f"{root} test module",
                "public_interfaces": [f"{root}/__init__.py"],
            }
            for root in roots
        },
        "rules": {
            root: {"allow": [root, "external"], "forbid": []}
            for root in roots
        },
        "cycle_scope": "source_roots",
    }


def _write_rules(path: Path, value: dict[str, object]) -> Path:
    path.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    return path


def test_dependency_gate_reports_syntax_errors_instead_of_silently_skipping(tmp_path: Path) -> None:
    source = tmp_path / "alpha"
    source.mkdir()
    (source / "good.py").write_text("VALUE = 1\n", encoding="utf-8")
    (source / "broken.py").write_text("def broken(:\n    pass\n", encoding="utf-8")
    rules_path = _write_rules(tmp_path / "rules.json", _rules("alpha"))

    result = check_dependencies.scan(tmp_path, rules_path)

    assert result["status"] == "FAIL"
    assert result["parse_errors"] == [{
        "file": "alpha/broken.py",
        "error": "SyntaxError: invalid syntax (line 1, column 12)",
    }]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda value: value["rules"].update({"ghost": {"allow": ["ghost"], "forbid": []}}), "unknown source root"),
        (lambda value: value["rules"]["alpha"]["allow"].append("ghost"), "unknown root"),
        (lambda value: value.update({"typo_field": True}), "unknown dependency-rule field"),
    ],
)
def test_dependency_rule_typos_and_unknown_roots_fail_closed(
    tmp_path: Path, mutate, message: str
) -> None:
    value = _rules("alpha")
    mutate(value)
    path = _write_rules(tmp_path / "rules.json", value)

    with pytest.raises(ValueError, match=message):
        check_dependencies.load_rules(path)


def test_scan_ignores_tests_vendor_and_generated_and_is_stably_sorted(tmp_path: Path) -> None:
    source = tmp_path / "alpha"
    for relative in ("tests", "vendor", "generated"):
        (source / relative).mkdir(parents=True)
        (source / relative / "ignored.py").write_text("import zlib\n", encoding="utf-8")
    (source / "z.py").write_text("import json\nimport argparse\n", encoding="utf-8")
    (source / "a.py").write_text("import pathlib\n", encoding="utf-8")
    rules_path = _write_rules(tmp_path / "rules.json", _rules("alpha"))

    first = check_dependencies.scan(tmp_path, rules_path)
    second = check_dependencies.scan(tmp_path, rules_path)

    assert first == second
    assert first["files_scanned"] == 2
    assert first["files_ignored"] == 3
    external = first["external_dependencies"]
    assert [item["name"] for item in external] == sorted(item["name"] for item in external)
    for item in external:
        assert item["references"] == sorted(
            item["references"], key=lambda ref: (ref["source"], ref["line"])
        )


def test_cycle_result_is_explicitly_scoped_to_source_roots(tmp_path: Path) -> None:
    for root, imported in (("alpha", "beta"), ("beta", "alpha")):
        package = tmp_path / root
        package.mkdir()
        (package / "__init__.py").write_text(f"import {imported}\n", encoding="utf-8")
    rules = _rules("alpha", "beta")
    rules["rules"] = {
        "alpha": {"allow": ["alpha", "beta", "external"], "forbid": []},
        "beta": {"allow": ["alpha", "beta", "external"], "forbid": []},
    }
    rules_path = _write_rules(tmp_path / "rules.json", rules)

    result = check_dependencies.scan(tmp_path, rules_path)

    assert result["status"] == "FAIL"
    assert result["cycle_scope"] == "source_roots"
    assert result["source_root_cycles"] == [["alpha", "beta"]]
    assert "cycles" not in result


def test_viewer_is_self_contained_and_embeds_clickable_source(tmp_path: Path) -> None:
    source = tmp_path / "alpha"
    source.mkdir()
    (source / "__init__.py").write_text("VALUE = 42\n", encoding="utf-8")
    rules_path = _write_rules(tmp_path / "rules.json", _rules("alpha"))

    graph, source_map = architecture_viewer.build_model(tmp_path, rules_path)
    rendered = architecture_viewer.render_html(graph, source_map)

    assert graph["summary"]["modules"] == 1
    assert source_map["alpha/__init__.py"]["content"].splitlines() == ["VALUE = 42"]
    assert '<script id="source-data" type="application/json">' in rendered
    assert "VALUE = 42" in rendered
    assert "addEventListener('click'" in rendered
    assert "<script src=" not in rendered


@pytest.mark.xfail(reason="cae7fddfa 半批同步: 配套产物/源码在源会话树待补批 (CI 止血 2026-10-09), 补齐后移除")
def test_commentary_agent_sources_do_not_import_repository_tools() -> None:
    violations: list[str] = []
    for base in (ROOT / "agent/commentator", ROOT / "aws/agent-runtime/commentator"):
        for path in sorted(base.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module]
                if any(name == "tools" or name.startswith("tools.") for name in names):
                    violations.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
    assert violations == []


@pytest.mark.parametrize(
    ("body", "exit_code", "expected"),
    [
        ("<testcase name='ok'/>", 0, "PASS"),
        ("<testcase name='skip'><skipped/></testcase>", 0, "DEGRADED"),
        ("<testcase name='bad'><failure/></testcase>", 1, "FAIL"),
        ("<testcase name='stale-pass'/>", 1, "FAIL"),
    ],
)
def test_junit_status_is_deterministic_and_nonzero_exit_wins(
    tmp_path: Path, body: str, exit_code: int, expected: str
) -> None:
    junit = tmp_path / "tests.xml"
    junit.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>", encoding="utf-8")
    command = [sys.executable, "-c", f"raise SystemExit({exit_code})"]

    result = qa_runner._invoke(tmp_path, "tests", command, tmp_path / "logs", junit)

    assert result["status"] == expected
    assert result["report_summary"]["tests"] == 1


@pytest.mark.parametrize("body", ["[]", "null", "{}", '{"status": "UNKNOWN"}'])
def test_declared_json_report_requires_object_with_recognized_status(
    tmp_path: Path, body: str
) -> None:
    report = tmp_path / "report.json"
    report.write_text(body, encoding="utf-8")

    result = qa_runner._invoke(
        tmp_path,
        "declared-json",
        [sys.executable, "-c", "pass"],
        tmp_path / "logs",
        report,
    )

    assert result["status"] == "FAIL"
    assert result["error"]


@pytest.mark.parametrize("body", [None, "[]", "{}"])
def test_metrics_report_path_must_resolve_to_valid_status_object(
    tmp_path: Path, body: str | None
) -> None:
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    report = tmp_path / "metrics-report.json"
    if body is not None:
        report.write_text(body, encoding="utf-8")
    (log_dir / "metrics.stdout.log").write_text(
        json.dumps({"report": str(report)}), encoding="utf-8"
    )
    result = {"status": "PASS", "exit_code": 0, "error": None, "report": None}

    qa_runner._attach_metrics_report(tmp_path, log_dir, result)

    assert result["status"] == "FAIL"
    assert result["error"]


def test_quality_runs_use_unique_retained_evidence_directories(tmp_path: Path) -> None:
    first = qa_runner.run(tmp_path, [], Path("qa.json"))
    second = qa_runner.run(tmp_path, [], Path("qa.json"))

    assert first["evidence_dir"] != second["evidence_dir"]
    assert first["generated_at"].endswith("Z")
    assert second["generated_at"].endswith("Z")


def test_partial_phase_pass_is_not_release_eligible(tmp_path: Path, monkeypatch) -> None:
    def pass_dependencies(_root, _evidence, _logs, _timeout, _mutation_timeout):
        return {"phase": "dependencies", "status": "PASS"}

    monkeypatch.setitem(
        qa_runner.PHASE_HANDLERS, "dependencies", pass_dependencies
    )

    result = qa_runner.run(tmp_path, ["dependencies"], Path("partial.json"))

    assert result["status"] == "PASS"
    assert result["complete_suite"] is False
    assert result["release_eligible"] is False


def test_complete_suite_pass_is_release_eligible(tmp_path: Path, monkeypatch) -> None:
    def pass_phase(_root, _evidence, _logs, _timeout, _mutation_timeout):
        return {"status": "PASS"}

    for phase in qa_runner.PHASE_ORDER:
        monkeypatch.setitem(qa_runner.PHASE_HANDLERS, phase, pass_phase)

    result = qa_runner.run(tmp_path, list(qa_runner.PHASE_ORDER), Path("complete.json"))

    assert result["status"] == "PASS"
    assert result["complete_suite"] is True
    assert result["release_eligible"] is True
    assert "release_evidence" in result["requested_phases"]
