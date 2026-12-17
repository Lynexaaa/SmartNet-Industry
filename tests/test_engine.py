from decision_engine import Engine, Recommendation
from simulate import apply_s1, apply_s3, baseline_state


def test_baseline_cycle_has_no_congestion_recommendations():
    engine = Engine()

    recommendations = engine.run_cycle(baseline_state(seed=42))

    assert engine.env.now == engine.params["monitoring_period_s"]
    assert engine.findings["F1"]["congested_aps"] == []
    assert not engine.findings["F4"]["congested"]
    assert recommendations == []


def test_s1_state_yields_an_f1_recommendation():
    engine = Engine()

    recommendations = engine.run_cycle(apply_s1(baseline_state(seed=42)))

    assert engine.findings["F1"]["congested_aps"] == ["AP-PROD"]
    assert any(item.function == "F1" for item in recommendations)


def test_s3_state_yields_an_f3_recommendation():
    engine = Engine()

    recommendations = engine.run_cycle(apply_s3(baseline_state(seed=42)))

    assert engine.findings["F3"]["failed_nodes"] == ["AP-STOCK"]
    assert any(item.function == "F3" for item in recommendations)


def test_recommendations_have_required_fields_and_justifications():
    engine = Engine()
    recommendations = engine.run_cycle(apply_s1(baseline_state(seed=42)))

    assert recommendations
    assert all(isinstance(item, Recommendation) for item in recommendations)
    assert all(item.id and item.function in {"F1", "F2", "F3", "F4"} for item in recommendations)
    assert all(item.justification.strip() for item in recommendations)
    assert all(item.status == "pending" for item in recommendations)
    assert all(item.timestamp == engine.env.now for item in recommendations)


def test_technology_recommendation_calls_f2_on_demand():
    engine = Engine()
    profile = engine.params["f2"]["reference_profiles"]["sensor"].copy()

    result = engine.recommander_technologie(profile)

    assert result["classement"]
    assert engine.knowledge_base["history"][-1]["phase"] == "F2"
