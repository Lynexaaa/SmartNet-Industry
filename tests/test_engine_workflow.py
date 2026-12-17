from copy import deepcopy

import pytest
import pandas as pd

from decision_engine import Engine
from simulate import apply_s1, apply_s3, baseline_state


def _engine_with_history(path, mode="recommandation"):
    engine = Engine(mode=mode)
    engine.history_path = path
    return engine


def _assert_state_equal(actual, expected):
    pd.testing.assert_frame_equal(actual["rssi_matrix"], expected["rssi_matrix"])
    actual_without_rssi = {key: value for key, value in actual.items() if key != "rssi_matrix"}
    expected_without_rssi = {
        key: value for key, value in expected.items() if key != "rssi_matrix"
    }
    assert actual_without_rssi == expected_without_rssi


def test_recommendation_mode_does_not_apply(tmp_path):
    engine = _engine_with_history(tmp_path / "history.jsonl")
    state = apply_s1(baseline_state(seed=42))
    original = deepcopy(state)
    recommendation = next(
        item
        for item in engine.run_cycle(state)
        if item.function == "F1"
    )

    result = engine.valider(recommendation.id, "accepted", "technician")

    _assert_state_equal(state, original)
    _assert_state_equal(engine._state, original)
    assert not result["applied"]
    assert result["before"] == result["after"]
    assert recommendation.status == "accepted"


def test_simulation_changes_copy_only(tmp_path):
    engine = _engine_with_history(tmp_path / "history.jsonl", "simulation")
    state = apply_s1(baseline_state(seed=42))
    original = deepcopy(state)
    recommendation = next(
        item
        for item in engine.run_cycle(state)
        if item.function == "F1"
    )

    result = engine.valider(recommendation.id, "accepted", "technician")

    _assert_state_equal(state, original)
    _assert_state_equal(engine._state, original)
    assert result["applied"]
    assert result["state"]["comparison"]["metric"] == "load"
    assert result["before"]["AP-PROD"] != result["after"]["AP-PROD"]
    assert result["state_after"] != original


def test_f3_simulation_reports_failure_impact(tmp_path):
    engine = _engine_with_history(tmp_path / "history.jsonl", "simulation")
    state = apply_s3(baseline_state(seed=42))
    original = deepcopy(state)
    recommendations = engine.run_cycle(state)
    recommendation = next(
        item
        for item in recommendations
        if item.function == "F3"
        and item.action["proposal"].get("ap_propose")
    )

    result = engine.valider(recommendation.id, "accepted", "technician")

    _assert_state_equal(state, original)
    assert result["applied"]
    assert result["state"]["comparison"]["metric"] == "failure_impact"
    assert result["after"]["count"] == result["before"]["count"] - 1


def test_f4_simulation_compares_delivery_rate(tmp_path):
    engine = _engine_with_history(tmp_path / "history.jsonl", "simulation")
    state = apply_s1(baseline_state(seed=42))
    recommendation = next(
        item
        for item in engine.run_cycle(state)
        if item.function == "F4"
    )

    result = engine.valider(recommendation.id, "accepted", "technician")

    assert result["applied"]
    assert result["state"]["comparison"]["metric"] == "delivery_rate"
    assert set(result["before"]) == {"P0", "P1", "P2", "P3"}
    assert set(result["after"]) == {"P0", "P1", "P2", "P3"}


def test_history_records_each_decision_once(tmp_path):
    path = tmp_path / "history.jsonl"
    engine = _engine_with_history(path)
    state = apply_s1(baseline_state(seed=42))
    recommendations = engine.run_cycle(state)
    f1_rec = next(item for item in recommendations if item.function == "F1")
    f4_rec = next(item for item in recommendations if item.function == "F4")

    engine.valider(f1_rec.id, "accepted", "operator")
    engine.valider(f4_rec.id, "rejected", "operator")
    with pytest.raises(ValueError, match="already has a decision"):
        engine.valider(f1_rec.id, "accepted", "operator")

    lines = path.read_text(encoding="utf-8").splitlines()
    history = engine.historique()
    accepted = engine.historique({"decision": "accepted"})

    assert len(lines) == 2
    assert history["recommendation"].tolist() == [f1_rec.id, f4_rec.id]
    assert len(accepted) == 1
    assert accepted.iloc[0]["author"] == "operator"
