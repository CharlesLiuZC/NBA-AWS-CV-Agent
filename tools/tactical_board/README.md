# SVG tactical board

`renderer.py` is a dependency-free, offline renderer for a single NBA half-court
view. It turns a JSON-like mapping into standalone SVG, so the result can be opened
directly in a browser or embedded in a report without a graphics runtime.

The court uses the repository convention from `cv.spatial`: `x=0..50` feet across
the baseline and `y=0..47` feet from the baseline toward half court. The renderer
draws the baseline, half-court line, paint, free-throw circle, restricted area,
three-point arc, backboard, and rim on a white background.

## Run the example

From the repository root:

```powershell
python -m tools.tactical_board.renderer `
  --input tools/tactical_board/schema.example.json `
  --output artifacts/tactical_board/example.svg
```

The same renderer has a deterministic built-in scene:

```powershell
python tools/tactical_board/renderer.py --demo --output artifacts/tactical_board/demo.svg
```

Run the lightweight smoke check with:

```powershell
python tools/tactical_board/smoke_test.py
```

For the first human-facing prototype, open [`interactive_board.html`](interactive_board.html)
directly in a browser. It intentionally starts in a sparse focus view: all five
offensive players, all five defensive players, the ball and one referee remain visible;
only one drive route, one open zone and one help-late cue are highlighted. The `SPACE`,
`ROUTE`, and `HELP` buttons and the decision-prefix slider reveal more information
without adding another agent or changing the underlying state.

## Input contract

The full example is in [`schema.example.json`](schema.example.json). The minimum
useful shape is:

```json
{
  "players": [
    {"id": "o1", "team": "offense", "position": [25, 9]}
  ],
  "officials": [
    {"id": "r1", "position": [5, 8]}
  ],
  "ball": {"position": [25, 9]},
  "arrows": [
    {"kind": "pass", "from": "o1", "to": [40, 24]}
  ],
  "spaces": [
    {"kind": "offense", "center": [34, 24], "rx": 6, "ry": 3}
  ],
  "gravity": {
    "expected": {"value": 1.8, "source": "official"},
    "actual": null,
    "proxy": {"value": 0.6, "source": "computed_proxy"}
  }
}
```

Players, officials, and the ball accept `position: [x, y]`, `court_xy_ft`, or an
explicit `court_xy_m` field. A trajectory is a list of the same point objects. Arrow
endpoints may be points or entity IDs; IDs resolve only when that entity has a valid
current position. `spaces` are Gaussian ellipse summaries and require an explicit
center plus `rx`/`ry` (or `sigma`/`radius`).

Optional `insights` records reproduce the information layer from the competition's
reference HUD without letting the renderer invent values:

```json
{
  "insights": [
    {"kind": "open_zone", "label": "OPEN_ZONE", "value": 1.34, "unit": "s", "source": "window_race", "anchor": [34, 24]},
    {"kind": "shot_q", "label": "SHOT_Q", "value": 0.62, "source": "official_xfg", "anchor": [25, 9]},
    {"kind": "help_late", "label": "HELP_LATE", "value": -0.4, "unit": "s", "source": "derived_window_race", "anchor": [28.5, 14]}
  ]
}
```

`OPEN_ZONE` is only meaningful when a WindowRace result passes its quality gate;
`SHOT_Q` must identify whether it is official xFG or a local proxy; and `HELP_LATE`
must reference the two arrival-time observations. The renderer displays the supplied
values and provenance but never calculates them.

`render_svg(scene, width=None, height=None)` is side-effect free. Use
`render_to_file(scene, path)` to write a UTF-8 SVG:

```python
from tools.tactical_board import render_to_file

render_to_file({"players": [{"id": "1", "position": [25, 9]}]}, "board.svg")
```

## Missing projections and evidence

`null`, `unknown`, `invalid`, and an explicit projection with `valid: false` are
withheld from the court. The entity is listed as `? ... unknown position` in the
panel, and trajectory segments stop at missing points. Arrows and Gaussian ellipses
whose endpoints/centers are unavailable are skipped and counted under `Skipped
geometry`. No default court coordinate is substituted. An explicit point outside
the 50x47-foot domain is withheld for the same reason.

The Gravity card always contains `expected`, `actual`, and `proxy`. Missing values
are shown as `-`; the renderer does not calculate one from another. Source labels
such as `official`, `derived`, `computed_proxy`, and `unknown` remain visible in the
card and legend so an explanatory proxy is not presented as an official metric.

## WorldState and AgentCore seam

The renderer is intentionally not the WorldState adapter. Production code should
call `tools.tactical_board.worldstate_adapter.build_tactical_board_state(...)` with a validated
`FrameState` and explicit `run_id`, `revision`, and `state_ref`. The adapter is the
only place that maps `PlayerState.court_xy`, ball observations, events, and official
metrics into this scene shape. Missing court projection stays `null`; pixel pose
points are never treated as feet.

The commentary Agent exposes the same published view through read-only tools in
`agent/commentator/tools/tactical_board.py`:

```text
get_tactical_state(run_id, revision, source_frame_index?)
render_tactical_board(run_id, revision, source_frame_index?, layers="focus")
get_route_slice(run_id, revision, t0, t1, player_id?)
get_space_field(run_id, revision, timestamp, team?)
get_pressure_timeline(run_id, revision, t0, t1, player_id)
```

Set `NBAWS_PUBLISHED_ROOT` to a local published RunBundle root for an integration
smoke test. The resolver reads only
`<root>/<run_id>/<revision>/tactical_board.json` (or the documented frame paths),
checks the embedded identity, and returns `NOT_AVAILABLE` when the root or version
is absent. It never falls back to `bus/default`, fixtures, or the demo scene and it
never writes an artifact. In production this resolver is the replacement seam for
an S3/AgentCore Gateway reader; the tool names and response envelope stay stable.
