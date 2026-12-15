"""Generate factory states and apply scenarios."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import numpy as np
import pandas as pd

from loaders import load_catalogue, load_params, load_topologie
from modules.f1_load import score_charge


def _as_frame(value: Any, label: str) -> pd.DataFrame:
    if isinstance(value, pd.DataFrame):
        return value.copy()
    if isinstance(value, pd.Series):
        return value.to_frame().T
    if isinstance(value, dict):
        return pd.DataFrame([value])
    raise TypeError(f"{label} must be a DataFrame, Series, or mapping")


def _index_coordinates(frame: pd.DataFrame, label: str) -> pd.DataFrame:
    if "id" in frame.columns:
        frame = frame.set_index("id")
    elif frame.index.name is None:
        raise ValueError(f"{label} needs an 'id' column or named index")
    missing = {"x_m", "y_m"}.difference(frame.columns)
    if missing:
        raise ValueError(f"{label} is missing coordinates: {sorted(missing)}")
    return frame


def _ap_frame(params: dict[str, Any]) -> pd.DataFrame:
    positions = params["factory"]["access_points"]["position_m"]
    radii = params["factory"]["access_points"]["radius_m"]
    return pd.DataFrame(
        [
            {
                "id": ap_id,
                "x_m": position[0],
                "y_m": position[1],
                "radius_m": radii[ap_id],
            }
            for ap_id, position in positions.items()
        ]
    )


def rssi(
    client: pd.DataFrame | pd.Series | dict[str, Any] | None = None,
    ap: pd.DataFrame | pd.Series | dict[str, Any] | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Return an RSSI DataFrame from the supplied or loaded client and AP coordinates."""
    params = load_params()
    if seed is None:
        seed = params["catalogue"]["seed"]
    if client is None:
        client = load_catalogue()
        client = client.loc[client["mode_acces"] == "wifi", ["id", "x_m", "y_m"]]
    if ap is None:
        ap = _ap_frame(params)

    clients = _index_coordinates(_as_frame(client, "client"), "client")
    access_points = _index_coordinates(_as_frame(ap, "ap"), "ap")
    if "radius_m" not in access_points.columns:
        raise ValueError("ap must include a 'radius_m' column")

    client_coordinates = clients[["x_m", "y_m"]].astype(float).to_numpy()
    generator = np.random.default_rng(seed)
    matrix = np.empty((len(clients), len(access_points)), dtype=float)
    reference_rssi = params["f1"]["rssi_min_dbm"]
    exponent = params["simulation"]["path_loss_exponent"]
    sigma = params["simulation"]["rssi_noise_sigma_db"]

    for column, (ap_id, ap_row) in enumerate(access_points.iterrows()):
        radius = float(ap_row["radius_m"])
        if radius <= 0:
            raise ValueError(f"{ap_id} must have a positive coverage radius")
        distances = np.hypot(
            client_coordinates[:, 0] - float(ap_row["x_m"]),
            client_coordinates[:, 1] - float(ap_row["y_m"]),
        )
        distances = np.maximum(
            distances,
            params["simulation"]["rssi_min_distance_m"],
        )
        path_loss = 10 * exponent * np.log10(distances / radius)
        matrix[:, column] = (
            reference_rssi
            - path_loss
            + generator.normal(0.0, sigma, size=len(clients))
        )

    result = pd.DataFrame(
        matrix,
        index=clients.index.astype(str),
        columns=access_points.index.astype(str),
    )
    result.index.name = "client_id"
    result.columns.name = "ap_id"
    return result


def _traffic_class_by_type(params: dict[str, Any]) -> dict[str, str]:
    traffic_names = {
        "capteur": "sensors",
        "machine": "machines",
        "agv": "agv",
        "camera": "video",
        "terminal": "technician_terminals",
    }
    result = {}
    for class_name, details in params["f4"]["classes"].items():
        for equipment_type, traffic_name in traffic_names.items():
            if traffic_name in details["traffic"]:
                result[equipment_type] = class_name
    return result


def _base_flows(
    catalogue: pd.DataFrame, params: dict[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    traffic_class_by_type = _traffic_class_by_type(params)
    activity_fraction = params["simulation"]["baseline_traffic_fraction"]
    flows_by_equipment: dict[str, list[dict[str, Any]]] = {}

    for row in catalogue.to_dict(orient="records"):
        equipment_id = row["id"]
        traffic_class = traffic_class_by_type.get(row["type"])
        debit_kbps = row["debit_kbps"]
        if traffic_class is None or pd.isna(debit_kbps):
            flows_by_equipment[equipment_id] = []
            continue
        flows_by_equipment[equipment_id] = [
            {
                "id": f"base:{equipment_id}",
                "equipment_id": equipment_id,
                "kind": "background",
                "traffic_class": traffic_class,
                "throughput_mbps": (
                    float(debit_kbps)
                    / 1000
                    * activity_fraction
                ),
                "ap": row["ap"] if row["mode_acces"] != "filaire" else None,
            }
        ]
    return flows_by_equipment


def _all_flows(state: dict[str, Any]):
    for flows in state["flows_per_equipment"].values():
        yield from flows
    yield from state["scenario_flows"]


def _traffic_totals(state: dict[str, Any], params: dict[str, Any]) -> dict[str, float]:
    totals = {class_name: 0.0 for class_name in params["f4"]["classes"]}
    for flow in _all_flows(state):
        totals[flow["traffic_class"]] += float(flow["throughput_mbps"])
    return totals


def _calculate_ap_state(
    state: dict[str, Any], params: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    ap_params = params["network"]["wifi"]["access_points"]
    max_clients = params["f1"]["clients_max_per_ap"]
    capacity = params["simulation"]["ap_capacity_mbps"]
    if max_clients <= 0 or capacity <= 0:
        raise ValueError("AP client and throughput capacities must be positive")

    result = {}
    for ap_id in ap_params:
        assigned_clients = [
            client_id
            for client_id, associated_ap in state["client_to_ap"].items()
            if associated_ap == ap_id
        ]
        is_up = (
            state["access_point_status"][ap_id] == "up"
            and state["link_states"][state["ap_switch_links"][ap_id]] == "up"
        )
        clients = (
            [
                client_id
                for client_id in assigned_clients
                if state["link_states"][state["client_link_ids"][client_id]] == "up"
            ]
            if is_up
            else []
        )
        active_client_ids = set(clients)
        throughput = (
            sum(
                float(flow["throughput_mbps"])
                for flow in _all_flows(state)
                if flow.get("ap") == ap_id
                and (
                    flow.get("equipment_id") is None
                    or flow.get("equipment_id") in active_client_ids
                )
            )
            if is_up
            else 0.0
        )
        channel_utilisation = min(1.0, throughput / capacity)
        if is_up and ap_id in state["saturated_access_points"]:
            channel_utilisation = 1.0

        if clients:
            mean_rssi = float(state["rssi_matrix"].loc[clients, ap_id].mean())
            weak_signal = max(
                0.0,
                params["f1"]["rssi_min_dbm"] - mean_rssi,
            )
            retransmission_rate = min(
                1.0,
                weak_signal / params["simulation"]["retransmission_signal_range_db"],
            )
        else:
            mean_rssi = None
            retransmission_rate = 0.0

        ap_metrics = {
            "status": "up" if is_up else "down",
            "clients": clients,
            "client_count": len(clients),
            "throughput_mbps": throughput,
            "capacity_mbps": capacity,
            "channel_utilisation": channel_utilisation,
            "retransmission_rate": retransmission_rate,
            "mean_rssi_dbm": mean_rssi,
        }
        ap_metrics["load"] = score_charge(ap_metrics)
        result[ap_id] = ap_metrics
    return result


def ap_state(
    state: dict[str, Any] | None = None,
    seed: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Return AP client, radio, and load metrics for the supplied or baseline state."""
    if state is None:
        state = baseline_state(seed)
    return _calculate_ap_state(state, load_params())


def _base_state(seed: int, params: dict[str, Any], catalogue: pd.DataFrame):
    topology = load_topologie()
    ap_links = {
        link["destination"]: link["id"]
        for link in topology["links"]
        if link["source"] == params["network"]["devices"]["core"]["name"]
        and link["destination"] in params["network"]["wifi"]["access_points"]
    }
    client_links = {
        link["source"]: link["id"]
        for link in topology["links"]
        if link["type"] == "wifi"
        and link["destination"] in params["network"]["wifi"]["access_points"]
    }
    clients = catalogue.loc[catalogue["mode_acces"] == "wifi"]
    client_to_ap = dict(zip(clients["id"], clients["ap"]))
    flows_per_equipment = _base_flows(catalogue, params)
    state: dict[str, Any] = {
        "seed": seed,
        "aps": {},
        "access_point_status": {ap_id: "up" for ap_id in ap_links},
        "client_to_ap": client_to_ap,
        "client_link_ids": client_links,
        "ap_switch_links": ap_links,
        "rssi_matrix": rssi(client=clients, seed=seed),
        "flows_per_equipment": flows_per_equipment,
        "scenario_flows": [],
        "traffic_per_class": {},
        "link_states": {link["id"]: "up" for link in topology["links"]},
        "scenario_devices": {},
        "scenario_events": [],
        "saturated_access_points": [],
        "saturated_links": [],
        "active_scenario": None,
    }
    state["traffic_per_class"] = _traffic_totals(state, params)
    state["aps"] = _calculate_ap_state(state, params)
    return state


def baseline_state(seed: int | None = None) -> dict[str, Any]:
    """Return the initial state for a seed, or use the configured seed."""
    params = load_params()
    catalogue = load_catalogue()
    if seed is None:
        seed = params["catalogue"]["seed"]
    return _base_state(int(seed), params, catalogue)


def _refresh_derived_state(state: dict[str, Any]) -> None:
    params = load_params()
    state["traffic_per_class"] = _traffic_totals(state, params)
    state["aps"] = _calculate_ap_state(state, params)


def _add_flow(
    state: dict[str, Any],
    equipment_id: str,
    flow_id: str,
    kind: str,
    traffic_class: str,
    throughput_mbps: float,
    ap_id: str | None,
) -> None:
    state["flows_per_equipment"].setdefault(equipment_id, []).append(
        {
            "id": flow_id,
            "equipment_id": equipment_id,
            "kind": kind,
            "traffic_class": traffic_class,
            "throughput_mbps": float(throughput_mbps),
            "ap": ap_id,
        }
    )


def _video_rate_mbps(equipment_type: str, params: dict[str, Any]) -> float:
    maximum_kbps = params["catalogue"]["profiles"][equipment_type]["debit_kbps"][1]
    return float(maximum_kbps) / 1000


def _begin_scenario(state: dict[str, Any], scenario_id: str) -> dict[str, Any]:
    next_state = deepcopy(state)
    next_state["active_scenario"] = scenario_id
    return next_state


def apply_s1(state: dict[str, Any]) -> dict[str, Any]:
    """Copy the state, add production video flows, and return it."""
    next_state = _begin_scenario(state, "S1")
    params = load_params()
    catalogue = load_catalogue()
    ap_id = params["factory"]["zones"]["production"]["access_point"]
    sources = catalogue.loc[
        catalogue["ap"].eq(ap_id) & catalogue["type"].isin(["camera", "terminal"])
    ]
    added = []
    for row in sources.to_dict(orient="records"):
        _add_flow(
            next_state,
            row["id"],
            f"S1-video:{row['id']}",
            "video",
            "P3",
            _video_rate_mbps(
                "camera" if row["type"] == "camera" else "terminal",
                params,
            ),
            ap_id,
        )
        added.append(row["id"])
    expected_sources = (
        params["equipment"]["wifi_clients_per_ap"][ap_id]["by_type"]["cameras"]
        + params["equipment"]["wifi_clients_per_ap"][ap_id]["by_type"][
            "technician_terminals"
        ]
    )
    if len(added) != expected_sources:
        raise ValueError("S1 video sources do not match configured AP-PROD equipment")
    next_state["scenario_events"].append(
        {"scenario": "S1", "event": "video_started", "equipment_ids": added}
    )
    _refresh_derived_state(next_state)
    return next_state


def apply_s2(state: dict[str, Any]) -> dict[str, Any]:
    """Copy the state, apply the battery sensor scenario, and return it."""
    next_state = _begin_scenario(state, "S2")
    params = load_params()
    scenario = params["scenarios"]["S2"]
    sensor_id = "S2-BATTERY-TEMPERATURE-SENSOR"
    low_kbps, high_kbps = params["catalogue"]["profiles"]["sensor"]["debit_kbps"]
    generator = np.random.default_rng(next_state["seed"])
    debit_mbps = float(generator.uniform(low_kbps, high_kbps)) / 1000
    next_state["scenario_devices"][sensor_id] = {
        "type": "capteur",
        "description": scenario["device"],
        "distance_m": scenario["distance_m"],
        "frequence_s": scenario["interval_s"],
        "criticite": scenario["criticality"],
    }
    _add_flow(
        next_state,
        sensor_id,
        f"S2-periodic:{sensor_id}",
        "periodic_measurement",
        "P2",
        debit_mbps,
        None,
    )
    next_state["scenario_events"].append(
        {
            "scenario": "S2",
            "event": "battery_sensor_measurement",
            "equipment_id": sensor_id,
        }
    )
    _refresh_derived_state(next_state)
    return next_state


def apply_s3(state: dict[str, Any]) -> dict[str, Any]:
    """Copy the state, take AP-STOCK and its clients offline, and return it."""
    next_state = _begin_scenario(state, "S3")
    params = load_params()
    topology = load_topologie()
    ap_id = params["scenarios"]["S3"]["failed_access_point"]
    failed_port = params["scenarios"]["S3"]["failed_switch_port"]
    affected_clients = [
        client_id
        for client_id, associated_ap in state["client_to_ap"].items()
        if associated_ap == ap_id
    ]
    expected_count = params["scenarios"]["S3"]["affected_wifi_clients"]
    if len(affected_clients) != expected_count:
        raise ValueError("S3 affected-client count does not match configured scenario")

    next_state["access_point_status"][ap_id] = "down"
    failed_link_ids = [
        link["id"]
        for link in topology["links"]
        if ap_id in (link["source"], link["destination"])
    ]
    for link_id in failed_link_ids:
        next_state["link_states"][link_id] = "down"
    next_state["scenario_events"].append(
        {
            "scenario": "S3",
            "event": "access_point_failed",
            "access_point": ap_id,
            "switch_port": failed_port,
            "affected_clients": affected_clients,
        }
    )
    _refresh_derived_state(next_state)
    return next_state


def apply_s4(state: dict[str, Any]) -> dict[str, Any]:
    """Copy the state, fail the monitoring-server link, and return it."""
    next_state = _begin_scenario(state, "S4")
    params = load_params()
    topology = load_topologie()
    core_id = params["network"]["devices"]["core"]["name"]
    server_id = params["network"]["devices"]["servers"]["supervision"]["name"]
    matching_links = [
        link
        for link in topology["links"]
        if link["source"] == core_id and link["destination"] == server_id
    ]
    if len(matching_links) != 1:
        raise ValueError("S4 requires exactly one SW-CORE-to-SRV-01 link")
    failed_link = matching_links[0]
    next_state["link_states"][failed_link["id"]] = "down"
    next_state["scenario_events"].append(
        {
            "scenario": "S4",
            "event": "server_link_failed",
            "source": core_id,
            "destination": server_id,
            "switch_port": failed_link["source_port"],
            "note": (
                "Uses params.yaml's pending Gi1/0/6 to SRV-01 proposal; "
                "D3's SW1/SRV-SUPERV labels are superseded."
            ),
        }
    )
    _refresh_derived_state(next_state)
    return next_state


def apply_s5(state: dict[str, Any]) -> dict[str, Any]:
    """Copy the state, add an alarm and saturated camera traffic, and return it."""
    next_state = _begin_scenario(state, "S5")
    params = load_params()
    catalogue = load_catalogue()
    topology = load_topologie()
    ap_id = params["factory"]["zones"]["production"]["access_point"]
    camera_rows = catalogue.loc[
        catalogue["type"].eq("camera") & catalogue["ap"].eq(ap_id)
    ]
    alarm_rows = catalogue.loc[
        catalogue["type"].eq("capteur")
        & catalogue["alarm_capable"].eq(True)
        & catalogue["zone"].eq("production")
    ]
    if camera_rows.empty or alarm_rows.empty:
        raise ValueError("S5 requires a production camera and alarm-capable sensor")
    camera = camera_rows.iloc[0]
    alarm_sensor = alarm_rows.iloc[0]
    camera_id = camera["id"]
    alarm_sensor_id = alarm_sensor["id"]

    _add_flow(
        next_state,
        camera_id,
        f"S5-video:{camera_id}",
        "video",
        "P3",
        _video_rate_mbps("camera", params),
        ap_id,
    )
    _add_flow(
        next_state,
        alarm_sensor_id,
        f"S5-alarm:{alarm_sensor_id}",
        "alarm",
        "P0",
        float(alarm_sensor["debit_kbps"]) / 1000,
        alarm_sensor["ap"],
    )

    _refresh_derived_state(next_state)
    capacity = params["simulation"]["ap_capacity_mbps"]
    additional_congestion = max(
        0.0,
        capacity - next_state["aps"][ap_id]["throughput_mbps"],
    )
    if additional_congestion:
        next_state["scenario_flows"].append(
            {
                "id": "S5-background-saturation",
                "equipment_id": None,
                "kind": "background_congestion",
                "traffic_class": "P3",
                "throughput_mbps": additional_congestion,
                "ap": ap_id,
            }
        )
    camera_link = next(
        link
        for link in topology["links"]
        if link["source"] == camera_id and link["destination"] == ap_id
    )
    next_state["saturated_access_points"] = [ap_id]
    next_state["saturated_links"] = [camera_link["id"]]
    next_state["scenario_events"].append(
        {
            "scenario": "S5",
            "event": "alarm_during_video",
            "alarm_equipment_id": alarm_sensor_id,
            "camera_id": camera_id,
            "saturated_link": camera_link["id"],
        }
    )
    _refresh_derived_state(next_state)
    return next_state
