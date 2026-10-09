"""The current cloud Agent stays usable without the local native package."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from agent.commentator.tools import broadcast_graphics as adapter


ROOT = Path(__file__).resolve().parents[2]


def test_staged_cloud_agent_registers_tools_and_returns_not_available_without_native(tmp_path):
    staged = tmp_path / "runtime"
    # Stage the exact source set selected by the existing packaging contract.
    for package in ("commentator", "personality"):
        source = ROOT / "agent" / package
        for path in source.rglob("*"):
            if path.is_file() and path.suffix in {".py", ".json", ".md"} and "__pycache__" not in path.parts:
                destination = staged / package / path.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(path.read_bytes())
    script = """
import json, sys
sys.path.insert(0, sys.argv[1])
from commentator.tools import TOOLS
from commentator.tools import broadcast_graphics as graphics
names = {getattr(fn, '__name__', '') for fn in TOOLS}
calls = {
    'list_visualizable_claims': ('run', 'r1', 'occ'),
    'plan_overlay': ('run', 'r1', 'occ'),
    'preview_overlay': ('run', 'r1', 'plan', 0),
    'render_approved_episode': ('run', 'r1', 'plan'),
    'inspect_render_report': ('run', 'r1', 'job'),
}
assert set(calls) <= names
assert 'query_events' in names and 'get_route_slice' in names
results = [json.loads(getattr(graphics, name)(*args)) for name, args in calls.items()]
print(json.dumps(results))
"""
    result = subprocess.run([sys.executable, "-I", "-c", script, str(staged)], cwd=tmp_path,
                            capture_output=True, text=True, check=True, timeout=20)
    responses = json.loads(result.stdout)
    assert len(responses) == 5
    assert all(response == {
        "schema_version": "broadcast_graphics_tools/v1", "status": "NOT_AVAILABLE",
        "run_id": "run", "revision": "r1", "reason_code": "BROADCAST_GRAPHICS_RUNTIME_NOT_INSTALLED",
        "evidence_refs": [],
    } for response in responses)


@pytest.mark.parametrize("missing", ["cv2", "pydantic", "tools.broadcast_graphics.contracts"])
def test_present_but_broken_runtime_dependencies_are_not_hidden(monkeypatch, missing):
    def broken_import(name):
        raise ModuleNotFoundError("dependency failure", name=missing)
    monkeypatch.setattr(adapter, "import_module", broken_import)
    with pytest.raises(ModuleNotFoundError, match="dependency failure"):
        adapter.list_visualizable_claims("run", "r1")
