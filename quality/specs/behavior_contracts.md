# Evidence behavior contracts

This file keeps reviewer-facing context next to the executable slice. Only the
fenced JSON below is compiled. The prose is not treated as a formal step.

```quality-spec
{
  "schema_version": "quality-spec/v1",
  "id": "evidence_behavior",
  "title": "Evidence behavior remains conservative",
  "description": "The quality slice checks decisions that must abstain, isolate future evidence, or withdraw after evidence changes.",
  "feature": "evidence_behavior.feature",
  "language": "en",
  "cases": [
    {
      "id": "future_state_asof",
      "name": "future events are absent from an as-of FrameState",
      "contract": "future_isolation",
      "pytest_node": "tests/test_state_builder_asof.py::test_future_event_not_mounted",
      "tags": ["@future_isolation", "@state_builder"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    },
    {
      "id": "future_window_race",
      "name": "post-T0 frames cannot change the WindowRace envelope",
      "contract": "future_isolation",
      "pytest_node": "tests/test_window_race.py::test_future_isolation_post_t0_irrelevant",
      "tags": ["@future_isolation", "@window_race"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    },
    {
      "id": "unknown_possession",
      "name": "missing possession evidence remains unknown",
      "contract": "unknown_preservation",
      "pytest_node": "tests/test_schema_v2.py::test_v2_possession_state_enum_and_unknown_not_flattened",
      "tags": ["@unknown_preservation", "@world_state"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    },
    {
      "id": "withdraw_corridor",
      "name": "removing corridor evidence withdraws the verdict",
      "contract": "claim_withdrawal",
      "pytest_node": "tests/test_window_race.py::test_withdrawal_on_corridor_evidence_removal",
      "tags": ["@claim_withdrawal", "@window_race"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    },
    {
      "id": "withdraw_assumption",
      "name": "wider assumptions withdraw a robust-open claim",
      "contract": "claim_withdrawal",
      "pytest_node": "tests/test_window_race.py::test_withdrawal_on_assumption_perturbation",
      "tags": ["@claim_withdrawal", "@window_race"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    },
    {
      "id": "withdraw_claim_graph_synthetic",
      "name": "synthetic corridor removal withdraws only dependent claims",
      "description": "This case is explicitly synthetic and does not stand in for the absent frozen episode bundle.",
      "contract": "claim_withdrawal",
      "pytest_node": "tests/quality/test_claim_withdrawal_synthetic.py::test_synthetic_corridor_removal_withdraws_only_dependent_claims",
      "tags": ["@claim_withdrawal", "@synthetic"],
      "steps": [
        {"keyword": "Given", "binding": "node_declared", "text": "the pytest node \"{pytest_node}\" is declared"},
        {"keyword": "When", "binding": "node_executed", "text": "the pytest node is executed"},
        {"keyword": "Then", "binding": "node_passes", "text": "the pytest node passes without skips"}
      ]
    }
  ]
}
```
