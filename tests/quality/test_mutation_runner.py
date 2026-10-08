from __future__ import annotations

import json
from pathlib import Path

from tools.quality import mutation


ROOT = Path(__file__).resolve().parents[2]
TARGETS = ROOT / "quality/mutation_targets.json"


def test_mutation_campaign_kills_declared_boundary_mutants_with_source_integrity(tmp_path):
    report = mutation.run_mutation_campaign(
        ROOT,
        TARGETS,
        output=tmp_path / "report.json",
        run_root=tmp_path / "runs",
        max_targets=1,
        timeout_s=60,
        command="test mutation",
    )
    assert report["status"] == "PASS"
    assert report["run_metadata"]["source_integrity"] is True
    assert report["counts"]["mutants"] > 0
    assert report["counts"]["killed"] > 0
    assert report["counts"]["survived"] == 0
    assert set(r["status"] for r in report["results"]) <= {
        "KILLED", "SURVIVED", "INVALID", "TIMEOUT", "ERROR", "NOT_COVERED"
    }
    saved = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert saved["schema_version"] == "mutation-report/v1"
    for result in report["results"]:
        assert (ROOT / result["artifact_dir"]).is_dir()
        assert result["source_sha256_before"] == result["source_sha256_after"]


def test_survived_mutant_is_reported_as_campaign_failure(tmp_path):
    synthetic = tmp_path / "synthetic_repo"
    (synthetic / "src").mkdir(parents=True)
    (synthetic / "tests").mkdir()
    (synthetic / "src/calc.py").write_text(
        "def is_positive(value):\n    return value > 0\n", encoding="utf-8"
    )
    (synthetic / "tests/test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "from calc import is_positive\n\n"
        "def test_positive_sample():\n    assert is_positive(1)\n",
        encoding="utf-8",
    )
    manifest = synthetic / "targets.json"
    manifest.write_text(json.dumps({
        "schema_version": "mutation-targets/v1",
        "scope": "synthetic survivor classification",
        "targets": [{
            "id": "weak_positive_boundary",
            "path": "src/calc.py",
            "tests": ["tests/test_calc.py::test_positive_sample"],
            "functions": ["is_positive"],
            "line_ranges": [[2, 2]],
            "operators": ["comparison_boundary"],
        }],
    }), encoding="utf-8")
    report = mutation.run_mutation_campaign(
        synthetic,
        manifest,
        output=tmp_path / "survivor-report.json",
        run_root=tmp_path / "survivor-runs",
        timeout_s=30,
    )
    assert report["status"] == "FAIL"
    assert report["counts"]["survived"] == 1
    assert report["counts"]["killed"] == 0
    assert report["results"][0]["status"] == "SURVIVED"
    assert any(error["type"] == "SURVIVED_MUTANTS" for error in report["errors"])


def test_bad_harness_aborts_before_mutants_and_never_fakes_kill(tmp_path):
    bad = tmp_path / "bad_targets.json"
    bad.write_text(json.dumps({
        "schema_version": "mutation-targets/v1",
        "scope": "intentional harness check",
        "targets": [{
            "id": "empty_scope",
            "path": "world_model/state_builder.py",
            "tests": ["tests/test_state_builder_asof.py::test_future_event_not_mounted"],
            "functions": ["does_not_exist"],
            "line_ranges": [[1, 2]],
            "operators": ["comparison_boundary"],
        }],
    }), encoding="utf-8")
    report = mutation.run_mutation_campaign(
        ROOT,
        bad,
        output=tmp_path / "bad-report.json",
        run_root=tmp_path / "bad-runs",
        timeout_s=30,
        command="test bad harness",
    )
    assert report["status"] == "FAIL"
    assert report["counts"]["mutants"] == 0
    assert report["counts"]["killed"] == 0
    assert report["errors"][0]["type"] == "BAD_HARNESS"
