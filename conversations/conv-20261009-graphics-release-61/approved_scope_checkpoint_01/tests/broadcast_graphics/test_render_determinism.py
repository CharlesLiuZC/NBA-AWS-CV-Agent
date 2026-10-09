import json
from pathlib import Path

import cv2
import numpy as np

from tools.broadcast_graphics.native_backend import NativeBackend


ROOT = Path(__file__).resolve().parents[2]


def test_compiler_backed_gold_is_bit_deterministic() -> None:
    source = Path(r"C:/Users/Charles/Desktop/10月8日/10月8日-3.mov")
    if not source.is_file():
        return
    artifact = ROOT / "artifacts/broadcast_graphics_engine_20261009"
    inputs = ROOT / "artifacts/broadcast_graphics_inputs_20261009"
    spec = json.loads((artifact / "source14p5_graphics_spec_stage3.json").read_text(encoding="utf-8"))
    frame_path = inputs / "source_clip3_t14.500_frame435.png"
    frame = cv2.imread(str(frame_path), cv2.IMREAD_UNCHANGED)
    backend = NativeBackend()
    session = backend.begin_session(source)
    kwargs = {
        "mask_manifest_path": inputs / "manual_corrected/mask_sidecar_frame435.json",
        "mask_artifact_root": inputs,
        "source_frame_path": frame_path,
    }
    try:
        first, first_ledger = backend.render_rgba(session, frame, spec, **kwargs)
        second, second_ledger = backend.render_rgba(session, frame, spec, **kwargs)
    finally:
        backend.close_session(session)
    assert np.array_equal(first, second)
    assert first_ledger == second_ledger
    assert first_ledger["status"] == "READY"

