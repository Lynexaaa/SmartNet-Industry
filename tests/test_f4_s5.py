import pytest

from modules.f4_priority import simuler_file


@pytest.fixture(scope="module")
def s5_results():
    return simuler_file(seed=42)


def test_priority_delivers_all_alarms(s5_results):
    priority = s5_results["priority"]
    alarm = s5_results["metadata"]["alarm_metrics"]["priority"]
    target_ms = s5_results["metadata"]["latency_target_ms"]

    assert priority["P0"]["delivery_rate"] == 1.0
    assert alarm["served_first"] is True
    assert alarm["max_delay_ms"] <= target_ms
    assert s5_results["metadata"]["alarm_served_first_within_100ms"] is True


def test_priority_meets_p1_latency_target(s5_results):
    assert s5_results["priority"]["P1"]["mean_delay_ms"] <= 100


def test_p3_loss_exceeds_p0_and_p1(s5_results):
    priority = s5_results["priority"]

    assert priority["P3"]["loss_rate"] > priority["P0"]["loss_rate"]
    assert priority["P3"]["loss_rate"] > priority["P1"]["loss_rate"]
    assert s5_results["metadata"]["video_degraded_first"] is True


def test_s5_promotes_alarm_zone_cameras(s5_results):
    metadata = s5_results["metadata"]

    assert metadata["promoted_cameras"] == ["STOCK-CAM-01"]
    assert metadata["promotion_duration_s"] == 600
    assert metadata["congested"] is True


def test_same_seed_repeats_results(s5_results):
    assert simuler_file(seed=42) == s5_results


def test_s5_accepts_display_parameter_overrides():
    result = simuler_file(
        seed=42,
        capacity_mbps=25,
        p0_cap_percent=8,
    )

    assert result["metadata"]["capacity_mbps"] == 25
    assert result["metadata"]["p0_cap_percent"] == 8
    assert result["priority"]["P0"]["delivery_rate"] == 1.0
