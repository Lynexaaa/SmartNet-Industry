from copy import deepcopy

import pandas as pd

from loaders import load_catalogue
from simulate import (
    apply_s1,
    apply_s2,
    apply_s3,
    apply_s4,
    apply_s5,
    baseline_state,
    rssi,
)


def _without_rssi(state):
    return {key: value for key, value in state.items() if key != "rssi_matrix"}


def test_seeded_baseline_state_is_reproducible():
    first = baseline_state(seed=42)
    second = baseline_state(seed=42)

    assert _without_rssi(first) == _without_rssi(second)
    pd.testing.assert_frame_equal(first["rssi_matrix"], second["rssi_matrix"])
    assert first["seed"] == 42
    assert set(first["link_states"].values()) == {"up"}
    assert first["rssi_matrix"].shape == (22, 3)


def test_rssi_calibrates_at_ap_radius():
    clients = pd.DataFrame([{"id": "edge-client", "x_m": 35, "y_m": 0}])
    access_points = pd.DataFrame(
        [{"id": "AP-PROD", "x_m": 0, "y_m": 0, "radius_m": 35}]
    )

    signal = rssi(clients, access_points, seed=42).loc["edge-client", "AP-PROD"]

    assert abs(signal - (-70)) <= 5


def test_movable_clients_in_overlap():
    state = baseline_state(seed=42)
    catalogue = load_catalogue()
    candidates = catalogue.loc[
        catalogue["zone"].eq("production")
        & catalogue["ap"].eq("AP-PROD")
        & catalogue["type"].isin(["camera", "terminal"])
    ]

    cross_ap_rssi = state["rssi_matrix"].loc[candidates["id"], "AP-STOCK"]

    assert int((cross_ap_rssi >= -70).sum()) >= 3
    own_ap_rssi = [
        state["rssi_matrix"].loc[row.id, row.ap]
        for row in catalogue.loc[catalogue["mode_acces"].eq("wifi")].itertuples()
    ]
    assert min(own_ap_rssi) >= -70


def test_s1_exceeds_ap_congestion_threshold():
    baseline = baseline_state(seed=42)
    baseline_ap1 = baseline["aps"]["AP-PROD"]["load"]

    after_s1 = apply_s1(baseline)

    assert 0.50 <= baseline_ap1 <= 0.60
    assert after_s1["aps"]["AP-PROD"]["load"] > 0.80
    assert len(
        [
            event
            for event in after_s1["scenario_events"]
            if event["scenario"] == "S1"
        ][0]["equipment_ids"]
    ) == 4
    assert baseline["aps"]["AP-PROD"]["load"] == baseline_ap1


def test_scenario_injectors_preserve_input():
    for injector in (apply_s1, apply_s2, apply_s3, apply_s4, apply_s5):
        state = baseline_state(seed=42)
        snapshot = deepcopy(state)

        changed = injector(state)

        assert changed is not state
        assert _without_rssi(state) == _without_rssi(snapshot)
        pd.testing.assert_frame_equal(state["rssi_matrix"], snapshot["rssi_matrix"])


def test_failure_scenarios_use_topology():
    baseline = baseline_state(seed=42)

    failed_ap = apply_s3(baseline)
    assert failed_ap["aps"]["AP-STOCK"]["status"] == "down"
    assert failed_ap["aps"]["AP-STOCK"]["client_count"] == 0
    assert sum(value == "down" for value in failed_ap["link_states"].values()) == 7

    failed_server_link = apply_s4(baseline)
    server_failure = [
        event
        for event in failed_server_link["scenario_events"]
        if event["scenario"] == "S4"
    ][0]
    assert server_failure["source"] == "SW-CORE"
    assert server_failure["destination"] == "SRV-01"
    assert server_failure["switch_port"] == "Gi1/0/6"

    alarm_state = apply_s5(baseline)
    assert alarm_state["traffic_per_class"]["P0"] > 0
    assert alarm_state["aps"]["AP-PROD"]["channel_utilisation"] == 1.0
    assert alarm_state["aps"]["AP-PROD"]["load"] > 0.80
