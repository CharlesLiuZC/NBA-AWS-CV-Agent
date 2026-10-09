"""Reviewed local audio policy for TimeMap exports.

No speech is generated here.  Freeze and rewind are silent unless a local cue
is explicitly marked approved by a human reviewer.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from pathlib import Path
from typing import Any, Mapping


@dataclass(frozen=True)
class ApprovedCue:
    cue_id: str
    path: Path
    sha256: str
    reviewer: str
    review_status: str

    @classmethod
    def from_dict(cls, value: Mapping[str, Any], artifact_root: Path) -> "ApprovedCue":
        root = artifact_root.resolve()
        cue = cls(
            cue_id=str(value["cue_id"]),
            path=(root / str(value["path"])).resolve(),
            sha256=str(value["sha256"]),
            reviewer=str(value["reviewer"]),
            review_status=str(value["review_status"]),
        )
        if cue.review_status.lower() not in {"approved", "human_approved"}:
            raise ValueError("audio cue is not approved")
        if not cue.path.is_relative_to(root):
            raise ValueError("audio cue path escapes its artifact root")
        if not cue.cue_id.strip() or not cue.reviewer.strip() or re.fullmatch(r"[0-9a-f]{64}", cue.sha256) is None:
            raise ValueError("audio cue requires reviewer, cue ID and lowercase SHA-256")
        if not cue.path.is_file():
            raise FileNotFoundError(cue.path)
        if hashlib.sha256(cue.path.read_bytes()).hexdigest() != cue.sha256:
            raise ValueError("audio cue hash does not match its artifact bytes")
        return cue


def policy_for_mode(mode: str, requested: str | None = None) -> str:
    mode = str(mode).lower()
    if mode not in {"play", "freeze", "rewind", "resume"}:
        raise ValueError(f"unsupported TimeMap mode: {mode}")
    policy = str(("silence" if mode in {"freeze", "rewind"} else "source") if requested is None else requested).lower()
    if mode in {"freeze", "rewind"} and policy == "source":
        raise ValueError(f"{mode} cannot advance source audio")
    if policy not in {"source", "silence", "approved_cue"}:
        raise ValueError(f"unsupported audio policy: {policy}")
    return policy

