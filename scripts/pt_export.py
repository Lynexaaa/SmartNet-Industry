"""Write Packet Tracer instructions from the Python scenario decisions."""

import csv
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from loaders import load_catalogue, load_params, load_topologie
from modules.f1_load import proposer_reaffectation
from modules.f3_failure import (
    analyser_impact,
    construire_graphe,
    proposer_reprise,
)
from simulate import (
    _refresh_derived_state,
    apply_s1,
    apply_s3,
    apply_s5,
    baseline_state,
)


FIELDS = (
    "equipement",
    "ap_actuel",
    "ap_propose",
    "ssid",
    "vlan",
    "dhcp_action",
)
AP_FIELDS = ("AP-PROD", "AP-STOCK", "AP-SUP")


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=FIELDS + ("clients_attendus_par_ap",),
        )
        writer.writeheader()
        writer.writerows(rows)


def _network(ap_id: str) -> tuple[str, int]:
    params = load_params()
    access_points = params["network"]["wifi"]["access_points"]
    if ap_id in access_points:
        network = access_points[ap_id]
        return network["ssid"], int(network["vlan"])
    gateways = params["network"]["wifi"]["iot_gateways"]
    if ap_id in gateways:
        network = gateways[ap_id]
        return network["ssid"], int(network["vlan"])
    raise KeyError(f"Unknown wireless AP or gateway: {ap_id}")


def _move_client(
    state: dict[str, Any],
    equipment_id: str,
    target_ap: str,
) -> None:
    if equipment_id not in state["client_to_ap"]:
        raise ValueError(f"Unknown Wi-Fi client: {equipment_id}")
    source_ap = state["client_to_ap"][equipment_id]
    if source_ap in state["aps"]:
        state["aps"][source_ap]["clients"] = [
            client
            for client in state["aps"][source_ap].get("clients", [])
            if client != equipment_id
        ]
        state["aps"][source_ap]["client_count"] = len(
            state["aps"][source_ap]["clients"]
        )
    state["client_to_ap"][equipment_id] = target_ap
    link_id = f"simulation:{equipment_id}:{target_ap}"
    state.setdefault("client_link_ids", {})[equipment_id] = link_id
    state.setdefault("link_states", {})[link_id] = "up"
    state["aps"][target_ap]["clients"] = [
        client
        for client in state["aps"][target_ap].get("clients", [])
        if client != equipment_id
    ]
    state["aps"][target_ap]["clients"].append(equipment_id)
    state["aps"][target_ap]["client_count"] = len(
        state["aps"][target_ap]["clients"]
    )
    for flows in state["flows_per_equipment"].values():
        for flow in flows:
            if flow.get("equipment_id") == equipment_id:
                flow["ap"] = target_ap


def build_s1(seed: int = 42) -> dict[str, Any]:
    state = apply_s1(baseline_state(seed=seed))
    proposals = proposer_reaffectation(state)["propositions"]
    after_state = deepcopy(state)
    rows = []
    for proposal in proposals:
        target_ap = proposal["ap_propose"]
        ssid, vlan = _network(target_ap)
        _move_client(after_state, proposal["client"], target_ap)
        rows.append(
            {
                "equipement": proposal["client"],
                "ap_actuel": proposal["ap_actuel"],
                "ap_propose": target_ap,
                "ssid": ssid,
                "vlan": vlan,
                "dhcp_action": proposal["dhcp_action"],
            }
        )
    _refresh_derived_state(after_state)
    expected = {
        ap_id: metrics["client_count"]
        for ap_id, metrics in after_state["aps"].items()
    }
    summary = ";".join(
        f"{ap_id}:{expected[ap_id]}" for ap_id in AP_FIELDS
    )
    for row in rows:
        row["clients_attendus_par_ap"] = summary
    return {
        "rows": rows,
        "after_state": after_state,
        "expected_clients": expected,
    }


def build_s3(seed: int = 42) -> dict[str, Any]:
    state = apply_s3(baseline_state(seed=seed))
    graph = construire_graphe(load_topologie(), load_catalogue())
    impacted = analyser_impact(graph, "AP-STOCK")
    recovery = proposer_reprise(state, impacted)
    after_state = deepcopy(state)
    rows = []
    for proposal in recovery["propositions"]:
        target_ap = proposal["ap_propose"]
        if target_ap is None:
            ssid = ""
            vlan = ""
            dhcp_action = ""
        else:
            ssid, vlan = _network(target_ap)
            dhcp_action = proposal["dhcp_action"]
            _move_client(after_state, proposal["equipement"], target_ap)
        rows.append(
            {
                "equipement": proposal["equipement"],
                "ap_actuel": proposal["ap_actuel"],
                "ap_propose": target_ap or "",
                "ssid": ssid,
                "vlan": vlan,
                "dhcp_action": dhcp_action,
            }
        )
    _refresh_derived_state(after_state)
    expected = {
        ap_id: metrics["client_count"]
        for ap_id, metrics in after_state["aps"].items()
    }
    summary = ";".join(
        f"{ap_id}:{expected[ap_id]}" for ap_id in AP_FIELDS
    )
    for row in rows:
        row["clients_attendus_par_ap"] = summary
    return {
        "rows": rows,
        "after_state": after_state,
        "expected_clients": expected,
    }


def build_s5(seed: int = 42) -> dict[str, Any]:
    state = apply_s5(baseline_state(seed=seed))
    catalogue = load_catalogue()
    by_id = catalogue.set_index("id")
    event = next(
        item
        for item in state["scenario_events"]
        if item.get("event") == "alarm_during_video"
    )
    equipment_ids = [event["alarm_equipment_id"], event["camera_id"]]
    rows = []
    for equipment_id in equipment_ids:
        row = by_id.loc[equipment_id]
        ap_id = row["ap"]
        ssid, vlan = _network(ap_id)
        rows.append(
            {
                "equipement": equipment_id,
                "ap_actuel": ap_id,
                "ap_propose": ap_id,
                "ssid": ssid,
                "vlan": vlan,
                "dhcp_action": "",
            }
        )
    expected = {
        ap_id: metrics["client_count"]
        for ap_id, metrics in state["aps"].items()
    }
    summary = ";".join(
        f"{ap_id}:{expected[ap_id]}" for ap_id in AP_FIELDS
    )
    for row in rows:
        row["clients_attendus_par_ap"] = summary
    return {
        "rows": rows,
        "after_state": state,
        "expected_clients": expected,
    }


def _coherence(scenario: str) -> str:
    state_path = ROOT / "data" / f"pt_state_after_{scenario}.csv"
    if not state_path.exists():
        state_path = ROOT / "data" / f"pt_state_after_{scenario.lower()}.csv"
    if not state_path.exists():
        return "non mesure"
    builders = {"S1": build_s1, "S3": build_s3, "S5": build_s5}
    data = builders[scenario]()
    with state_path.open(newline="", encoding="utf-8-sig") as csv_file:
        pt_rows = list(csv.DictReader(csv_file))
    python_impacted = {
        row["equipement"] for row in data["rows"]
    }
    pt_impacted = {
        str(row.get("equipement") or row.get("equipment") or row.get("id") or "")
        for row in pt_rows
    }
    pt_impacted.discard("")
    if pt_impacted != python_impacted:
        return "ecart explique"
    for row in pt_rows:
        equipment = str(
            row.get("equipement") or row.get("equipment") or row.get("id") or ""
        )
        if not equipment:
            continue
        pt_ap = row.get("ap_propose") or row.get("ap")
        python_row = next(
            (
                item
                for item in data["rows"]
                if item["equipement"] == equipment
            ),
            None,
        )
        if python_row and pt_ap and pt_ap != python_row["ap_propose"]:
            return "ecart explique"
    return "identique"


def write_reports(seed: int = 42) -> dict[str, Path]:
    results = ROOT / "results"
    results.mkdir(parents=True, exist_ok=True)
    scenarios = {
        "S1": build_s1(seed),
        "S3": build_s3(seed),
        "S5": build_s5(seed),
    }
    paths = {}
    for scenario, data in scenarios.items():
        path = results / f"pt_instructions_{scenario}.csv"
        _write_csv(path, data["rows"])
        paths[scenario] = path

    kpi_path = results / "kpi_table.csv"
    kpi_rows = [
        {
            "scenario": scenario,
            "coherence_pt_python": _coherence(scenario),
        }
        for scenario in ("S1", "S3", "S5")
    ]
    with kpi_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=("scenario", "coherence_pt_python"),
        )
        writer.writeheader()
        writer.writerows(kpi_rows)
    return paths


def main() -> None:
    paths = write_reports()
    for scenario in ("S1", "S3", "S5"):
        print(f"CSV: {paths[scenario]}")


if __name__ == "__main__":
    main()
