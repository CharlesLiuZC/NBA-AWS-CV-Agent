"""Person-alpha sidecar generation and validation."""

from .manual import render_manual_alpha
from .sidecar import (
    MaskSidecarError,
    load_approved_masks,
    sha256_file,
    subject_ref_sha256,
    validate_mask_sidecar,
)

__all__ = [
    "MaskSidecarError",
    "load_approved_masks",
    "render_manual_alpha",
    "sha256_file",
    "subject_ref_sha256",
    "validate_mask_sidecar",
]
