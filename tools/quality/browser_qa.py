"""Execute the checked-in browser QA document and retain assertion evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]


def _assert_count(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    selector = step.get("selector", "")
    actual = page.locator(selector).count()
    assert actual >= step["minimum"], f"{selector}: {actual} < {step['minimum']}"


def _fill(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    page.locator(step.get("selector", "")).fill(step["value"])


def _click(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    page.locator(step.get("selector", "")).first.click()


def _select(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    page.locator(step.get("selector", "")).select_option(value=step["value"])


def _assert_text(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    selector = step.get("selector", "")
    assert step["contains"] in page.locator(selector).inner_text(), selector


def _assert_source(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    rows = page.locator("#source .source-line")
    assert rows.count() > 1, "source must contain multiple numbered lines"
    assert page.locator('#source .source-line[data-line="1"]').count() == 1
    assert step["contains"] in page.locator("#source").inner_text()
    assert page.locator("#fileSelect").input_value() == step["path"]


def _assert_focused_line(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    page.locator("#lineJump").fill(str(step["line"]))
    page.locator("#lineJump").dispatch_event("change")
    assert page.locator(
        f'#source .source-line.focus[data-line="{int(step["line"])}"]'
    ).count() == 1


def _set_viewport(page: Any, step: dict[str, Any], _output_dir: Path) -> None:
    page.set_viewport_size({"width": step["width"], "height": step["height"]})


def _assert_no_horizontal_overflow(page: Any, _step: dict[str, Any], _output_dir: Path) -> None:
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    )


def _screenshot(page: Any, step: dict[str, Any], output_dir: Path) -> None:
    name = step["name"]
    if Path(name).name != name or not name.endswith(".png"):
        raise ValueError("screenshot must be a PNG basename")
    page.screenshot(path=str(output_dir / name), full_page=True)


_ACTIONS: dict[str, Callable[[Any, dict[str, Any], Path], None]] = {
    "assert_count": _assert_count,
    "fill": _fill,
    "click": _click,
    "select": _select,
    "assert_text": _assert_text,
    "assert_source": _assert_source,
    "assert_focused_line": _assert_focused_line,
    "viewport": _set_viewport,
    "assert_no_horizontal_overflow": _assert_no_horizontal_overflow,
    "screenshot": _screenshot,
}


def _execute(page: Any, step: dict[str, Any], output_dir: Path) -> None:
    """Only explicit actions are executable; QA files cannot inject Python/JS."""
    action = step["action"]
    handler = _ACTIONS.get(action)
    if handler is None:
        raise ValueError(f"unknown QA action: {action}")
    handler(page, step, output_dir)


def run(html_path: Path, output: Path, specification: Path, executable: str | None = None) -> dict[str, Any]:
    output.parent.mkdir(parents=True, exist_ok=True)
    report: dict[str, Any] = {
        "schema_version": "quality.browser-qa.v1", "status": "NOT_RUN",
        "artifact": str(html_path.resolve()), "specification": str(specification.resolve()),
        "checks": [], "errors": [], "runtime_proof": "local_browser_only",
    }
    try:
        document = json.loads(specification.read_text(encoding="utf-8"))
        if document.get("schema_version") != "quality.browser-spec.v1" or not document.get("steps"):
            raise ValueError("unsupported or empty browser QA specification")
        report["artifact_sha256"] = hashlib.sha256(html_path.read_bytes()).hexdigest()
        report["specification_sha256"] = hashlib.sha256(specification.read_bytes()).hexdigest()
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            kwargs: dict[str, Any] = {"headless": True}
            if executable:
                kwargs["executable_path"] = executable
            elif not Path(pw.chromium.executable_path).is_file():
                chrome = Path(os.environ.get("PROGRAMFILES", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
                if chrome.is_file():
                    kwargs["executable_path"] = str(chrome)
            browser = pw.chromium.launch(**kwargs)
            try:
                report["browser_version"] = browser.version
                page = browser.new_page(viewport={"width": 1280, "height": 900})
                page.set_default_timeout(5000)
                page.on("console", lambda msg: report["errors"].append(f"console:{msg.text}") if msg.type == "error" else None)
                page.on("pageerror", lambda exc: report["errors"].append(f"pageerror:{exc}"))
                page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded", timeout=15000)
                for step in document["steps"]:
                    check = {"id": step["id"], "action": step["action"], "status": "PASS"}
                    try:
                        _execute(page, step, output.parent)
                    except Exception as exc:
                        check.update(status="FAIL", error=f"{type(exc).__name__}: {exc}")
                    report["checks"].append(check)
                report["status"] = "FAIL" if report["errors"] or any(c["status"] != "PASS" for c in report["checks"]) else "PASS"
            finally:
                browser.close()
    except ImportError as exc:
        report["errors"].append(f"browser dependency unavailable: {exc}")
    except Exception as exc:
        report["status"] = "FAIL"
        report["errors"].append(f"{type(exc).__name__}: {exc}")
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--html", type=Path, default=Path("artifacts/quality/architecture.html"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/quality/browser-qa/report.json"))
    parser.add_argument("--spec", type=Path, default=Path("quality/qa/architecture_viewer.json"))
    parser.add_argument("--executable")
    args = parser.parse_args()
    def resolve(path: Path) -> Path:
        return path if path.is_absolute() else args.root / path
    report = run(resolve(args.html), resolve(args.output), resolve(args.spec), args.executable)
    print(json.dumps({"status": report["status"], "report": str(resolve(args.output)), "checks": len(report["checks"])}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
