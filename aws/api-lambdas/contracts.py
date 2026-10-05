"""Pure input contracts shared by API and EventBridge handlers."""
import re


JOB_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,80}")
RAW_KEY_PATTERN = re.compile(r"raw/([A-Za-z0-9_-]{1,80})\.mp4", re.IGNORECASE)


def canonical_input_key(job_id: str) -> str:
    if not isinstance(job_id, str) or not JOB_ID_PATTERN.fullmatch(job_id):
        raise ValueError("job_id must match [A-Za-z0-9_-]{1,80}")
    return f"raw/{job_id}.mp4"


def validate_input_key(job_id: str, input_key: str | None) -> str:
    expected = canonical_input_key(job_id)
    if input_key is not None and input_key != expected:
        raise ValueError(f"input_key must equal {expected}")
    return expected


def job_id_from_raw_key(key: str) -> str | None:
    match = RAW_KEY_PATTERN.fullmatch(key) if isinstance(key, str) else None
    return match.group(1) if match else None
