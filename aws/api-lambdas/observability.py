"""Small structured logging helper shared by API Lambdas.

CloudWatch receives one JSON object per line.  Keeping the field names stable
lets a reviewer correlate API, Step Functions and worker records by ``run_id``
without requiring a logging framework in the deployment package.
"""
from __future__ import annotations

import json
import time
from typing import Any


def log_event(stage: str, *, ctx: Any = None, run_id: str | None = None,
              job_id: str | None = None, event: str = "transition",
              level: str = "INFO", **fields: Any) -> None:
    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "level": level,
        "service": fields.pop("service", "nbaws-api"),
        "stage": stage,
        "event": event,
        "run_id": run_id,
        "job_id": job_id,
        "request_id": getattr(ctx, "aws_request_id", None),
    }
    record.update({k: v for k, v in fields.items() if v is not None})
    print(json.dumps(record, ensure_ascii=False, sort_keys=True, default=str), flush=True)
