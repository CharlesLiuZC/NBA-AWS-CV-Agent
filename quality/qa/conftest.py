def pytest_configure(config):
    for marker in (
        "domain", "future_isolation", "state_builder", "window_race",
        "unknown_preservation", "world_state", "claim_withdrawal",
        "pointer_cas", "publish", "synthetic",
    ):
        config.addinivalue_line("markers", f"{marker}: quality behavior contract tag")
