#!/usr/bin/env python3
"""Call two bounded DeepSeek workers without persisting hidden reasoning."""
from __future__ import annotations

import concurrent.futures
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


HERE = Path(__file__).resolve().parent
BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")
API_KEY = os.environ.get("DEEPSEEK_API_KEY")
SYSTEM = (
    "You are a bounded mechanical code-review worker. Use only supplied excerpts. "
    "Return the requested JSON object and no prose outside it."
)


def validate_visible(content: str) -> tuple[bool, object, list[str]]:
    errors: list[str] = []
    candidate = content.strip()
    if candidate.startswith("```"):
        lines = candidate.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        candidate = "\n".join(lines)
    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        return False, content, [f"visible JSON parse failed: {exc}"]
    if not isinstance(parsed, dict):
        return False, parsed, ["top level is not an object"]
    facts = parsed.get("facts")
    if not isinstance(facts, list):
        errors.append("facts is not a list")
    elif len(facts) > 6:
        errors.append("facts exceeds 6")
    else:
        for index, fact in enumerate(facts):
            if not isinstance(fact, dict) or any(key not in fact for key in ("path", "line", "claim", "concern")):
                errors.append(f"fact {index} misses required fields")
    if parsed.get("verdict") != "candidate_only":
        errors.append("verdict is not candidate_only")
    return not errors, parsed, errors


def call_worker(name: str, prompt_path: Path) -> dict[str, object]:
    prompt = prompt_path.read_text(encoding="utf-8")
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 16384,
        "reasoning_effort": "max",
        "response_format": {"type": "json_object"},
    }
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_error = ""
    for attempt in range(1, 3):
        req = urllib.request.Request(
            f"{BASE_URL}/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=240) as response:
                doc = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            safe_body = exc.read().decode("utf-8", errors="replace")[:1000]
            last_error = f"HTTP {exc.code}: {safe_body}"
            if attempt == 1 and (exc.code == 429 or exc.code >= 500):
                time.sleep(2)
                continue
            return {
                "worker": name,
                "request_model": MODEL,
                "request_reasoning_effort": "max",
                "prompt_chars": len(prompt),
                "attempts": attempt,
                "error": last_error,
            }
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt == 1:
                time.sleep(2)
                continue
            return {
                "worker": name,
                "request_model": MODEL,
                "request_reasoning_effort": "max",
                "prompt_chars": len(prompt),
                "attempts": attempt,
                "error": last_error,
            }

        choices = doc.get("choices") or []
        choice = choices[0] if choices else {}
        message = choice.get("message") or {}
        visible = message.get("content") or ""
        finish_reason = choice.get("finish_reason")
        valid, parsed, validation_errors = validate_visible(visible) if visible else (
            False,
            "",
            ["empty visible content"],
        )
        # Hidden reasoning_content is intentionally neither stored nor printed.
        return {
            "worker": name,
            "request_model": MODEL,
            "request_reasoning_effort": "max",
            "prompt_chars": len(prompt),
            "attempts": attempt,
            "response_id": doc.get("id"),
            "response_model": doc.get("model"),
            "usage": doc.get("usage"),
            "finish_reason": finish_reason,
            "provider_limit": (not visible) or finish_reason in {"length", "max_tokens"},
            "structured_validation": {"valid": valid, "errors": validation_errors},
            "visible_result": parsed,
        }
    return {"worker": name, "error": last_error or "unreachable"}


def main() -> None:
    if not API_KEY:
        print(json.dumps({"error": "DEEPSEEK_API_KEY unavailable"}))
        raise SystemExit(3)
    jobs = {
        "A_guard": HERE / "worker_a_prompt.md",
        "B_aws_surface": HERE / "worker_b_prompt.md",
    }
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = {pool.submit(call_worker, name, path): name for name, path in jobs.items()}
        results = [future.result() for future in concurrent.futures.as_completed(futures)]
    results.sort(key=lambda item: str(item.get("worker")))
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
