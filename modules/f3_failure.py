"""F3 failure analysis and recovery planning."""

import json
import math
from collections import namedtuple
from collections.abc import Mapping, Sequence
from copy import deepcopy
from pathlib import Path
from typing import Any

import networkx as nx
import simpy

from loaders import load_catalogue, load_params, load_topologie
from modules.policy_metrics import score_charge as _shared_score_charge


EventLogEntry = namedtuple("EventLogEntry", ("time", "element", "state"))


def score_charge(ap: Mapping[str, Any]) -> float:
    """Return an AP's weighted load using the shared policy metric."""
    return _shared_score_charge(ap, load_params()["f1"])


class DetectionResult(namedtuple("DetectionResultBase", ("log", "mttd"))):
    """Probe event log and mean time to detection."""

    __slots__ = ()

    def __getitem__(self, key):
        if isinstance(key, str):
            aliases = {
                "log": "log",
                "event_log": "log",
                "journal": "log",
                "mttd": "mttd",
                "mean_time_to_detection": "mttd",
            }
            if key not in aliases:
                raise KeyError(key)
            return getattr(self, aliases[key])
        return super().__getitem__(key)


def construire_graphe(topologie: Any, catalogue: Any) -> nx.Graph:
    """Build a NetworkX graph with catalogue metadata and initial link state."""
    if isinstance(topologie, (str, Path)):
        with Path(topologie).open(encoding="utf-8") as topology_file:
            topologie = json.load(topology_file)
    if not isinstance(topologie, Mapping):
        raise TypeError("topologie must be a mapping or a JSON path")

    nodes = topologie.get("nodes")
    links = topologie.get("links")
    if not isinstance(nodes, Sequence) or isinstance(nodes, (str, bytes)):
        raise ValueError("topologie.nodes must be a sequence")
    if not isinstance(links, Sequence) or isinstance(links, (str, bytes)):
        raise ValueError("topologie.links must be a sequence")

    catalogue_rows = {}
    if hasattr(catalogue, "loc") and hasattr(catalogue, "columns"):
        if "id" not in catalogue.columns:
            raise ValueError("catalogue must contain an id column")
        catalogue_rows = {
            str(row["id"]): dict(row)
            for _, row in catalogue.iterrows()
        }
    elif isinstance(catalogue, Mapping):
        values = catalogue.get("rows")
        if isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
            for row in values:
                if isinstance(row, Mapping) and "id" in row:
                    catalogue_rows[str(row["id"])] = dict(row)
        elif "id" in catalogue:
            catalogue_rows[str(catalogue["id"])] = dict(catalogue)
        else:
            catalogue_rows = {
                str(equipment_id): dict(row)
                for equipment_id, row in catalogue.items()
                if isinstance(row, Mapping)
            }
    elif isinstance(catalogue, Sequence) and not isinstance(catalogue, (str, bytes)):
        catalogue_rows = {
            str(row["id"]): dict(row)
            for row in catalogue
            if isinstance(row, Mapping) and "id" in row
        }
    else:
        raise TypeError("catalogue must be a DataFrame, mapping, or sequence")

    graph = nx.Graph()
    for node in nodes:
        if not isinstance(node, Mapping) or not isinstance(node.get("id"), str):
            raise ValueError("Each topology node must contain a string id")

        equipment_id = node["id"]
        catalogue_row = catalogue_rows.get(equipment_id, {})
        graph.add_node(
            equipment_id,
            type=node.get("node_type"),
            category=node.get("category"),
            zone=node.get("zone", catalogue_row.get("zone")),
            criticite=node.get("criticite", catalogue_row.get("criticite")),
            mode_acces=catalogue_row.get("mode_acces"),
            ap=catalogue_row.get("ap", node.get("ap")),
            vlan=node.get("vlan", catalogue_row.get("vlan")),
            ssid=node.get("ssid"),
            state="OK",
        )

    for link in links:
        if not isinstance(link, Mapping):
            raise ValueError("Each topology link must be a mapping")
        source = link.get("source")
        destination = link.get("destination")
        if source not in graph or destination not in graph:
            raise ValueError(
                f"Topology link {link.get('id', '<unknown>')} has an unknown endpoint"
            )

        attributes = {
            key: value
            for key, value in link.items()
            if key not in {"source", "destination"}
        }
        attributes["state"] = "OK"
        graph.add_edge(source, destination, **attributes)

    return graph


def _resolve_element(graph, element):
    if isinstance(element, str):
        if element in graph:
            return "node", element
        for source, destination, attributes in graph.edges(data=True):
            if attributes.get("id") == element:
                return "edge", (source, destination)
        raise KeyError(f"Unknown graph element: {element}")

    if isinstance(element, (list, tuple)) and len(element) == 2:
        source, destination = element
        if graph.has_edge(source, destination):
            return "edge", (source, destination)

    raise KeyError(f"Unknown graph element: {element}")


def _element_attributes(graph, element_kind, element_id):
    if element_kind == "node":
        return graph.nodes[element_id]
    return graph.edges[element_id]


def _probe_answered(
    graph,
    element_kind,
    element_id,
    time,
    t_panne,
    recovery_time=None,
) -> bool:
    attributes = _element_attributes(graph, element_kind, element_id)

    if recovery_time is not None:
        if not isinstance(recovery_time, (int, float)):
            raise ValueError("recovery_time must be numeric")
        if time >= float(recovery_time):
            return True

    answer_schedule = attributes.get("answer_at_s")
    if callable(answer_schedule):
        return bool(answer_schedule(time))
    if answer_schedule is not None:
        if isinstance(answer_schedule, Sequence) and not isinstance(answer_schedule, (str, bytes)):
            return any(time >= float(answer_time) for answer_time in answer_schedule)
        return time >= float(answer_schedule)

    explicit_state = attributes.get("probe_state")
    if explicit_state is not None:
        return str(explicit_state).upper() in {"OK", "UP", "ANSWERED", "AVAILABLE"}

    if callable(t_panne):
        return bool(t_panne(time))
    if isinstance(t_panne, Mapping):
        element_name = (
            element_id
            if element_kind == "node"
            else attributes.get("id", element_id)
        )
        if element_name not in t_panne:
            raise KeyError(f"No failure time for {element_name}")
        return time < float(t_panne[element_name])
    if isinstance(t_panne, Sequence) and not isinstance(t_panne, (str, bytes)):
        return not any(float(failure_time) <= time for failure_time in t_panne)

    if isinstance(t_panne, bool) or not isinstance(t_panne, (int, float)):
        raise ValueError("t_panne must be a finite non-negative number")
    t_panne = float(t_panne)
    if not math.isfinite(t_panne) or t_panne < 0:
        raise ValueError("t_panne must be a finite non-negative number")
    return time < t_panne


def detecter_panne(
    graph: nx.Graph,
    element: Any,
    t_panne: Any,
    periode: float | int | None = None,
    seuil: int | None = None,
    recovery_time: float | int | None = None,
) -> DetectionResult:
    """Run a SimPy probe process and report state changes and MTTD."""
    if not isinstance(graph, nx.Graph):
        raise TypeError("graph must be a NetworkX graph")

    params = load_params()
    f3_params = params["f3"]
    if periode is None:
        periode = f3_params["probe_period_s"]
    if seuil is None:
        seuil = f3_params["failures_to_declare"]

    if isinstance(periode, bool) or not isinstance(periode, (int, float)):
        raise ValueError("periode must be a positive number")
    periode = float(periode)
    if not math.isfinite(periode) or periode <= 0:
        raise ValueError("periode must be a finite positive number")
    if isinstance(seuil, bool) or not isinstance(seuil, int) or seuil <= 0:
        raise ValueError("seuil must be a positive integer")

    element_kind, element_id = _resolve_element(graph, element)
    attributes = _element_attributes(graph, element_kind, element_id)
    element_name = element if isinstance(element, str) else str(element)
    attributes["state"] = "OK"

    environment = simpy.Environment()
    event_log = []
    misses = 0
    mttd = None
    recovered = False

    def probe_process():
        nonlocal misses, mttd, recovered
        while mttd is None and not recovered:
            yield environment.timeout(periode)
            time = float(environment.now)

            if _probe_answered(
                graph,
                element_kind,
                element_id,
                time,
                t_panne,
                recovery_time,
            ):
                if misses:
                    misses = 0
                    attributes["state"] = "OK"
                    event_log.append(EventLogEntry(time, element_name, "OK"))
                    recovered = True
                continue

            misses += 1
            if misses >= seuil:
                attributes["state"] = "DOWN"
                event_log.append(EventLogEntry(time, element_name, "DOWN"))
                if isinstance(t_panne, (int, float)) and not isinstance(t_panne, bool):
                    mttd = time - float(t_panne)
                else:
                    mttd = time
            else:
                attributes["state"] = "SUSPECT"
                event_log.append(EventLogEntry(time, element_name, "SUSPECT"))

    environment.process(probe_process())
    environment.run()
    if mttd is not None and mttd < 0:
        mttd = 0.0
    return DetectionResult(event_log, mttd)


def analyser_impact(
    graph: nx.Graph,
    element_en_panne: Any,
) -> list[dict[str, Any]]:
    """Return equipment that loses its path to SRV-01 after a failure."""
    if not isinstance(graph, nx.Graph):
        raise TypeError("graph must be a NetworkX graph")

    failed_kind, failed_id = _resolve_element(graph, element_en_panne)
    remaining_graph = graph.copy()
    if failed_kind == "node":
        remaining_graph.remove_node(failed_id)
    else:
        remaining_graph.remove_edge(*failed_id)

    server_id = "SRV-01"
    server_available = server_id in remaining_graph
    reachable = (
        nx.node_connected_component(remaining_graph, server_id)
        if server_available
        else set()
    )
    impacted = []
    for equipment_id, attributes in graph.nodes(data=True):
        if attributes.get("category") != "equipment":
            continue
        if equipment_id == failed_id and failed_kind == "node":
            loses_path = True
        else:
            loses_path = not server_available or equipment_id not in reachable
        if loses_path:
            impacted.append(
                {
                    "id": equipment_id,
                    "criticite": attributes.get("criticite", 0) or 0,
                    "zone": attributes.get("zone"),
                }
            )

    return sorted(
        impacted,
        key=lambda item: (-float(item["criticite"]), item["id"]),
    )


def _read_rssi(matrix, equipment_id, ap_id):
    try:
        if hasattr(matrix, "loc"):
            value = matrix.loc[equipment_id, ap_id]
        else:
            value = matrix[equipment_id][ap_id]
    except (KeyError, IndexError, TypeError):
        return None

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
    value = float(value)
    return value if math.isfinite(value) else None


def _ethernet_link_is_up(attributes, link_states):
    link_id = attributes.get("id")
    state = link_states.get(link_id, attributes.get("state", "OK"))
    return str(state).lower() not in {"down", "failed", "suspect", "false"}


def _has_working_wired_uplink(topology_graph, state, ap_id, core_id):
    link_states = state.get("link_states", {})
    wired_graph = nx.Graph()
    wired_graph.add_nodes_from(topology_graph.nodes)
    for source, destination, attributes in topology_graph.edges(data=True):
        if (
            attributes.get("type") == "ethernet"
            and _ethernet_link_is_up(attributes, link_states)
        ):
            wired_graph.add_edge(source, destination)
    return (
        ap_id in wired_graph
        and core_id in wired_graph
        and nx.has_path(wired_graph, ap_id, core_id)
    )


def _projected_ap_metrics(state, ap_id, equipment_id, client_rssi, params):
    ap_metrics = state["aps"][ap_id]
    current_clients = ap_metrics.get("clients")
    if current_clients is None:
        current_clients = [
            client
            for client, associated_ap in state.get("client_to_ap", {}).items()
            if associated_ap == ap_id
        ]
    projected_clients = list(dict.fromkeys(current_clients))
    if equipment_id not in projected_clients:
        projected_clients.append(equipment_id)

    matrix = state["rssi_matrix"]
    rssi_values = [
        _read_rssi(matrix, client, ap_id)
        for client in projected_clients
        if client != equipment_id
    ]
    rssi_values = [value for value in rssi_values if value is not None]
    rssi_values.append(client_rssi)
    mean_rssi = sum(rssi_values) / len(rssi_values)

    throughput = 0.0
    for flow in state.get("flows_per_equipment", {}).get(equipment_id, []):
        throughput += float(flow["throughput_mbps"])
    for flow in state.get("scenario_flows", []):
        if flow.get("equipment_id") == equipment_id:
            throughput += float(flow["throughput_mbps"])
    throughput += float(ap_metrics["throughput_mbps"])

    capacity = float(ap_metrics["capacity_mbps"])
    if not math.isfinite(capacity) or capacity <= 0:
        raise ValueError(f"AP {ap_id} must have positive finite capacity")
    projected = {
        "client_count": len(projected_clients),
        "clients": projected_clients,
        "throughput_mbps": throughput,
        "capacity_mbps": capacity,
        "channel_utilisation": min(1.0, throughput / capacity),
        "mean_rssi_dbm": mean_rssi,
        "retransmission_rate": min(
            1.0,
            max(0.0, params["f1"]["rssi_min_dbm"] - mean_rssi)
            / params["simulation"]["retransmission_signal_range_db"],
        ),
    }
    projected["load"] = score_charge(projected)
    return projected


def _detection_time_s(state, params):
    for key in ("mttd_s", "detection_time_s", "mttd"):
        value = state.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = float(value)
            if math.isfinite(value) and value >= 0:
                return value
    return (
        params["f3"]["probe_period_s"]
        * params["f3"]["failures_to_declare"]
    )


def proposer_reprise(
    state: Mapping[str, Any],
    impactes: Sequence[Any],
) -> dict[str, Any]:
    """Propose safe Wi-Fi reconnections without applying them to state."""
    if not isinstance(state, Mapping) or not isinstance(state.get("aps"), Mapping):
        raise ValueError("state must contain an AP mapping")
    if not isinstance(impactes, Sequence) or isinstance(impactes, (str, bytes)):
        raise TypeError("impactes must be a sequence")

    params = load_params()
    catalogue = load_catalogue()
    catalogue_by_id = catalogue.set_index("id")
    topology_graph = construire_graphe(load_topologie(), catalogue)
    core_id = params["network"]["devices"]["core"]["name"]
    ap_params = params["network"]["wifi"]["access_points"]
    rssi_min = params["f3"]["alternative_ap_rssi_min_dbm"]
    max_load = params["f3"]["alternative_ap_load_max"]
    proposals = []
    working_state = deepcopy(state)

    normalized_impactes = []
    for item in impactes:
        if isinstance(item, str):
            equipment_id = item
            details = {}
        elif isinstance(item, Mapping):
            equipment_id = item.get("id", item.get("equipment_id"))
            details = item
        else:
            raise TypeError("Each impacted item must be an ID or a mapping")
        if not isinstance(equipment_id, str):
            raise ValueError("Each impacted item must contain an equipment ID")
        if equipment_id not in catalogue_by_id.index:
            raise KeyError(f"Unknown impacted equipment: {equipment_id}")
        row = catalogue_by_id.loc[equipment_id]
        criticality = details.get("criticite", row["criticite"])
        if isinstance(criticality, bool) or not isinstance(criticality, (int, float)):
            criticality = float(criticality)
        normalized_impactes.append(
            (equipment_id, float(criticality), row, details)
        )
    normalized_impactes.sort(key=lambda item: (-item[1], item[0]))

    for equipment_id, criticality, row, details in normalized_impactes:
        current_ap = working_state.get("client_to_ap", {}).get(equipment_id, row["ap"])
        proposal = {
            "equipement": equipment_id,
            "criticite": criticality,
            "zone": details.get("zone", row["zone"]),
            "ap_actuel": current_ap,
            "ap_propose": None,
            "statut": "non récupérable, intervention requise",
            "rssi_dbm": None,
            "charge_apres": None,
            "candidats": [],
            "clients_apres": None,
            "rebalancer_f1": False,
            "surcharge_clients": False,
        }

        if (
            row["mode_acces"] != "wifi"
            or equipment_id not in working_state.get("client_to_ap", {})
        ):
            proposals.append(proposal)
            continue

        valid_candidates = []
        for ap_id, ap_metrics in working_state["aps"].items():
            if ap_id == current_ap or ap_id not in ap_params:
                continue
            if str(ap_metrics.get("status", "up")).lower() != "up":
                continue
            if str(
                working_state.get("access_point_status", {}).get(ap_id, "up")
            ).lower() != "up":
                continue
            if not _has_working_wired_uplink(
                topology_graph,
                working_state,
                ap_id,
                core_id,
            ):
                continue
            target_rssi = _read_rssi(
                working_state["rssi_matrix"],
                equipment_id,
                ap_id,
            )
            if target_rssi is None or target_rssi < rssi_min:
                continue

            projected_metrics = _projected_ap_metrics(
                working_state,
                ap_id,
                equipment_id,
                target_rssi,
                params,
            )
            projected_load = projected_metrics["load"]
            if projected_load > max_load:
                continue

            valid_candidates.append(
                {
                    "ap": ap_id,
                    "rssi_dbm": target_rssi,
                    "charge_apres": projected_load,
                    "clients_apres": projected_metrics["client_count"],
                    "metrics": projected_metrics,
                }
            )

        proposal["candidats"] = [
            {
                key: value
                for key, value in candidate.items()
                if key != "metrics"
            }
            for candidate in valid_candidates
        ]
        if valid_candidates:
            selected = max(
                valid_candidates,
                key=lambda candidate: (
                    candidate["rssi_dbm"],
                    -candidate["charge_apres"],
                ),
            )
            ap_id = selected["ap"]
            projected_metrics = selected["metrics"]
            projected_load = selected["charge_apres"]
            target_network = ap_params[ap_id]
            clients_after = selected["clients_apres"]
            working_state["aps"][ap_id].update(projected_metrics)
            working_state["client_to_ap"][equipment_id] = ap_id
            proposal.update(
                {
                    "ap_propose": ap_id,
                    "statut": "reconnexion proposée",
                    "rssi_dbm": selected["rssi_dbm"],
                    "charge_apres": projected_load,
                    "clients_apres": clients_after,
                    "ssid_propose": target_network["ssid"],
                    "vlan_propose": target_network["vlan"],
                    "dhcp_action": "request_new_address",
                    "rebalancer_f1": projected_load > 0.80,
                    "surcharge_clients": (
                        clients_after > params["packet_tracer"]["overload_clients"]
                    ),
                }
            )
        proposals.append(proposal)

    total = len(proposals)
    recovered = sum(item["ap_propose"] is not None for item in proposals)
    critical_threshold = params["f2"]["criticality_warning_threshold"]
    critical = [
        item
        for item in proposals
        if item["criticite"] >= critical_threshold
    ]
    critical_recovered = sum(
        item["ap_propose"] is not None for item in critical
    )
    metrics = {
        "mttr_s": (
            _detection_time_s(state, params)
            + params["f3"]["reconnection_delay_s"]
        ),
        "pourcentage_recupere": 100.0 * recovered / total if total else 0.0,
        "pourcentage_equipements_critiques_recuperes_en_premier": (
            100.0 * critical_recovered / len(critical) if critical else 0.0
        ),
        "propositions_non_executees": True,
    }
    has_unrecoverable = recovered < total
    return {
        "propositions": proposals,
        "alerte_technicien": (
            "Intervention requise pour un ou plusieurs équipements non récupérables."
            if has_unrecoverable
            else None
        ),
        "escalate_to_F4": has_unrecoverable,
        "mode_degrade": has_unrecoverable,
        "f4_action": "cap_P3" if has_unrecoverable else None,
        "metrics": metrics,
    }
