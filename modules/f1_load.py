"""F1 load scoring, congestion checks, and client reallocation."""

import math
import statistics
from collections.abc import Mapping
from copy import deepcopy
from numbers import Real
from typing import Any

from loaders import load_catalogue, load_params


_LOAD_METRICS = {
    "clients": "client_count",
    "throughput": "throughput_mbps",
    "channel_use": "channel_utilisation",
    "retransmissions": "retransmission_rate",
}


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{label} must be a non-negative number")
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be a finite non-negative number")
    return result


def _score_charge(ap: Mapping[str, Any], config: Mapping[str, Any]) -> float:
    weights = config["load_weights"]
    missing = set(_LOAD_METRICS).difference(weights)
    if missing:
        raise ValueError(f"Missing load weights: {', '.join(sorted(missing))}")

    max_clients = _number(config["clients_max_per_ap"], "clients_max_per_ap")
    clients = ap.get("client_count")
    if clients is None:
        clients = ap.get("clients")
        if isinstance(clients, Real) and not isinstance(clients, bool):
            pass
        elif isinstance(clients, (list, tuple, set)):
            clients = len(clients)
    clients = _number(clients, "client_count")
    if max_clients == 0:
        raise ValueError("clients_max_per_ap must be positive")

    throughput = _number(ap.get("throughput_mbps"), "throughput_mbps")
    capacity = _number(ap.get("capacity_mbps"), "capacity_mbps")
    if capacity == 0:
        raise ValueError("capacity_mbps must be positive")

    components = {
        "clients": min(clients / max_clients, 1.0),
        "throughput": min(throughput / capacity, 1.0),
        "channel_use": min(
            _number(ap.get("channel_utilisation"), "channel_utilisation"),
            1.0,
        ),
        "retransmissions": min(
            _number(ap.get("retransmission_rate"), "retransmission_rate"),
            1.0,
        ),
    }
    clean_weights = {
        name: _number(weights[name], f"load_weights.{name}")
        for name in _LOAD_METRICS
    }
    weight_total = sum(clean_weights.values())
    if weight_total <= 0:
        raise ValueError("load weights must sum to a positive value")
    return sum(
        clean_weights[name] * components[name] for name in _LOAD_METRICS
    ) / weight_total


def score_charge(ap: Mapping[str, Any]) -> float:
    """Return an AP's weighted load score between 0 and 1."""
    if not isinstance(ap, Mapping):
        raise TypeError("ap must be a mapping")
    return _score_charge(ap, load_params()["f1"])


def _load_value(ap: Mapping[str, Any]) -> float:
    value = ap.get("load")
    if value is None:
        value = _score_charge(ap, load_params()["f1"])
    result = _number(value, "load")
    if result > 1:
        raise ValueError("load must not exceed 1")
    return result


def detecter_congestion(state: Mapping[str, Any]) -> dict[str, str]:
    """Classify each AP load as normal, attention, or congestion."""
    if not isinstance(state, Mapping) or not isinstance(state.get("aps"), Mapping):
        raise ValueError("state must contain an AP mapping")
    thresholds = load_params()["f1"]["load_thresholds"]
    attention = _number(thresholds["attention"], "attention threshold")
    congestion = _number(thresholds["congestion"], "congestion threshold")
    if not 0 <= attention < congestion <= 1:
        raise ValueError("F1 load thresholds must satisfy 0 <= attention < congestion <= 1")

    statuses = {}
    for ap_id, ap in state["aps"].items():
        if not isinstance(ap, Mapping):
            raise ValueError(f"AP {ap_id} must be a mapping")
        load = _load_value(ap)
        if load < attention:
            statuses[ap_id] = "normal"
        elif load < congestion:
            statuses[ap_id] = "attention"
        else:
            statuses[ap_id] = "congestion"
    return statuses


def _resolve_ap_id(state: Mapping[str, Any], ap: Any) -> str:
    aps = state.get("aps", {})
    if isinstance(ap, str):
        ap_id = ap
    elif isinstance(ap, Mapping) and isinstance(ap.get("id"), str):
        ap_id = ap["id"]
    else:
        ap_id = next(
            (name for name, metrics in aps.items() if metrics is ap),
            None,
        )
    if ap_id not in aps:
        raise KeyError(f"Unknown AP: {ap_id}")
    return ap_id


def _client_status(state: Mapping[str, Any], client_id: str) -> Mapping[str, Any]:
    statuses = state.get("client_status", {})
    status = statuses.get(client_id, {})
    if not isinstance(status, Mapping):
        raise ValueError(f"Status for {client_id} must be a mapping")
    return status


def _clients_deplacables(
    state: Mapping[str, Any],
    ap_id: str,
    catalogue,
    params: Mapping[str, Any],
) -> list[str]:
    ap = state["aps"][ap_id]
    if ap.get("status", "up") != "up":
        return []
    current_time = _number(state.get("simulation_time_s", 0), "simulation_time_s")
    criteria = params["f1"]["movable_criteria"]
    allowed_types = params["f1"]["cross_ap_transfer"]["movable_types"]
    clients = ap.get("clients")
    if clients is None:
        clients = [
            client_id
            for client_id, associated_ap in state.get("client_to_ap", {}).items()
            if associated_ap == ap_id
        ]
    if not isinstance(clients, (list, tuple, set)):
        raise ValueError(f"Clients for {ap_id} must be a sequence")

    eligible = []
    for client_id in clients:
        if client_id not in catalogue.index:
            raise ValueError(f"Unknown catalogue client: {client_id}")
        client = catalogue.loc[client_id]
        if client["mode_acces"] != "wifi" or client["type"] not in allowed_types:
            continue
        status = _client_status(state, client_id)
        if status.get("critical", criteria["critical"]) != criteria["critical"]:
            continue
        if status.get("on_mission", criteria["on_mission"]) != criteria["on_mission"]:
            continue
        last_moved = status.get("last_moved_at_s")
        if last_moved is not None:
            last_moved = _number(last_moved, "last_moved_at_s")
            if current_time - last_moved < criteria["minimum_time_since_last_move_s"]:
                continue
        eligible.append(client_id)
    return eligible


def clients_deplacables(state: Mapping[str, Any], ap: Any) -> list[str]:
    """Return movable Wi-Fi client IDs currently attached to an AP."""
    if not isinstance(state, Mapping):
        raise TypeError("state must be a mapping")
    ap_id = _resolve_ap_id(state, ap)
    return _clients_deplacables(
        state,
        ap_id,
        load_catalogue().set_index("id"),
        load_params(),
    )


def indice_jain(loads) -> float:
    """Return Jain's fairness index for a non-empty collection of loads."""
    if isinstance(loads, Mapping):
        values = list(loads.values())
    else:
        values = list(loads)
    if not values:
        raise ValueError("loads must not be empty")
    clean = [_number(value, "load") for value in values]
    total = sum(clean)
    squares = sum(value * value for value in clean)
    if squares == 0:
        return 1.0
    return total * total / (len(clean) * squares)


def _all_flows(state: Mapping[str, Any]):
    for flows in state.get("flows_per_equipment", {}).values():
        yield from flows
    yield from state.get("scenario_flows", [])


def _refresh_ap_metrics(
    state: dict[str, Any],
    ap_id: str,
    params: Mapping[str, Any],
) -> None:
    ap = state["aps"][ap_id]
    clients = list(ap["clients"])
    active_clients = set(clients)
    throughput = 0.0
    associations = state.get("client_to_ap", {})
    for flow in _all_flows(state):
        equipment_id = flow.get("equipment_id")
        if equipment_id is None:
            if flow.get("ap") == ap_id:
                throughput += float(flow["throughput_mbps"])
        elif equipment_id in active_clients and associations.get(equipment_id) == ap_id:
            throughput += float(flow["throughput_mbps"])

    capacity = _number(ap["capacity_mbps"], "capacity_mbps")
    if capacity == 0:
        raise ValueError("capacity_mbps must be positive")
    channel_use = min(1.0, throughput / capacity)
    if ap_id in state.get("saturated_access_points", []):
        channel_use = 1.0

    if clients:
        mean_rssi = sum(
            float(state["rssi_matrix"].loc[client_id, ap_id])
            for client_id in clients
        ) / len(clients)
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

    ap.update(
        {
            "client_count": len(clients),
            "throughput_mbps": throughput,
            "channel_utilisation": channel_use,
            "retransmission_rate": retransmission_rate,
            "mean_rssi_dbm": mean_rssi,
        }
    )
    ap["load"] = _score_charge(ap, params["f1"])


def _load_variance(state: Mapping[str, Any]) -> float:
    loads = [
        _load_value(ap)
        for ap in state["aps"].values()
        if ap.get("status", "up") == "up"
    ]
    return statistics.pvariance(loads) if loads else 0.0


def _project_transfer(
    state: dict[str, Any],
    client_id: str,
    source_ap: str,
    target_ap: str,
    params: Mapping[str, Any],
) -> dict[str, Any]:
    projected = deepcopy(state)
    projected["aps"][source_ap]["clients"].remove(client_id)
    projected["aps"][target_ap]["clients"].append(client_id)
    projected["client_to_ap"][client_id] = target_ap
    _refresh_ap_metrics(projected, source_ap, params)
    _refresh_ap_metrics(projected, target_ap, params)
    return projected


def proposer_reaffectation(state: Mapping[str, Any]) -> dict[str, Any]:
    """Return transfer proposals without applying them to the input state."""
    if not isinstance(state, Mapping) or not isinstance(state.get("aps"), Mapping):
        raise ValueError("state must contain an AP mapping")
    params = load_params()
    catalogue = load_catalogue().set_index("id")
    working = deepcopy(state)
    thresholds = params["f1"]["load_thresholds"]
    minimum_rssi = params["f1"]["rssi_min_dbm"]
    target_max_load = thresholds["target_after_transfer"]
    ap_config = params["network"]["wifi"]["access_points"]
    proposals = []
    alert = None

    while True:
        statuses = detecter_congestion(working)
        congested = [
            ap_id
            for ap_id, status in statuses.items()
            if status == "congestion"
            and working["aps"][ap_id].get("status", "up") == "up"
        ]
        if not congested:
            break

        before_variance = _load_variance(working)
        options = []
        for source_ap in congested:
            source_load_before = _load_value(working["aps"][source_ap])
            movable = _clients_deplacables(working, source_ap, catalogue, params)
            for client_id in movable:
                if (
                    client_id not in working["rssi_matrix"].index
                    or not set(working["aps"]).issubset(working["rssi_matrix"].columns)
                ):
                    continue
                for target_ap, target_metrics in working["aps"].items():
                    if (
                        target_ap == source_ap
                        or target_metrics.get("status", "up") != "up"
                    ):
                        continue
                    target_rssi = float(
                        working["rssi_matrix"].loc[client_id, target_ap]
                    )
                    if not math.isfinite(target_rssi) or target_rssi < minimum_rssi:
                        continue
                    projected = _project_transfer(
                        working,
                        client_id,
                        source_ap,
                        target_ap,
                        params,
                    )
                    target_load_after = _load_value(
                        projected["aps"][target_ap]
                    )
                    if target_load_after > target_max_load:
                        continue
                    after_variance = _load_variance(projected)
                    if after_variance >= before_variance:
                        continue
                    options.append(
                        {
                            "variance": after_variance,
                            "state": projected,
                            "client": client_id,
                            "source": source_ap,
                            "target": target_ap,
                            "source_before": source_load_before,
                            "target_before": _load_value(working["aps"][target_ap]),
                        }
                    )

        if not options:
            alert = (
                "No legal AP transfer can resolve the current congestion; "
                "technician review is required."
            )
            break

        selected = min(options, key=lambda option: option["variance"])
        next_state = selected["state"]
        source_after = _load_value(next_state["aps"][selected["source"]])
        target_after = _load_value(next_state["aps"][selected["target"]])
        target_network = ap_config[selected["target"]]
        transfer_config = params["f1"]["cross_ap_transfer"]
        proposals.append(
            {
                "client": selected["client"],
                "ap_actuel": selected["source"],
                "ap_propose": selected["target"],
                "load_avant": {
                    "ap_actuel": selected["source_before"],
                    "ap_propose": selected["target_before"],
                },
                "load_apres": {
                    "ap_actuel": source_after,
                    "ap_propose": target_after,
                },
                "ssid_propose": (
                    target_network["ssid"]
                    if transfer_config["join_target_ssid_vlan"]
                    else None
                ),
                "vlan_propose": (
                    target_network["vlan"]
                    if transfer_config["join_target_ssid_vlan"]
                    else None
                ),
                "dhcp_action": (
                    "request_new_address"
                    if transfer_config["request_new_dhcp_address"]
                    else None
                ),
                "justification": (
                    f"Variance falls from {before_variance:.3f} to "
                    f"{selected['variance']:.3f}; load changes from "
                    f"{selected['source_before']:.2f} to {source_after:.2f} "
                    f"on {selected['source']} and from "
                    f"{selected['target_before']:.2f} to {target_after:.2f} "
                    f"on {selected['target']}."
                ),
            }
        )
        current_time = working.get("simulation_time_s", 0)
        next_state.setdefault("client_status", {}).setdefault(
            selected["client"], {}
        )["last_moved_at_s"] = current_time
        working = next_state

    return {
        "propositions": proposals,
        "alerte_technicien": alert,
        "escalate_to_F4": alert is not None,
    }
