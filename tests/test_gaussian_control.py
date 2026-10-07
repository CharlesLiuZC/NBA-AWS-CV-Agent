from world_model.gaussian_control import GaussianConfig, PlayerVector, derive_space_control, summarize_player


def test_gaussian_uses_velocity_direction_and_rejects_unknown():
    summary = summarize_player(
        PlayerVector("p1", "HOU", (10.0, 10.0), velocity_ft_s=(4.0, 0.0), confidence=0.8)
    )
    assert summary is not None
    assert summary.mu_ft[0] > 10.0
    assert summary.sigma_parallel_ft > summary.sigma_lateral_ft
    stationary = summarize_player(PlayerVector("p-heading", "HOU", (10.0, 10.0), facing_deg=90.0))
    assert stationary is not None and stationary.mu_ft == (10.0, 10.0)
    assert summarize_player(PlayerVector("p2", "unknown", (10.0, 10.0))) is None


def test_derived_field_is_not_probability_or_official_gravity():
    result = derive_space_control(
        [
            PlayerVector("h", "HOU", (10.0, 10.0), velocity_ft_s=(2.0, 0.0)),
            PlayerVector("d", "DAL", (30.0, 10.0), velocity_ft_s=(-2.0, 0.0)),
            PlayerVector("missing", "HOU", None),
        ],
        [[(10.0, 10.0), (30.0, 10.0)]],
        config=GaussianConfig(),
    )
    assert result["status"] == "derived"
    assert result["is_probability"] is False
    assert result["official_metric"] is None
    assert result["unknown_entities"] == ["missing"]
    assert -1.0 <= result["field"][0][0] <= 1.0
