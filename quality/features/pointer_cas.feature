# language: en
Feature: Published pointer uses compare-and-swap
  The current pointer accepts the expected ETag and rejects stale or duplicate conditional writes without changing live bytes.

  @pointer_cas @publish
  Scenario: pointer_first_create first conditional create succeeds
    Given the pytest node "tests/test_pointer.py::test_create_first_write_succeeds_and_reads_back" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @pointer_cas @publish
  Scenario: pointer_stale_conflict stale writes are rejected without overwrite
    Given the pytest node "tests/test_pointer.py::test_conflict_rejects_silent_overwrite" is declared
    When the pytest node is executed
    Then the pytest node passes without skips

  @pointer_cas @publish
  Scenario: pointer_expected_update the expected ETag permits an update
    Given the pytest node "tests/test_pointer.py::test_get_and_conditional_update_with_expected_etag" is declared
    When the pytest node is executed
    Then the pytest node passes without skips
