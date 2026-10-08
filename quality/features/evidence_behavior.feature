# language: en
Feature: Evidence behavior remains conservative
  The quality slice checks decisions that must abstain, isolate future evidence, or withdraw after evidence changes.

  @future_isolation @state_builder
  Scenario: future_state_asof future events are absent from an as-of FrameState
    Given the pytest node "tests/test_state_builder_asof.py::test_future_event_not_mounted" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @future_isolation @window_race
  Scenario: future_window_race post-T0 frames cannot change the WindowRace envelope
    Given the pytest node "tests/test_window_race.py::test_future_isolation_post_t0_irrelevant" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @unknown_preservation @world_state
  Scenario: unknown_possession missing possession evidence remains unknown
    Given the pytest node "tests/test_schema_v2.py::test_v2_possession_state_enum_and_unknown_not_flattened" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @claim_withdrawal @window_race
  Scenario: withdraw_corridor removing corridor evidence withdraws the verdict
    Given the pytest node "tests/test_window_race.py::test_withdrawal_on_corridor_evidence_removal" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @claim_withdrawal @window_race
  Scenario: withdraw_assumption wider assumptions withdraw a robust-open claim
    Given the pytest node "tests/test_window_race.py::test_withdrawal_on_assumption_perturbation" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @claim_withdrawal @synthetic
  Scenario: withdraw_claim_graph_synthetic synthetic corridor removal withdraws only dependent claims
    Given the pytest node "tests/quality/test_claim_withdrawal_synthetic.py::test_synthetic_corridor_removal_withdraws_only_dependent_claims" is declared
    When the pytest node is executed
    Then the pytest node passes without skips
