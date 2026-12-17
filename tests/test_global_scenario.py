from run_global_scenario import build_output


def test_global_scenario_is_complete_and_deterministic():
    first = build_output(seed=42)
    second = build_output(seed=42)

    assert first == second
    assert all(f"## {step})" in first for step in range(1, 6))
    assert "F2 recommends" in first
    assert "DSCP EF (46)" in first
    assert "WMM AC_VO" in first
    assert "F1 recomputes loads after simulated recovery" in first
    assert "Video degraded first: True" in first
