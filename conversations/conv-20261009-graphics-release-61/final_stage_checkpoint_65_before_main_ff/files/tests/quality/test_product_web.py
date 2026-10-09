"""Real Chromium checks of the product page using explicit synthetic HTTP data.

All requests are intercepted. These prove browser behavior, never AWS operation,
real video quality, or the provenance of a competition RunBundle.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

# CI 环境不装 playwright（无浏览器二进制）：收集期跳过本模块（tests-env-convention，同 9200caf14 先例）。
pytest.importorskip("playwright", reason="playwright 环境专属测试:本地产品页 Chromium 契约,CI 无浏览器依赖")
from playwright.sync_api import sync_playwright  # noqa: E402


ROOT = Path(__file__).resolve().parents[2]
PREFIX = "runs/browser-contract/r0001"
HIDDEN_TEXT = "WITHDRAWN_CONCLUSION_MUST_NOT_BE_DISPLAYED"


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")


def _documents():
    manifest = _json_bytes({"schema": "episode_manifest/v1", "run_id": "browser-contract"})
    manifest_hash = hashlib.sha256(manifest).hexdigest()
    claims = _json_bytes({
        "schema": "claim_graph/v1", "state": "PASS",
        "claims": [
            {"claim_id": "visible", "status": "active", "display_policy": "show",
             "kind": "scenario", "source_envelope_id": "visible-envelope",
             "allowed_phrases": ["Synthetic bounded conclusion"]},
            {"claim_id": "withdrawn", "status": "withdrawn", "display_policy": "hide",
             "kind": "scenario", "source_envelope_id": "hidden-envelope",
             "allowed_phrases": [HIDDEN_TEXT]},
        ],
    })
    race = _json_bytes({"schema": "window_race_bundle/v1", "envelopes": [
        {"envelope_id": name, "action": "pass", "verdict": "indeterminate",
         "as_of": {"source_t_s": 12.5, "source_frame_index": 300,
                   "run_id": "browser-contract", "seg_id": "synthetic-segment"},
         "outputs": {"corridor_margin_s": [-0.1, 0.1]}}
        for name in ("visible-envelope", "hidden-envelope", "unbound-envelope")
    ]})
    visual = _json_bytes({"schema": "visual_spec/v1",
        "episode_ref": {"manifest_sha256": manifest_hash},
        "sources": {"claims_sha256": hashlib.sha256(claims).hexdigest(),
                    "window_race_sha256": hashlib.sha256(race).hexdigest()},
        "occurrences": [],
    })
    plan = _json_bytes({"schema": "commentary_plan/v1", "lines": [],
                       "episode_ref": {"manifest_sha256": manifest_hash}})
    objects = {"manifest.json": manifest, "claims.json": claims,
               "window_race.json": race, "visual_spec.json": visual,
               "commentary_plan.json": plan}
    release = {
        "schema": "runbundle_release/v1", "immutable": True,
        "run_id": "browser-contract", "revision": "r0001",
        "artifact_prefix": PREFIX, "manifest_sha256": manifest_hash,
        "objects": [{"name": name, "key": f"{PREFIX}/{name}",
                     "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
                    for name, raw in objects.items()],
        "claim_gate": {"state": "PASS", "claim_count": 2, "active_claims": 1,
                       "by_display_policy": {"show": 1, "hide": 1},
                       "checks": [{"check": "synthetic-browser-contract", "pass": True}]},
    }
    documents = {f"/{PREFIX}/{name}": raw for name, raw in objects.items()}
    documents[f"/{PREFIX}/release.json"] = _json_bytes(release)
    documents["/published/current.json"] = _json_bytes({
        "schema": "published_pointer/v1", "run_id": "browser-contract",
        "revision": "r0001", "artifact_prefix": PREFIX,
        "manifest_sha256": manifest_hash,
    })
    return documents


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        options = {"headless": True}
        if not Path(playwright.chromium.executable_path).is_file():
            chrome = Path(os.environ.get("PROGRAMFILES", "C:/Program Files"))
            options["executable_path"] = str(chrome / "Google/Chrome/Application/chrome.exe")
        instance = playwright.chromium.launch(**options)
        yield instance
        instance.close()


@pytest.fixture
def open_page(browser):
    contexts = []

    def launch(documents=None, responses=None):
        docs = _documents() if documents is None else documents
        extra = responses or {}
        context = browser.new_context()
        contexts.append(context)
        page = context.new_page()
        page.set_default_timeout(5000)

        def intercept(route):
            path = urlsplit(route.request.url).path
            if path == "/":
                route.fulfill(content_type="text/html; charset=utf-8",
                              body=(ROOT / "aws/web/index.html").read_text(encoding="utf-8"))
            elif path in extra:
                status, value = extra[path]
                route.fulfill(status=status, content_type="application/json; charset=utf-8",
                              body=_json_bytes(value))
            elif path in docs:
                route.fulfill(content_type="application/json; charset=utf-8", body=docs[path])
            else:
                route.fulfill(status=404, content_type="application/json", body="{}")

        page.route("**/*", intercept)
        page.goto("https://quality.local/", wait_until="networkidle")
        return page

    yield launch
    for context in contexts:
        context.close()


def test_product_displays_only_visible_claim_bound_envelopes(open_page):
    page = open_page()
    assert page.locator("#rbBody").is_visible()
    page.locator("#rbBody details summary").click()
    table = page.locator("#wrTable").inner_text()
    assert "visible-envelope" in table
    assert "hidden-envelope" not in table
    assert "unbound-envelope" not in table
    assert HIDDEN_TEXT not in page.locator("body").text_content()


@pytest.mark.parametrize("damage", [
    "hash", "identity", "missing_hash", "failed_gate", "length", "duplicate_object",
    "missing_object", "foreign_key", "failed_check", "mutable",
])
def test_product_rejects_invalid_release_before_rendering(open_page, damage):
    docs = _documents()
    release_key = f"/{PREFIX}/release.json"
    release = json.loads(docs[release_key])
    if damage == "hash":
        docs[f"/{PREFIX}/claims.json"] += b" "
    elif damage == "identity":
        release["run_id"] = "different-run"
    elif damage == "missing_hash":
        release["objects"][0].pop("sha256")
    elif damage == "failed_gate":
        release["claim_gate"]["state"] = "FAIL"
    elif damage == "length":
        release["objects"][0]["bytes"] += 1
    elif damage == "duplicate_object":
        release["objects"].append(release["objects"][0])
    elif damage == "missing_object":
        release["objects"].pop()
    elif damage == "foreign_key":
        release["objects"][0]["key"] = "runs/another-run/manifest.json"
    elif damage == "failed_check":
        release["claim_gate"]["checks"][0]["pass"] = False
    elif damage == "mutable":
        release["immutable"] = False
    docs[release_key] = _json_bytes(release)
    page = open_page(docs)
    assert "NOT_AVAILABLE" in page.locator("#rbState").inner_text()
    assert not page.locator("#rbBody").is_visible()
    assert page.evaluate("rbPointer") is None


def test_product_rejects_http_errors(open_page):
    page = open_page(responses={"/api/jobs/broken": (500, {"status": "DONE"})})
    accepted = page.evaluate("""async () => {
        try { await api('/jobs/broken'); return true; } catch (_) { return false; }
    }""")
    assert accepted is False


def test_product_handles_interval_times_and_clears_stale_events(open_page):
    page = open_page()
    page.evaluate("renderJob({job_id:'new',events:[{t:[1,2],label:'bounded event'}]})")
    assert page.locator("#timeline .ev").count() == 1
    assert "1.0" in page.locator("#timeline .ev").inner_text()
    page.evaluate("renderJob({job_id:'empty',events:[]})")
    assert page.locator("#timeline .ev").count() == 0


def test_product_renders_artifact_text_without_html_execution(open_page):
    page = open_page()
    page.evaluate("""renderJob({job_id:'literal',events:[
        {t:1,label:'<img id="injected-image" src="missing" onerror="window.injected=true">'}
    ]})""")
    assert page.locator("#injected-image").count() == 0
    assert page.evaluate("Boolean(window.injected)") is False
    assert "<img" in page.locator("#timeline").text_content()


def test_product_upload_failure_does_not_set_ready_job(open_page):
    page = open_page(responses={
        "/api/upload": (200, {"upload_url": "https://quality.local/upload-target",
                              "job_id": "failed-upload", "input_key": "raw/failed-upload.mp4"}),
        "/upload-target": (403, {"error": "upload denied"}),
    })
    page.locator("#file").set_input_files({"name": "synthetic.mp4", "mimeType": "video/mp4",
                                         "buffer": b"explicit synthetic transport fixture"})
    page.wait_for_function("!document.getElementById('statusline').textContent.includes('申请预签名')")
    assert page.evaluate("jobId") != "failed-upload"
    assert page.evaluate("localStorage.getItem('jobId')") != "failed-upload"
    assert "已上传" not in page.locator("#statusline").inner_text()


def test_product_chat_uses_verified_source_location_not_player_time(open_page):
    page = open_page(responses={"/api/chat": (200, {"text": "Synthetic bounded response"})})
    page.evaluate("document.getElementById('player').currentTime = 27")
    page.locator("#chatin").fill("解释所选包络")
    with page.expect_request("**/api/chat") as sent:
        page.locator("#btnSend").click()
    payload = sent.value.post_data_json
    assert payload["run_id"] == "browser-contract"
    assert payload["revision"] == "r0001"
    assert payload["timestamp"] == 12.5
    assert payload["source_frame_index"] == 300
    assert payload["seg_id"] == "synthetic-segment"
    assert len(payload["manifest_sha256"]) == 64


def test_product_missing_verified_context_does_not_query_agent(open_page):
    page = open_page(documents={})
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.locator("#chatin").fill("解释此回合")
    page.locator("#btnSend").click()
    assert "请先加载已发布证据" in page.locator("#msgs").inner_text()
    assert not any(url.endswith("/api/chat") for url in requests)
