import pytest

from loaders import load_catalogue, load_topologie
from modules.f3_failure import (
    analyser_impact,
    construire_graphe,
    proposer_reprise,
)
from simulate import baseline_state


@pytest.fixture
def graph():
    return construire_graphe(load_topologie(), load_catalogue())


def test_failed_ap_impact_lists_equipment_disconnected_from_server(graph):
    impactes = analyser_impact(graph, "AP-STOCK")

    assert {item["id"] for item in impactes} == {
        "STOCK-MACH-01",
        "STOCK-MACH-02",
        "STOCK-AGV-01",
        "STOCK-AGV-02",
        "STOCK-CAM-01",
        "STOCK-TERM-01",
    }


def test_wired_server_is_never_reconnected_over_wifi():
    result = proposer_reprise(baseline_state(seed=42), ["SRV-01"])

    assert result["propositions"][0]["ap_propose"] is None
    assert result["propositions"][0]["statut"] == (
        "non récupérable, intervention requise"
    )
    assert result["escalate_to_F4"] is True


def test_ap_without_valid_alternative_is_non_recoverable():
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-PROD"] = "down"
    state["aps"]["AP-PROD"]["status"] = "down"
    state["access_point_status"]["AP-SUP"] = "down"
    state["aps"]["AP-SUP"]["status"] = "down"

    result = proposer_reprise(state, ["STOCK-MACH-01"])

    proposal = result["propositions"][0]
    assert proposal["statut"] == "non récupérable, intervention requise"
    assert proposal["ap_propose"] is None
    assert result["alerte_technicien"]
    assert result["f4_action"] == "cap_P3"


def test_candidate_with_failed_wired_uplink_is_rejected():
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    state["rssi_matrix"].loc["STOCK-MACH-01", "AP-PROD"] = -60
    state["rssi_matrix"].loc["STOCK-MACH-01", "AP-SUP"] = -100
    state["link_states"]["SW-CORE:Gi1/0/1->AP-PROD"] = "down"

    result = proposer_reprise(state, ["STOCK-MACH-01"])

    assert result["propositions"][0]["ap_propose"] is None


def test_critical_equipment_is_proposed_first():
    result = proposer_reprise(
        baseline_state(seed=42),
        ["PROD-CAM-01", "PROD-MACH-01"],
    )

    assert [item["equipement"] for item in result["propositions"]] == [
        "PROD-MACH-01",
        "PROD-CAM-01",
    ]


def test_valid_alternative_proposes_reconnection_and_metrics():
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    state["rssi_matrix"].loc["STOCK-MACH-01", "AP-PROD"] = -60
    state["rssi_matrix"].loc["STOCK-MACH-01", "AP-SUP"] = -100
    state["mttd_s"] = 20

    result = proposer_reprise(state, ["STOCK-MACH-01"])
    proposal = result["propositions"][0]

    assert proposal["statut"] == "reconnexion proposée"
    assert proposal["ap_propose"] == "AP-PROD"
    assert proposal["ssid_propose"] == "INDUSTRIE-PROD"
    assert proposal["vlan_propose"] == 10
    assert proposal["charge_apres"] <= 0.85
    assert proposal["candidats"] == [
        {
            "ap": "AP-PROD",
            "rssi_dbm": -60,
            "charge_apres": proposal["charge_apres"],
            "clients_apres": 11,
        }
    ]
    assert result["metrics"]["mttr_s"] == 35
    assert result["metrics"]["pourcentage_recupere"] == 100


def test_load_above_80_percent_requests_f1_rebalancing(monkeypatch):
    from modules import f3_failure

    monkeypatch.setattr(f3_failure, "score_charge", lambda ap: 0.82)
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    state["rssi_matrix"].loc["STOCK-MACH-01", "AP-PROD"] = -60

    result = proposer_reprise(state, ["STOCK-MACH-01"])

    assert result["propositions"][0]["charge_apres"] == 0.82
    assert result["propositions"][0]["rebalancer_f1"] is True


def test_five_clients_are_projected_cumulatively_on_ap_prod():
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    clients = [
        "STOCK-MACH-01",
        "STOCK-MACH-02",
        "STOCK-AGV-01",
        "STOCK-AGV-02",
        "STOCK-CAM-01",
    ]
    for client in clients:
        state["rssi_matrix"].loc[client, "AP-PROD"] = -60
        state["rssi_matrix"].loc[client, "AP-SUP"] = -100

    result = proposer_reprise(state, clients)
    proposals = result["propositions"]
    loads = [item["charge_apres"] for item in proposals]

    assert all(item["ap_propose"] == "AP-PROD" for item in proposals)
    assert [item["clients_apres"] for item in proposals] == [11, 12, 13, 14, 15]
    assert [item["surcharge_clients"] for item in proposals] == [
        False,
        False,
        True,
        True,
        True,
    ]
    assert all(before < after for before, after in zip(loads, loads[1:]))


def test_strongest_rssi_candidate_wins_over_lower_load(monkeypatch):
    from modules import f3_failure

    monkeypatch.setattr(
        f3_failure,
        "score_charge",
        lambda ap: 0.50 if ap["client_count"] == 11 else 0.82,
    )
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    state["rssi_matrix"].loc["STOCK-AGV-02", "AP-PROD"] = -70
    state["rssi_matrix"].loc["STOCK-AGV-02", "AP-SUP"] = -60

    proposal = proposer_reprise(state, ["STOCK-AGV-02"])["propositions"][0]

    assert proposal["ap_propose"] == "AP-SUP"
    assert [candidate["rssi_dbm"] for candidate in proposal["candidats"]] == [
        -70,
        -60,
    ]
    assert proposal["charge_apres"] == 0.82


def test_equal_rssi_uses_lower_projected_load(monkeypatch):
    from modules import f3_failure

    monkeypatch.setattr(
        f3_failure,
        "score_charge",
        lambda ap: 0.70 if ap["client_count"] == 11 else 0.30,
    )
    state = baseline_state(seed=42)
    state["access_point_status"]["AP-STOCK"] = "down"
    state["aps"]["AP-STOCK"]["status"] = "down"
    state["rssi_matrix"].loc["STOCK-AGV-02", "AP-PROD"] = -60
    state["rssi_matrix"].loc["STOCK-AGV-02", "AP-SUP"] = -60

    proposal = proposer_reprise(state, ["STOCK-AGV-02"])["propositions"][0]

    assert proposal["ap_propose"] == "AP-SUP"
    assert proposal["charge_apres"] == 0.30
