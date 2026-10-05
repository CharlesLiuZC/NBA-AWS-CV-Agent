# Conversation log — integration geometry scan

## Turn 1

### Input

Parent delegated a read-only evidence scan for the user's request that court coordinates, ball coordinates, official metrics, PlayerAgent, and possession gates are incomplete. Scope: read `world_model/schema.py`, `state_builder.py`, relevant `cv/spatial` and `cv/rtchain` tracks and state writers; inspect latest `court_v2/27` versus legacy 48-point mapping, NBA/FIBA/free-throw/full/half transforms, and timing/frame/segment/track namespaces; inspect small existing artifacts under `artifacts/runs/20261002-164143-0362da728ad6`; read relevant latest `Handoff+对话记录.md` entries; verify the rehearsal MP4 with `Test-Path` only. Do not edit production code, delete files, train, run the full video, access cloud/models/APIs/credentials, or read other conversation logs. First perform a side-effect scan. Produce self-contained evidence with HEAD, source hashes, 5–10 exact path:line citations, root causes, implementable interfaces, a minimal geometry Gate, and uncertainties. Write notes only to this conversation's log and report findings to the coordinating agents.

### Actions

- Read-only repository inventory, `AGENTS.md`, `docs/CHAMPION_ROADMAP.md`, the five-day handbook, and the CV Agent transcript.
- Recorded that the worktree already contains many unrelated modifications and deletions; no files were changed by this task.

### Output

In progress.

## Turn 1 — evidence addendum (observed 2026-10-05 04:42 +0800)

### Read-only checks and evidence

- Side-effect scan found output writers in `world_model/state_builder.py`, `world_model/graph_builder.py`, `world_model/attention_cone.py`, `world_model/ball_possession.py`, `cv/rtchain/writers/jsonl_writer.py`, and `cv/identity/team_assign.py`; `cv/metrics/official_adapter.py` uses `urllib.request.urlopen`; `ball_possession.py` creates/unlinks temporary JPEGs. No production module, test, model, network, cloud, or credential was executed/read.
- HEAD: `708472928d3cd740e42604cae156ca4e3197a788`; observed at `2026-10-05T04:42:56.8630433+08:00`.
- Current rehearsal MP4 exists by `Test-Path`: `videos/NBA常规赛_独行侠vs火箭中文解说全场回放_1080P.mp4`, 2,363,175,097 bytes, last write `2026-10-05T04:04:32.9890967+08:00`. No download was performed. Current existence supersedes the stale disappearance note in `Handoff+对话记录.md:954` for this filesystem observation.
- Current spatial artifacts exist: `_annot/spatial/court_v2.pt` SHA256 `BAFB4320040C0E38933F4A6D49FC307EE6D5114CFE28B7CC4BD66943C53F4A50`; `_annot/spatial/court_v2_table.json` SHA256 `5693F5C0EDC2D2E535B790F773E4020776A47BB46FE8C3E794F09FEBC8EA01C6`; legacy `_annot/spatial/court_kpt.pt` SHA256 `68E5FAF5FB5388CF83477238ABE22E9824A69FB33A4CF34F79AB61858F410064`.

### Current source conclusion

`world_model/state_builder.py:44-51` groups only by raw `t` and opens `worldstate.jsonl` for writing. `:67-79` computes pixel velocity and builds `PlayerState` without `court_xy`; `:84-88` creates `FrameState` with `BallState(possessor=None, source="cv_track")`, no calibration input, and no official metrics join. The spatial projection API is isolated in `cv/spatial/alignment.py:98-134`; event filtering calls it at `cv/events/court_filter.py:48-65`, but no WorldState writer consumes the returned `CourtProjection`. Therefore court_xy never joins the builder.

The schema declares `BallState.xy` as court feet (`world_model/schema.py:26-32`) and pose points as image pixels (`:35-37`), while `PlayerState.court_xy` is optional feet (`:70-81`). That contract is not enforced: `world_model/ball_possession.py:96-119` writes orange blob pixel centers into `ball.xy`, source `orange_blob`, and sets a boolean possession only after a three-frame vote; no H/court projection, z/air state, ball velocity, or freshness is added. `world_model/player_agent.py:32-71` computes all distances in pixels and hard-codes `ball_nearby=None`; `:74-99` returns `hold=1.0` whenever possession is false. Its CLI reads graph JSONL directly (`:109-121`) and has no geometry/possession Gate.

The post-processing outputs are structurally present but geometrically uncalibrated: the 742-row sample has 4,468 player records; base `worldstate.jsonl` has `court_xy=0/4468`, `ball.xy=0/742`, possession true `0`, and `official_stats.source="none"` `742/742`. `worldstate_cone.jsonl` has 4,460 attention cones; `worldstate_graph.jsonl` has 18,050 edges, 4,197 pressure scores and 2,885 gravity proxies, but its edge distance is `dist_px` (sample first edge `383.3`) and all player court_xy remain null. `worldstate_ball.jsonl` has `ball.xy=593/742`, possessor `742/742`, possession true flags `493`, but sample `[109.5,707.4]` and `source="orange_blob"` are image pixels. All artifacts span `t=3249.98..3399.824`, source frames `324998..339982`, 7 `seg_id` values; 47 bare track IDs recur across multiple segments, so stripping seg is materially ambiguous.

The rtchain contract explicitly scopes IDs to `(seg_id,track_id)` (`cv/rtchain/contracts.py:23-43`), while `pipeline.py:120-145` resets the segment and writes `seg_id` to tracks. `state_builder.py:68-82` matches prior players by bare `id` and converts event actors `[seg,id]` to `track_<id>`, dropping segment. It also attaches events in a future-inclusive ±2 s window (`:80-83`). `meta.json:21-54` reports 742 frames, capture p50/p95 `469/860ms`, and `queue.dropped=507`; `pipeline.py:139-143` nevertheless writes `stale=False` for every player even though StateStore has a 500ms freshness concept.

### 27 versus legacy 48 and transforms

- Latest executable v2 is 27 points (`tools/court_v2/kpt_spec.py:15-48`, self-check `:162-172`). New→old W48 compatibility indices are `0→27,1→32,2→5,3→0,4→28,5→31,6→24,7→25,8→19,9→1,10→4,11→7,12→8,13→13,14→29,15→30,16→21,17→23,18→22,19→9,20→11,21→2,22→3,23→10,24→15,25→14,26→16`; flip partners are explicit in `SPEC`.
- `NBA_W` (`tools/court_v2/kpt_spec.py:50-57`) is full-court feet, corner origin, x=[0,50], y=[0,94], 27 points including four corners and midline; `FIBA_W` (`:59-67`) is full-court metres x=[0,15], y=[0,28]. `world_centered()` subtracts `(25,47)` NBA or `(7.5,14)` FIBA (`:77-82`).
- Legacy runtime `cv/spatial/court_model.py:2-27` and `cv/spatial/keypoint_map.py:24-56` are half-court feet, left near baseline corner, x=[0,50], y=[0,47], basket `(25,5.25)`; only 15 legacy W48 indices have semantic coordinates, the other 33 are ambiguous (`skills/cvat-rescue/scripts/court48.py:2-8,13-29`). `cv/spatial/calibrator.py:121-172` still consumes `[N,48,3]` and the legacy map, with RANSAC in feet. `court_to_metrics_xy()` only flips x for offense_side right (`:296-301`), with no full-court/half-court or ft/m conversion.
- Existing `court_v2.pt` and table are artifacts, not a WorldState integration: `cv/scripts/detect_events.py:39,54-66` defaults to legacy `court_kpt.pt` and `CourtCalibrator`; its projection is only used by `court_filter.py` to filter/zone pose events (`:48-65`) and is not persisted into each player state. The latest Handoff says solver-v2 recomputation remains unexecuted (`Handoff+对话记录.md:969-982`); the older 25-point roadmap text is stale compared with the 27-point executable table.

### Proposed adapter and minimal Gate (proposal, not current implementation)

Keep production v0 files unchanged and add a pure offline compatibility adapter between `FrameRecord`/raw events and WorldState v2. Minimum explicit interfaces:

1. `adapt_frame_record(rec, manifest, calibration_timeline, event_index) -> WorldState`: require `{run_id,source_frame_index,source_video_seconds,seg_id}`; preserve image pose points; resolve player `EntityRef=(run_id,seg_id,track_id,player_id|null)`; project foot/ball points only through a same-segment `CalibrationTimeline` entry with `quality in {ok,edge}`, `age_s<=max_dt`, positive homography w, and `in_court`/margin evidence.
2. `adapt_spatial(image_px, calibration, court_spec) -> {canonical_xy_m|null, raw_xy_ft|null, source_space, unit, origin, axis, H_id, quality, age_s, seg_id, missing_reason}`; canonical target should be full-court metres with explicit NBA/FIBA template and origin/axis, while legacy half-ft is provenance only. `court_end`/axis/H unknown means canonical null, never an inferred flip.
3. `adapt_ball(observation) -> {visibility, ground_xy_m|null, projected_xy_m|null, z_state, z_est_m|null, vx/vy|null, possessor_ref|null, source_kind, confidence, missing_reason}`; orange blob alone is image evidence and must not fill ground/projected court coordinates or `z_state=observed`.
4. `adapt_metrics(metric, event_index, manifest) -> typed metric`: official API/shot sequence currently has no timestamp/player anchor (`cv/metrics/official_adapter.py:6-19`) and `align_shots` is a sliding sequence matcher (`:126-174`) returning `event=None`; require explicit `official_event_id`, join status/candidates, units/method, and leave unmatched/ambiguous metrics null.
5. `build_local_observation` must consume only an as-of, actor-masked state. Before any PlayerAgent decision, require geometry/ball/possession evidence statuses and freshness; if absent, return `unknown/hold` fallback with reason instead of a calibrated action probability. This is a Gate around the existing PlayerAgent, not a claim that PlayerAgent is accepted.

Minimal geometry Gate for one run: (a) run/frame/seg refs present and source frame index preserved; (b) valid H template and timeline same-seg nearest timestamp within configured bound; (c) homography positive-w, reprojection quality `ok` or explicit `edge`, in-court/margin and point-level mask retained; (d) at least four mapped points for H, with legacy 48 mapped-point status or v2 27 semantic model named; (e) canonical full-court coordinate unit/origin/axis declared; (f) player foot and ball ground/projected coordinates are separate fields; (g) no future event leakage, stale state blocked, and possession requires ball-to-player evidence; (h) official metric joins carry explicit event identity and status. A run fails the strong Gate if `court_xy` or ball coordinates are populated without these provenance/quality fields.

### Uncertainties and validation limits

- No production module was run and no test was executed; all counts above are read-only parsing of the existing small run bundle.
- The 27→legacy48 list is the latest source compatibility table, but Handoff history documents old model index semantics as misaligned; do not assume old `court_kpt.pt` predictions are semantically valid merely because an index map exists.
- Current MP4 existence is local filesystem evidence; `Handoff+对话记录.md:954` records a prior disappearance/OSS recovery, so provenance should remain in RunMeta.
- `worldstate_ball.jsonl` possession flags are detector output, not an accepted gate; no z/airborne distinction, homography join, or official metrics join is currently evidenced.
