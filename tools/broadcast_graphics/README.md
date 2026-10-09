# NBA Broadcast Graphics Engine — native runtime

This package renders compiler-produced `nba_graphics_spec/v2` data directly in
the project with OpenCV and FFmpeg. It has one backend:
`native_opencv_ffmpeg`. There is no SDK selector or fallback.

The runtime is deliberately fact-blind. `graphics_compiler.py` validates
ClaimGraph, VisualSpec, sole-writer FrameState, camera, identity, and mask
evidence, then resolves every visible geometry into `image_px`. The compositor
does not read tracks or homographies and does not repair malformed inputs.

## Entrypoints

Install Python 3.12, NumPy, OpenCV, Pillow, pytest, and FFmpeg/ffprobe on PATH.
From the repository root, this command generates its own synthetic video and
sole-writer state, compiles a caption, and checks actual render determinism:

```text
python -m pytest tests/broadcast_graphics/test_render_determinism.py tests/broadcast_graphics/test_agent_packaging.py -q -p no:cacheprovider
```

The full portable suite is `python -m pytest tests/broadcast_graphics -rs`.
Existing tests for reviewed GOLD images, masks, and the 13.7-second clip require
local evidence that is not distributed in Git. They explicitly report skips
when that evidence is absent. Synthetic decoding, async export, withdrawal,
audio QA, and five-tool integration still execute in CI.

For a source supplied by the operator, set `NBAWS_BROADCAST_LOCAL_MEDIA` to its
local path; this is also the opt-in source for the original reviewed MOV probe
test. The following still-render example requires the matching locally
generated immutable spec, frame and approved mask sidecars:

```powershell
$sourceMedia = $env:NBAWS_BROADCAST_LOCAL_MEDIA
# Probe without assuming CFR.
python -m tools.broadcast_graphics.render_cli probe $sourceMedia

# Render an exact compiler-produced still and wait for the async worker.
python -m tools.broadcast_graphics.render_cli still `
  --source-media $sourceMedia `
  --source-frame 'artifacts/broadcast_graphics_inputs_20261009/source_frames/frame_000435.png' `
  --graphics-spec 'artifacts/broadcast_graphics_engine_20261009/dense_clip_specs/frame435_freeze_9.500000_stage3.json' `
  --mask-manifest 'artifacts/broadcast_graphics_inputs_20261009/manual_corrected/mask_sidecar_frame435.json' `
  --mask-artifact-root 'artifacts/broadcast_graphics_inputs_20261009' `
  --output 'artifacts/broadcast_graphics_engine_20261009/cli_source14p5.png'

# Export an operator-prepared local job and retain its actual QA report.
python -m tools.broadcast_graphics.render_cli job `
  artifacts/broadcast_graphics_engine_20261009/gold_native_dense_clip_job.json --wait |
  Set-Content artifacts/broadcast_graphics_engine_20261009/gold_native_dense_cli_report.json -Encoding utf8
```

Python callers can use `render_worker.submit(job)` and
`render_worker.get_report(job_id)`. A worker thread owns long clip rendering;
agent/tool RPCs only submit or read status.

The five tool adapters load the native service only when called. The existing
cloud Agent image stages only `commentator` and `personality`; it registers the
tools and returns `broadcast_graphics_tools/v1` with `NOT_AVAILABLE` and
`BROADCAST_GRAPHICS_RUNTIME_NOT_INSTALLED` while the native package is absent.
Local registry wiring does not prove cloud renderer availability. A broken
dependency inside an installed package remains an error and is not hidden.

`configure_runtime(published_root=..., native_worker=RenderWorker(...),
render_artifact_root=...)` connects the five reference-only Agent tools to
`NativeRenderDispatcher`. The dispatcher loads released recipes and objects,
compiles private specs, submits an asynchronous native job, and checks output
bytes and every ledger on inspection. It does not update a current pointer or
publish the rendered clip. `request_binding` binds run/revision/plan/occurrence,
release/pointer/request/schedule and the complete native job; `input_artifacts`
contains `{path, sha256, bytes}` for all immutable inputs, rehashed just before
execution. The native worker reports QUEUED/RUNNING/COMPLETED/FAILED; the
Agent-facing inspection reports QUEUED/READY/DEGRADED/FAILED.

## Clip job contract

`kind=clip` requires `source_media_path`, `output_path`, `operations`, and
`spec_schedule`. Each operation has `mode`, `source_start_seconds`,
`duration_seconds`, optional `source_end_seconds`, `effect_rate`, and
`audio_policy`. Each scheduled entry has an ordered non-overlapping half-open
`presentation_range_seconds`, `graphics_spec_path`, `source_frame_index`, and
optional `mask_binding={manifest_path, artifact_root, source_frame_path}`.
Intentional schedule gaps preserve the exact source frame. A scheduled spec
from another frame, PTS, source hash, raster size or presentation mode fails the
job before encoding. It cannot succeed as cleanplate. Output FPS is explicit;
source selection always uses ffprobe PTS, including VFR sources. Jobs are
bounded to 120 seconds, 60 output FPS, 7,200 frames and eight queued/running jobs.

All intermediate video/audio, failures, per-frame JSONL ledgers, export reports,
QA and source/spec hashes remain on disk. No cleanup or deletion is performed.

## Evidence and withdrawal rules

- The compositor calls `validate_graphics_spec` and rejects a raster that does
  not exactly match `frame.width_px/height_px`.
- Every alpha requires an approved `nba_mask_sidecar/v1` entry, exact media,
  frame, PTS, dimensions, byte hash, and a matching `GraphicsSpec.bindings`
  record. Masks are never resized.
- The native session verifies an image artifact against an exact FFmpeg PNG
  decode of its media/frame/PTS. It preserves 16-bit source PNG samples before
  BGR8 compositing; it does not weaken the check to a raster tolerance.
- Ground halos, spotlights, corridors, and connectors appear only when the
  compiler emits them. Airborne, stale-camera, unknown-ground, discontinuous,
  or unapproved-mask states are compiler-withheld and remain in the ledger.
- Missing actual approved alpha data also withdraws every behind-subject ground
  effect at runtime. A declared mask reference alone is not an occlusion proof.
- `timeline.reveal_stage` is the only progressive reveal control. Style input
  contains only the allowlisted preset and semantic role; material colors,
  widths, z-order, and Microsoft YaHei typography expand inside the renderer.
- Outlined arrowheads require a compiler-approved `corridor` with
  `relation_kind=directed_relationship|observed_motion_prefix`,
  `approved_direction=true`, and `direction_evidence_ref_ids` bound to SHA-256
  evidence of that same kind in the layer. The current gate is local validation
  only. Ordered endpoints come from the approved VisualSpec. Missing direction
  proof keeps an undirected endpoint; style flags cannot authorize an arrow.
  The GOLD relationship example is undirected and does not assert ball flight.
- Freeze repeats one source PTS while effect/presentation time advances. Its
  source audio is explicit silence. Resume starts from that same source PTS.
  Approved cue validation exists, but cue mixing and Omni/TTS generation are
  `NOT_AVAILABLE` in this runtime; requesting an unsupported cue fails explicitly.
- Export QA decodes actual MP4 video PTS and actual output PCM. Freeze samples
  must be silent; play/resume waveform correlation must be at least 0.90 and
  measured lag at most one output frame. Audio duration alone does not pass QA.

## Current real rehearsal evidence

`gold_native_dense_labels_13p7s.mp4` is H.264/AAC, 2560×1440, 30 FPS,
411 frames/13.7 seconds. It plays source8–14.5s, freezes source14.5s for four
progressive stages, resumes, freezes the source15.0s airborne frame without
ground graphics, then resumes to source16.7s. The mask is approved only for
frame435. Moving labels use each available exact sole-writer FrameState and its
corresponding offline bbox; source435..449 has continuous 30-FPS labels for the
0.5-second resume window. #21 withdraws when its state disappears at448, while
#31 remains. Ground effects remain off during moving playback.
Its actual MP4 SHA-256 is
`eb33da932fe05798720e264ddf3e5d099e94da8d4052499232cc58009fd99762`;
166 output frames use compiled specs and 245 intentional schedule gaps retain
cleanplate. Actual decoded video PTS and output PCM QA both pass.
Manual annotations are sparse upstream knots, so this is offline smoothed
rehearsal evidence rather than automatic tracking accuracy.

The artifact index is rooted at `artifacts/broadcast_graphics_engine_20261009`:

| Artifact | Evidence |
| --- | --- |
| `gold_native_dense_labels_13p7s.mp4` | Current continuous-label native video |
| `gold_native_dense_cli_report.json` | Actual job, media/ledger hashes, audio/video QA |
| `gold_native_dense_labels_13p7s.ledger.jsonl` | All 411 source/presentation/effect mappings and render decisions |
| `gold_native_dense_labels_13p7s.qa.json` | Actual output PCM and decoded video PTS checks |
| `gold_native_dense_decoded_review.json` | Actual decoded frames and 15-frame label continuity |
| `dense_decoded_progressive_reveal_contact.png` | Actual stage0–3 output frames |
| `dense_decoded_ground_withdrawal_contact.png` | Source14.5 versus source15.0 withdrawal |
| `dense_decoded_moving_labels_contact.png` | Consecutive 435/436/437 and later441/445/448 frames |
| `mode_comparison_report.json` | Manual correction and independent automatic failure kept separate |

The automatic branch uses independent raw-detection sole-writer state; failed
camera/identity/mask evidence produces cleanplate and is reported separately as
quality FAIL / withdrawal PASS. It never borrows the manual branch.

The first accepted sparse-label export, `gold_native_freeze_resume_13p7s.mp4`,
its report and decoded contacts remain as historical evidence. New dense
artifacts have separate names and hashes.

The artifacts under `artifacts/broadcast_graphics_engine_20261009` are
`LOCAL_VALIDATION/PROTOTYPE`. They are offline, manually corrected rehearsal
evidence and do not claim automatic segmentation quality, causal online
operation, S3 publication, or production readiness.
