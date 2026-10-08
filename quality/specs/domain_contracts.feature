# language: en
Feature: Core evidence decisions execute as domain behavior
  These scenarios construct domain inputs and assert product outcomes directly.
  They do not route through a pre-existing pytest node adapter.

  @domain @future_isolation
  Scenario: domain_future_event a future event is absent from an as-of state
    Given a synthetic frame at 10 seconds
    And an event at 11.5 seconds
    When the FrameState builder reads the decision prefix
    Then the future event is absent from the FrameState

  @domain @unknown_preservation
  Scenario: domain_unknown_possession missing possession evidence stays unknown
    Given a player observation without possession evidence
    When the FrameState builder creates schema v2
    Then possession state is unknown rather than false

  @domain @pointer_cas
  Scenario: domain_pointer_cas a stale ETag cannot overwrite the current pointer
    Given a current pointer at revision r0001
    And a stale pointer ETag
    When an update to revision r0002 is attempted
    Then the pointer update is rejected
    And the current pointer remains revision r0001

  @domain @claim_withdrawal @synthetic
  Scenario: domain_claim_withdrawal withdrawn corridor claims cannot be displayed
    Given a synthetic active claim with corridor defender evidence
    When the corridor defender evidence is removed
    Then the dependent scenario claim is withdrawn
    And no withdrawn claim remains displayable
