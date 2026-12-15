from copy import deepcopy
from statistics import pstdev

import pandas as pd
import pytest

import modules.f1_load as f1_load
from loaders import load_catalogue, load_params
from modules.f1_load import indice_jain, proposer_reaffectation
from simulate import apply_s1, baseline_state


AP_IDS = ("AP-PROD", "AP-STOCK", "AP-SUP")


def _apply_proposals(state, proposals):
    projected = deepcopy(state)
    params = load_params()
    for proposal in proposals:
        client_id = proposal["client"]
        source_ap = proposal["ap_actuel"]
        target_ap = proposal["ap_propose"]
        projected["aps"][source_ap]["clients"].remove(client_id)
        projected["aps"][target_ap]["clients"].append(client_id)
        projected["client_to_ap"][client_id] = target_ap
        projected.setdefault("client_status", {}).setdefault(client_id, {})[
            "last_moved_at_s"
        ] = projected.get("simulation_time_s", 0)
        f1_load._refresh_ap_metrics(projected, source_ap, params)
        f1_load._refresh_ap_metrics(projected, target_ap, params)
    return projected


def _loads(state):
    return {ap_id: state["aps"][ap_id]["load"] for ap_id in AP_IDS}


def test_s1_proposals_improve_fairness(capsys):
    before = apply_s1(baseline_state())
    proposals = proposer_reaffectation(before)["propositions"]
    after = _apply_proposals(before, proposals)
    before_loads = _loads(before)
    after_loads = _loads(after)
    thresholds = load_params()["f1"]["load_thresholds"]

    with capsys.disabled():
        print(f"Proposed move count: {len(proposals)}")

    assert max(after_loads.values()) < thresholds["congestion"]
    assert after_loads["AP-PROD"] <= thresholds["target_after_transfer"]
    assert pstdev(after_loads.values()) < pstdev(before_loads.values())
    assert indice_jain(after_loads) > indice_jain(before_loads)


def test_stress_25_clients_resolves_or_escalates(monkeypatch):
    state = apply_s1(baseline_state())
    catalogue = load_catalogue()
    template = catalogue.loc[catalogue["id"].eq("PROD-TERM-01")].iloc[0]
    client_rate = load_params()["simulation"]["ap_capacity_mbps"] / 25
    extra_ids = [f"STRESS-TERM-{number:02d}" for number in range(1, 16)]
    extra_rows = []
    for client_id in extra_ids:
        row = template.copy()
        row["id"] = client_id
        extra_rows.append(row)
    stress_catalogue = pd.concat(
        [catalogue, pd.DataFrame(extra_rows)],
        ignore_index=True,
    )
    monkeypatch.setattr(f1_load, "load_catalogue", lambda: stress_catalogue)

    ap = state["aps"]["AP-PROD"]
    ap["clients"].extend(extra_ids)
    for client_id in extra_ids:
        state["client_to_ap"][client_id] = "AP-PROD"
    rssi_template = state["rssi_matrix"].loc["PROD-TERM-01"]
    extra_rssi = pd.DataFrame(
        [rssi_template.to_dict() for _ in extra_ids],
        index=extra_ids,
    )
    state["rssi_matrix"] = pd.concat([state["rssi_matrix"], extra_rssi])
    for client_id in ap["clients"]:
        state["flows_per_equipment"][client_id] = [
            {
                "id": f"stress:{client_id}",
                "equipment_id": client_id,
                "kind": "stress",
                "traffic_class": "P3",
                "throughput_mbps": client_rate,
                "ap": "AP-PROD",
            }
        ]
    state["scenario_flows"] = []
    f1_load._refresh_ap_metrics(state, "AP-PROD", load_params())

    assert ap["client_count"] == 25
    assert ap["load"] == pytest.approx(0.95)
    result = proposer_reaffectation(state)
    projected = _apply_proposals(state, result["propositions"])
    congestion = load_params()["f1"]["load_thresholds"]["congestion"]

    assert (
        max(_loads(projected).values()) < congestion
        or (
            result["alerte_technicien"]
            and result["escalate_to_F4"] is True
        )
    )
