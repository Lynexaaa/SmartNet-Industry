"""F3 failure analysis and recovery planning."""

import json
import math
from collections import namedtuple
from collections.abc import Mapping, Sequence
from pathlib import Path

import networkx as nx
import simpy

from loaders import load_params


EventLogEntry = namedtuple("EventLogEntry", ("time", "element", "state"))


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


def construire_graphe(topologie, catalogue):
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
            zone=node.get("zone", catalogue_row.get("zone")),
            criticite=node.get("criticite", catalogue_row.get("criticite")),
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
    graph,
    element,
    t_panne,
    periode=None,
    seuil=None,
    recovery_time=None,
):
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


def analyser_impact():
    raise NotImplementedError


def proposer_reprise():
    raise NotImplementedError
