import pytest

from modules.f1_load import (
    clients_deplacables,
    detecter_congestion,
    indice_jain,
    proposer_reaffectation,
    score_charge,
)
from loaders import load_catalogue
from simulate import baseline_state


def test_score_charge_uses_configured_weights():
    score = score_charge(
        {
            "client_count": 5,
            "throughput_mbps": 45,
            "capacity_mbps": 90,
            "channel_utilisation": 0.5,
            "retransmission_rate": 0.5,
        }
    )

    assert score == pytest.approx(0.5)
    assert 0 <= score <= 1


def test_congestion_thresholds():
    state = {
        "aps": {
            "normal": {"load": 0.59},
            "attention": {"load": 0.60},
            "before_congestion": {"load": 0.79},
            "congestion": {"load": 0.80},
        }
    }

    assert detecter_congestion(state) == {
        "normal": "normal",
        "attention": "attention",
        "before_congestion": "attention",
        "congestion": "congestion",
    }


def test_movable_client_rules():
    state = baseline_state(seed=42)
    catalogue = load_catalogue().set_index("id")
    cameras = catalogue.loc[
        catalogue["ap"].eq("AP-PROD") & catalogue["type"].eq("camera")
    ].index.tolist()
    terminals = catalogue.loc[
        catalogue["ap"].eq("AP-PROD") & catalogue["type"].eq("terminal")
    ].index.tolist()
    state["simulation_time_s"] = 1000
    state["client_status"] = {
        cameras[0]: {"on_mission": True},
        cameras[1]: {"critical": True},
        terminals[0]: {"last_moved_at_s": 800},
    }

    movable = clients_deplacables(state, "AP-PROD")

    assert cameras[0] not in movable
    assert cameras[1] not in movable
    assert terminals[0] not in movable
    assert set(movable).issubset({*cameras, *terminals})
    assert all(
        catalogue.loc[client_id, "type"] in {"camera", "terminal"}
        for client_id in movable
    )


def test_reallocation_proposes_without_applying():
    state = baseline_state(seed=42)
    state["aps"]["AP-PROD"]["load"] = 0.85
    original_clients = list(state["aps"]["AP-PROD"]["clients"])

    result = proposer_reaffectation(state)

    assert result["propositions"]
    proposal = result["propositions"][0]
    assert proposal["ap_actuel"] == "AP-PROD"
    assert proposal["ap_propose"] == "AP-STOCK"
    assert proposal["load_apres"]["ap_propose"] <= 0.70
    assert "Variance" in proposal["justification"]
    assert state["aps"]["AP-PROD"]["clients"] == original_clients
    assert state["client_to_ap"][proposal["client"]] == "AP-PROD"


def test_no_solution_escalates_to_f4():
    state = baseline_state(seed=42)
    state["aps"]["AP-PROD"]["load"] = 0.85
    state["client_status"] = {
        client_id: {"critical": True}
        for client_id in state["aps"]["AP-PROD"]["clients"]
    }

    result = proposer_reaffectation(state)

    assert result["propositions"] == []
    assert result["alerte_technicien"]
    assert result["escalate_to_F4"] is True


def test_no_congestion_does_not_escalate_to_f4():
    result = proposer_reaffectation(baseline_state(seed=42))

    assert result["propositions"] == []
    assert result["escalate_to_F4"] is False


def test_jain_index_for_equal_loads():
    assert indice_jain([0.2, 0.2, 0.2]) == pytest.approx(1.0)
