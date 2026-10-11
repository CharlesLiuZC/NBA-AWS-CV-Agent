from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request


sys.stdout.reconfigure(encoding="utf-8")

REPO = pathlib.Path(r"C:\Users\Charles\.codex\worktrees\broadcast-graphics-release-61\NBA AWS")
STATUS = pathlib.Path(r"D:\Desktop\NBA AWS\conversations\conv-20261010-aoci-align-sol\scope_status_release_initial.json")
OUT_DIR = pathlib.Path(r"D:\Desktop\NBA AWS\conversations\conv-20261010-aoci-align-sol")
BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")


def call_worker(batch_id: int, paths: list[str], state: dict[str, str]) -> dict:
    evidence = []
    for rel in paths:
        raw = (REPO / rel).read_bytes()
        evidence.append(
            {
                "path": rel,
                "change_state": state.get(rel, "unchanged_current_observe"),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "utf8_text": raw.decode("utf-8", errors="replace"),
            }
        )

    brief = {
        "objective": "Review this bounded batch of AOCI Observed test evidence for the exact release tree. Extract what each file proves and which production/spec files it directly references. This is evidence triage only.",
        "scope": {
            "repository": str(REPO),
            "release_head": "15ec4a3d9c7429d380f9e706b85826db2e98d53d",
            "batch_id": batch_id,
            "files": evidence,
        },
        "constraints": [
            "Do not invent files, behavior, or relationships not supported by the supplied text.",
            "Do not generate or rewrite AOCI Tag/F/R/A/S semantics.",
            "Do not recommend changing scope policy or adding excludes.",
            "Treat tests as Observed evidence, not Whole-Index entries.",
            "Use repository-relative paths exactly as supplied; preserve case and Unicode.",
            "Return JSON only. Every supplied file must appear exactly once.",
        ],
        "output_contract": {
            "batch_id": "integer",
            "model_claimed": "string",
            "files": [
                {
                    "path": "exact supplied path",
                    "change_state": "exact supplied state",
                    "test_responsibility": "concise evidence-backed responsibility",
                    "production_refs": ["directly imported or explicitly named repository-relative paths"],
                    "spec_or_contract_refs": ["directly referenced specs/schemas/docs"],
                    "key_assertions": ["concise assertions actually present"],
                    "ack_review_risk": "none|low|medium|high with short reason",
                    "confidence": "high|medium|low",
                }
            ],
            "batch_findings": ["cross-file observations supported by this batch"],
            "uncertainties": ["anything that needs Host verification"],
        },
        "acceptance": [
            "Exactly one record per supplied file.",
            "All paths and references must be supported by supplied evidence.",
            "No AOCI semantic authoring and no policy mutation proposal.",
        ],
    }
    payload = {
        "model": MODEL,
        "reasoning_effort": "max",
        "temperature": 0,
        "max_tokens": 12000,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": "You are an isolated low-risk repository evidence reviewer. Follow the JSON contract exactly and stay within supplied evidence.",
            },
            {"role": "user", "content": json.dumps(brief, ensure_ascii=False)},
        ],
    }
    request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + "/chat/completions",
        data=request_body,
        headers={
            "Authorization": "Bearer " + API_KEY,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    last_error = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=240) as response:
                raw = response.read()
            envelope = json.loads(raw)
            content = envelope["choices"][0]["message"]["content"]
            review = json.loads(content)
            return {
                "status": "ok",
                "batch_id": batch_id,
                "requested_model": MODEL,
                "response_model": envelope.get("model"),
                "usage": envelope.get("usage"),
                "review": review,
            }
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                detail = exc.read(2000).decode("utf-8", errors="replace")
                last_error = f"HTTP {exc.code}: {detail}"
                retryable = exc.code in {408, 409, 429, 500, 502, 503, 504}
            else:
                last_error = f"{type(exc).__name__}: {exc}"
                retryable = True
            if attempt == 2 or not retryable:
                break
            time.sleep(2 ** attempt)
    return {
        "status": "provider_blocker",
        "batch_id": batch_id,
        "requested_model": MODEL,
        "error": last_error,
    }


def main() -> int:
    if not API_KEY:
        print(json.dumps({"status": "provider_blocker", "reason": "DEEPSEEK_API_KEY unavailable"}, ensure_ascii=False))
        return 2

    status = json.loads(STATUS.read_bytes())
    observed = [row["path"] for row in status["evaluation"]["observe"]]
    changed = set(status["drift"]["observed_changed"])
    new = set(status["drift"]["observed_new"])
    state = {path: "changed" for path in changed}
    state.update({path: "new" for path in new})
    batches = [observed[i::4] for i in range(4)]

    results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(call_worker, i + 1, batch, state) for i, batch in enumerate(batches)]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            out = OUT_DIR / f"deepseek_observed_review_batch_{result['batch_id']}.json"
            out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    results.sort(key=lambda row: row["batch_id"])
    manifest = {
        "version": "deepseek-observed-review-manifest/v1",
        "repository": str(REPO),
        "release_head": "15ec4a3d9c7429d380f9e706b85826db2e98d53d",
        "requested_model": MODEL,
        "base_url": BASE_URL,
        "batch_count": len(results),
        "observed_file_count": len(observed),
        "results": [
            {
                "batch_id": row["batch_id"],
                "status": row["status"],
                "response_model": row.get("response_model"),
                "error": row.get("error"),
            }
            for row in results
        ],
    }
    manifest_path = OUT_DIR / "deepseek_observed_review_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))
    return 0 if all(row["status"] == "ok" for row in results) else 3


if __name__ == "__main__":
    raise SystemExit(main())
