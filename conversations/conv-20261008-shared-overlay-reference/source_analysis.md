# Broadcast Telestrator shared-source analysis

## Executive finding

`source_status = complete_text_and_complete_code_attachment / video_pixels_not_exposed_by_share`

The shared conversation and its 27-file source ZIP are readable and internally consistent about one central boundary: v0.1 is a static, evidence-gated renderer prototype. It is not a real-video analytical result and is not production-integrated. Its reusable value is the SVG drawing primitives, the ID-only Agent directive, fail-closed validation, and the render ledger. Its schemas cannot be dropped into the current repository unchanged because the repository already has a different Claim Graph and `visual_spec/v1` contract.

The five inputs are uniquely identified as `10月8日-1.mov` through `10月8日-5.mov`. The shared page itself does not expose their pixels to a recipient. The parent agent has independently confirmed that the exact files exist locally at `C:\Users\Charles\Desktop\10月8日`.

| Shared-source attachment | Duration | Frames | Bytes | Technical stream |
|---|---:|---:|---:|---|
| `10月8日-1.mov` | 17.020000 s | 510 | 22,953,728 | 2560×1440, 30 fps, HEVC + AAC |
| `10月8日-2.mov` | 14.350000 s | 430 | 19,877,267 | 2560×1440, 30 fps, HEVC + AAC |
| `10月8日-3.mov` | 17.740000 s | 532 | 24,132,511 | 2560×1440, 30 fps, HEVC + AAC |
| `10月8日-4.mov` | 17.206009 s | 516 | 24,110,519 | 2560×1440, 30 fps, HEVC + AAC |
| `10月8日-5.mov` | 58.909002 s | 1,767 | 81,443,933 | 2560×1440, 30 fps, HEVC + AAC |

Their summed duration is 125.225011 seconds, matching the conversation's rounded 125.23-second statement. These names and metadata come from the shared page's rendered/hydration data; the five video bytes are not exposed to a share recipient. The readable shared conversation ends with the user's request to select the golden possession; it contains no later assistant result claiming that this real-video validation was completed.

## Verifiable sources

1. Shared ChatGPT page: <https://chatgpt.com/share/6ac75f35-b27c-83ec-96de-77b2fc36ac77>.
2. Preserved source attachment: `Broadcast_Telestrator_v0.1_AgentTool/` in this conversation directory.
3. Attachment ZIP SHA256: `FBFAB696E2DFE41A0C2CDE53DADF388C5B78E381BEF5824F6234F7174896E7EF`.
4. Current repository code inspected read-only:
   - `world_model/schema.py`
   - `world_model/state_builder.py`
   - `claims/claim_graph.py` and `claims/claim_graph.json`
   - `visual_spec/spec.py`
   - `artifacts/gold/episode_houdal_0201/visual_spec.json`
   - `tools/tactical_board/*`
   - `agent/commentator/tools/tactical_board.py`
   - `cv/render/overlay.py`
   - `aws/pipeline-worker/worker.py`

No `tools/broadcast_telestrator` package or `agent/commentator/tools/broadcast_telestrator.py` exists in the production tree. Those files exist only in this preserved source attachment.

## Preserved module tree and minimum reuse entry

The ZIP is a small, self-contained Python source tree:

```text
Broadcast_Telestrator_v0.1_AgentTool/
├─ tools/broadcast_telestrator/
│  ├─ __init__.py                 # public renderer exports
│  ├─ compiler.py                 # trusted bundle + ID-only directive -> scene
│  └─ renderer.py                 # validation, SVG primitives, SVG/PNG/ledger writes
├─ agent/commentator/tools/
│  └─ broadcast_telestrator.py    # published-root -> staging wrapper
├─ tests/test_renderer.py         # 13 fixture-based pytest items
├─ examples/                      # synthetic bundle/directive, court, renders and preview
├─ docs/接口与部署手册.md
├─ patches/agent_tools_registry.patch
└─ README.md
```

The stable callable surface is the compiler at [compiler.py](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/compiler.py:14), the public renderer exports in [__init__.py](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/__init__.py:1), and the render functions at [renderer.py](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:267). For an isolated proof, add the extracted source root to `sys.path` and reuse those functions directly:

```python
import sys
from pathlib import Path

SOURCE_ROOT = Path(
    r"D:\Desktop\NBA AWS\conversations\conv-20261008-shared-overlay-reference"
    r"\Broadcast_Telestrator_v0.1_AgentTool"
)
sys.path.insert(0, str(SOURCE_ROOT))

from tools.broadcast_telestrator.compiler import compile_directive
from tools.broadcast_telestrator import render_svg, render_scene

scene = compile_directive(evidence_bundle, agent_directive)
svg_text, ledger = render_svg(scene, background_path=frame_path, phase="explain")
# render_scene(scene, frame_path, output_png_path, phase="explain") needs CairoSVG.
```

`render_svg()` is the minimum dependency path for validating the four layers against a real still: it uses Pillow for the exact-size background check and does not need CairoSVG. `render_scene()` adds PNG conversion and ledger-file output, and therefore needs CairoSVG. The current repository should supply a thin adapter that builds a transient `broadcast_overlay.v1` scene from its frozen Claim Graph + `visual_spec/v1`, then call this renderer. It should not fork or rewrite `_draw_layer()`, which is private at [renderer.py](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:212).

The filesystem wrapper is a separate integration boundary at [broadcast_telestrator.py](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/agent/commentator/tools/broadcast_telestrator.py:26). It should be reused only if its published-root/staging layout is deliberately adopted. The attachment itself says the tool still requires manual registration at [README.md](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/README.md:30) and that the same-host wrapper is not AgentCore/Fargate E2E proof at [README.md](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/README.md:34).

## What the prototype actually implements

### 1. Two-contract design

The prototype separates a trusted producer contract from an untrusted display choice:

1. `overlay_evidence_bundle.v1` contains `run_id`, immutable `revision`, a `state_ref`, frame dimensions, image-space anchors, a PASS ClaimGate record, claims, evidence references, and approved visual payloads.
2. The Agent directive contains only `occurrence_id`, selected `display_claim_ids`, selected `highlight_player_ids`, and a phase.

`compile_directive()` at [compiler.py:14](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/compiler.py:14) rejects a non-PASS bundle, unknown/failed claims, absent players, duplicate focus IDs, excessive selections, missing evidence and missing occurrence IDs. It copies approved visual objects into a `broadcast_overlay.v1` scene, then validates the scene. It does not accept free geometry or metric values from the Agent.

The stated public tool signature is:

```python
render_broadcast_frame(
    run_id: str,
    revision: str,
    source_frame_index: int,
    occurrence_id: str,
    display_claim_ids: list[str],
    highlight_player_ids: list[str],
    phase: str = "explain",
) -> str
```

### 2. Coordinate contract

The renderer constants fix the schema, coordinate space, drawing order and cumulative phases at [renderer.py:21](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:21). Scene validation starts at [renderer.py:67](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:67). It accepts only `image_px_top_left_y_down`, does not calculate homography, and does not convert court coordinates. Production anchors must carry the same `run_id`, `revision`, `seg_id`, `source_frame_index`, `source_t_s`, and optional `cut_id` as the scene. Every production anchor requires evidence references.

The background must be a local PNG/JPG/WebP whose dimensions exactly match the scene. The renderer refuses to stretch the image because stretching would invalidate court geometry.

This means upstream components own all hard geometric work:

- pose/detection supplies footpoints and bounding boxes;
- valid H/H-inverse and cut scope supply projected zones and paths;
- ClaimGate supplies approved visual meanings;
- occurrence mapping supplies source-time versus presentation-time behavior.

### 3. Four-layer implementation

| Phase | Primitive code | Required data | Behavior when missing |
|---|---|---|---|
| `spatial` | `_seq_points(..., "zone")`, `_draw_layer(kind="zone")` | 3–96 image-space polygon points | skip layer, ledger reason `missing_or_invalid_image_geometry` |
| `highlight` | `_anchor`, `_draw_layer(kind="halo")`, `_draw_layer(kind="beam")` | halo: KNOWN footpoint; beam: KNOWN footpoint plus bbox | halo uses fallback radius if bbox absent; beam is skipped without bbox |
| `paths` | `_draw_layer(kind="link")`, `_draw_layer(kind="route")` | link: two valid same-scene anchors; route: 2–48 image-space points | skip invalid link/route; hypothesis route also requires `scenario_ref` |
| `explain` | `_metric_svg`, `_caption_svg` | finite approved metric and anchor; or approved caption text plus anchor | null metric never renders; unsafe text is escaped |

The visuals are deterministic SVG:

- zone: translucent polygon, dashed border and hatch;
- halo: stacked perspective ellipses around a footpoint;
- beam: gradient trapezoid from bbox top to footpoint;
- link: straight under-stroked line between two anchors;
- route: polyline, optional dashes, arrowhead and observed/scenario label;
- metric: floating dark card with source label;
- caption: dark glass text box with observed/scenario label.

Layer order is fixed as `zone → beam → link → route → halo → metric → caption` at [renderer.py:23](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:23), and the cumulative phase sets are defined on the next line. Anchor resolution starts at [renderer.py:135](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:135), and primitive dispatch at [renderer.py:212](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tools/broadcast_telestrator/renderer.py:212). The output ledger records every rendered layer and every geometry-based skip, and hashes the SVG/PNG.

### 4. Local wrapper and staging

The wrapper reads:

```text
$NBAWS_PUBLISHED_ROOT/<run_id>/<revision>/
  frames/frame_<source_frame_index>.png
  overlay_evidence/frame_<source_frame_index>.json
```

It writes SVG, PNG and ledger under:

```text
$NBAWS_RENDER_STAGING_ROOT/<run_id>/<revision>/<occurrence_id>/
```

It validates identity, hashes the input bundle and frame, and never updates `published/current.json`. The shared implementation document correctly says an AWS deployment should run image compilation and FFmpeg in a CPU Fargate worker and expose it to AgentCore as a tool, while keeping CV out of Fargate.

## What the prototype does not implement

- no player detection, tracking, ReID, jersey identity, pose inference or ball tracking;
- no court calibration or homography;
- no calculation of Gravity, SFG/xFG, pressure, WindowRace or tactics;
- no true source-video frame timeline, cut handling, interpolation or temporal smoothing;
- no occurrence-aware freeze/rewind/resume composition;
- no audio preservation or synchronized narration;
- no visual label collision resolution, foreground occlusion/matting or dynamic camera compensation;
- no current-repository tool registration;
- no immutable RunBundle assembly, S3 conditional pointer publication, CloudFront proof or AgentCore runtime proof.

The demo MP4 is made by concatenating four static fixture PNGs for fixed durations with FFmpeg. It is not a tracked overlay on a game video. The implementation guide explicitly limits the package to R0 static output at [接口与部署手册.md:167](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/docs/%E6%8E%A5%E5%8F%A3%E4%B8%8E%E9%83%A8%E7%BD%B2%E6%89%8B%E5%86%8C.md:167) and identifies the missing production converter at [接口与部署手册.md:148](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/docs/%E6%8E%A5%E5%8F%A3%E4%B8%8E%E9%83%A8%E7%BD%B2%E6%89%8B%E5%86%8C.md:148).

## Test evidence: what “13/13” means

The source contains thirteen pytest items at [test_renderer.py:24](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tests/test_renderer.py:24) through [test_renderer.py:111](D:/Desktop/NBA%20AWS/conversations/conv-20261008-shared-overlay-reference/Broadcast_Telestrator_v0.1_AgentTool/tests/test_renderer.py:111), all driven by `illustrative_court.png`, `evidence_bundle.demo.json` and `agent_directive.demo.json`:

1. four phase layer counts are `[1, 5, 7, 9]`;
2. identical input yields identical SVG hash;
3. failed ClaimGate bundle is rejected;
4. unknown claim and unknown player are rejected;
5. cross-run anchor is rejected;
6. uncalibrated non-official percentage is rejected;
7. UNKNOWN anchor skips geometry rather than guessing;
8. null metric is not rendered;
9. scenario labeling and HTML escaping work;
10. court-foot coordinates cannot silently pass as pixels;
11. mismatched background size is rejected;
12. SVG and PNG files can be emitted when CairoSVG exists;
13. a synthetic local published bundle writes to staging and rejects missing/unsafe requests.

These tests do not open any of the five MOVs. They do not verify real player identity, footpoint accuracy, homography, tracking stability, event timing, route truth, metric truth, narration, FFmpeg composition or AWS.

The shared conversation reports `13 passed in 0.43s` in its generation environment. A fresh local run under the repository-mandated `D:\anaconda3\python.exe` produced:

```text
11 passed, 1 skipped, 1 failed
```

Both the Anaconda interpreter and default Python lack CairoSVG. The explicit PNG test skips when CairoSVG is absent; the wrapper integration test does not skip, so `render_broadcast_frame()` catches the CairoSVG import failure and returns `INVALID_REQUEST`, failing its expected `OK`. The pure SVG compiler/renderer and safety negatives passed. No dependency was installed during this read-only analysis.

This is a reproducibility gap in the package: dependencies are mentioned only in the README command and are not pinned in a requirements or lock file. It does not show that the SVG logic is broken, but the page's 13/13 result is not currently reproduced on this machine.

## Code-level risks beyond the stated source boundary

These points come from inspecting the attachment code rather than from the conversation prose:

1. `compile_directive()` automatically adds halo and beam layers for any selected focus player covered by a selected claim. The claim need not explicitly authorize those two primitives in `allowed_visuals`. Strict ClaimGate semantics should explicitly authorize focus primitives or expose a dedicated `highlightable_entity_refs` field.
2. The code permits up to six claims and five highlighted players, while its own prompt recommends one to three claims and one to two players. The current repository enforces at most four on-screen layer categories and two caption lines. Visual complexity should follow the current repository gate.
3. PNG generation is not atomic. `render_scene()` writes the SVG before importing CairoSVG; a missing dependency can leave a partial SVG in staging without a ledger, while the tool returns `INVALID_REQUEST`.
4. The renderer trusts the geometry embedded in an allowed visual once basic bounds are checked. It does not prove that polygon/path coordinates were produced by a valid current-cut homography.
5. `metric` accepts `source_kind=official` percentages without a separate calibration flag. That can be valid for a truly official percentage, but project policy still requires an exact official source join and prevents any proxy or relative score from being presented as an official probability.
6. The renderer's `LIMITS.layers=96` is a safety cap, not a readable broadcast cap. It is much looser than the current VisualSpec presentation policy.

## Compatibility with the current repository

The prototype is conceptually aligned but structurally incompatible with current production contracts.

| Area | Current repository | Attachment | Consequence |
|---|---|---|---|
| Claim status | `active/degraded/withdrawn` + `display_policy=show/hide` | `status=PASS` | direct compiler reuse rejects current claims |
| Claim visuals | `allowed_visuals` is a list of symbolic names; `visual_spec/spec.py` produces geometry | `allowed_visuals` contains final visual dictionaries | use current VisualSpec as geometry compiler; do not duplicate ClaimGate logic |
| Visual layers | `role_highlight`, `corridor`, `time_band`, `caption` | `zone`, `beam`, `link`, `route`, `halo`, `metric`, `caption` | add a thin rendering adapter or port primitives into the current renderer |
| StateRef | current `world_model.StateRef` has run/seg/source frame/source time/pts/builder version | attachment requires run/revision/seg/source frame/source time/cut | publication/sidecar adapter must supply immutable revision and cut identity |
| Player geometry | FrameState has pose ankle points but no bbox | halo can use footpoint; beam requires bbox | beam needs an evidence-backed image anchor sidecar or must withdraw |
| Timeline | current real VisualSpec already has four occurrences over a 23-second presentation | attachment only renders one frame/phase | reuse current occurrences; do not replace them with the demo ffconcat sequence |
| Existing overlay | `cv/render/overlay.py` still reads `tracks.jsonl`, `events.json` and team map directly | attachment claims published-only input | production overlay still needs no-bypass migration |

The current frozen `visual_spec.json` already carries `occ1` through `occ4`, with `role_highlight`, `corridor`, `time_band` and `caption` layers. A practical mapping is:

- `role_highlight` → halo; beam only when a same-frame evidence-backed bbox is present;
- `corridor.points_px + half_width_px` → a corridor polygon/zone plus center route;
- `time_band` → a neutral interval card or band, never a probability or ordering claim;
- `caption` → caption with its O/S badge and claim reference.

The shared prototype's separate `overlay_evidence_bundle.v1` should not become a second fact source. A renderer adapter should consume the current frozen VisualSpec and current Claim Graph, retain claim IDs and evidence refs, and emit a ledger.

## Constraints for selecting the golden possession

The best candidate is the clip with the strongest evidence, not necessarily the most dramatic result. It should satisfy all of these:

1. one stable broadcast-wide or half-court camera through the analysis window, with no replay or hard cut;
2. at least 2–3 seconds before T0 and enough footage after T0 for a short resume;
3. visible feet for the ball handler, intended receiver and the one or two relevant defenders;
4. reliable same-frame footpoints; bounding boxes if a light shaft is required;
5. a legible court region and a non-degenerate projection, or an explicitly labeled pixel-only degradation;
6. an observed prefix that supports the displayed path; post-T0 result must not enter decision-prefix ranking;
7. a claim that survives ClaimGate and evidence removal tests;
8. low risk of overlay covering the ball, jersey number, scoreboard or core body action;
9. a simple tactical relationship that can be explained with no more than four layer categories and two caption lines.

If identity remains uncertain, show track/role labels rather than player names. If H is unavailable, use pixel geometry and do not display feet/meters. If the current verdict is `indeterminate`, show the corridor and neutral time ranges and say the arrival ordering cannot be reliably determined; do not draw a “best route” or “defense is late” conclusion.

The five MOVs must be treated as five independent source timelines. The shared conversation itself warns that they contain different game moments and must not be concatenated as one continuous possession without evidence.

## Recommended reuse decision

Reuse:

- SVG primitives for halo, beam, zone, route/link, metric and caption;
- deterministic layer order and phase progression;
- exact-size background validation;
- ID-only Agent selection;
- fail-closed geometry handling;
- render ledger plus input/output hashes;
- negative unit tests.

Do not reuse unchanged:

- the demo EvidenceBundle as a production truth contract;
- fixture player IDs, route, proxy metric or court image;
- the standalone `compile_directive()` status vocabulary;
- the static ffconcat preview as a real-video result;
- its six-claim/five-player presentation limits;
- its local filesystem wrapper as proof of AgentCore/Fargate integration.

