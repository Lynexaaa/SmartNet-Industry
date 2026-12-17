"""Coordinate the F1-F4 policies through a simulated MAPE-K cycle."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import simpy

from loaders import ROOT, load_catalogue, load_params, load_topologie
from modules import f1_load, f2_tech, f3_failure, f4_priority


RecommendationStatus = Literal["pending", "accepted", "rejected"]
PolicyFunction = Literal["F1", "F2", "F3", "F4"]


@dataclass
class Recommendation:
    id: str
    function: PolicyFunction
    severity: str
    justification: str
    status: RecommendationStatus
    timestamp: float


class Engine:
    """Maintain project knowledge and coordinate one policy cycle at a time."""

    def __init__(self) -> None:
        params = load_params()
        inventory = load_catalogue()
        topology = load_topologie()
        with (ROOT / "data" / "techs.json").open(encoding="utf-8") as file:
            technologies = json.load(file)
        qos_rules = pd.read_csv(
            ROOT / "data" / "qos_table.csv",
            encoding="utf-8-sig",
        )

        self.params = params
        self.env = simpy.Environment()
        self.knowledge_base: dict[str, Any] = {
            "inventory": inventory,
            "thresholds": deepcopy(params),
            "technologies": technologies,
            "qos_rules": qos_rules,
            "topology": topology,
            "history": [],
        }
        self.measurements: dict[str, Any] | None = None
        self.findings: dict[str, Any] | None = None
        self.recommendations: list[Recommendation] = []
        self._state: dict[str, Any] | None = None
        self._recommendation_counter = 0

    def monitor(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """Snapshot network measures and expected sensor-message status."""
        if not isinstance(state, Mapping):
            raise TypeError("state must be a mapping")
        aps = state.get("aps")
        if not isinstance(aps, Mapping):
            raise ValueError("state must contain an AP mapping")

        self._state = deepcopy(dict(state))
        inventory = self.knowledge_base["inventory"]
        sensor_rows = inventory[
            inventory["type"].astype(str).str.lower().str.contains(
                "sensor|capteur",
                regex=True,
            )
        ]
        sensor_ids = sensor_rows["id"].astype(str).tolist()
        sensor_messages = state.get("sensor_messages")
        missing_sensor_ids: list[str] = []
        received_sensor_ids: list[str] = []

        if isinstance(sensor_messages, Mapping):
            for sensor_id in sensor_ids:
                value = sensor_messages.get(sensor_id)
                if self._message_received(value):
                    received_sensor_ids.append(sensor_id)
                elif sensor_id in sensor_messages:
                    missing_sensor_ids.append(sensor_id)
        elif isinstance(sensor_messages, Sequence) and not isinstance(
            sensor_messages, (str, bytes)
        ):
            received_sensor_ids = [
                sensor_id
                for sensor_id in sensor_messages
                if sensor_id in sensor_ids
            ]
            missing_sensor_ids = sorted(
                set(sensor_ids).difference(received_sensor_ids)
            )
        elif sensor_messages is not None:
            raise TypeError("sensor_messages must be a mapping or sequence")

        measurements = {
            "timestamp": float(self.env.now),
            "access_points": {
                ap_id: {
                    key: deepcopy(metrics.get(key))
                    for key in (
                        "status",
                        "load",
                        "client_count",
                        "clients",
                        "throughput_mbps",
                        "channel_utilisation",
                        "retransmission_rate",
                        "mean_rssi_dbm",
                    )
                }
                for ap_id, metrics in aps.items()
            },
            "access_point_status": deepcopy(
                state.get("access_point_status", {})
            ),
            "link_states": deepcopy(state.get("link_states", {})),
            "rssi_matrix": deepcopy(state.get("rssi_matrix")),
            "traffic_per_class": deepcopy(state.get("traffic_per_class", {})),
            "expected_sensor_messages": sensor_ids,
            "received_sensor_messages": received_sensor_ids,
            "missing_sensor_messages": missing_sensor_ids,
            "scenario_events": deepcopy(state.get("scenario_events", [])),
        }
        self.measurements = measurements
        self.knowledge_base["history"].append(
            {
                "phase": "monitor",
                "timestamp": float(self.env.now),
                "measurements": deepcopy(measurements),
            }
        )
        return measurements

    def analyze(self) -> dict[str, Any]:
        """Run F1 congestion, F3 heartbeat, and F4 queue-status analysis."""
        if self._state is None or self.measurements is None:
            raise RuntimeError("monitor(state) must run before analyze()")

        congestion_status = f1_load.detecter_congestion(self._state)
        congested_aps = [
            ap_id
            for ap_id, status in congestion_status.items()
            if status == "congestion"
        ]
        f1_result = (
            f1_load.proposer_reaffectation(self._state)
            if congested_aps
            else {"propositions": [], "alerte_technicien": None}
        )
        f3_result = self._analyze_failures(self._state)
        f4_result = self._analyze_priority(self._state)
        self.findings = {
            "F1": {
                "statuses": congestion_status,
                "congested_aps": congested_aps,
                "result": f1_result,
            },
            "F3": f3_result,
            "F4": f4_result,
        }
        self.knowledge_base["history"].append(
            {
                "phase": "analyze",
                "timestamp": float(self.env.now),
                "findings": deepcopy(self.findings),
            }
        )
        return self.findings

    def plan(self) -> list[Recommendation]:
        """Create pending, justified recommendations from the latest analysis."""
        if self.findings is None:
            raise RuntimeError("analyze() must run before plan()")

        recommendations: list[Recommendation] = []
        f1_result = self.findings["F1"]["result"]
        for proposal in f1_result.get("propositions", []):
            equipment = proposal.get("equipement", "équipement")
            justification = proposal.get("justification") or (
                f"Réaffectation F1 proposée pour {equipment} afin de réduire "
                "la charge de l'AP congestionné."
            )
            recommendations.append(
                self._recommendation(
                    "F1",
                    "high",
                    justification,
                )
            )
        if (
            self.findings["F1"]["congested_aps"]
            and not f1_result.get("propositions")
        ):
            recommendations.append(
                self._recommendation(
                    "F1",
                    "high",
                    f"Congestion détectée sur {', '.join(self.findings['F1']['congested_aps'])}; "
                    f"{f1_result.get('alerte_technicien') or 'une réaffectation est à étudier.'}",
                )
            )

        for failure in self.findings["F3"]["failures"]:
            recovery = failure["recovery"]
            proposals = recovery.get("propositions", [])
            if not proposals:
                recommendations.append(
                    self._recommendation(
                        "F3",
                        "critical",
                        f"Panne détectée sur {failure['element']} après "
                        f"{failure['mttd_s']:g} s; vérifier le lien et intervenir.",
                    )
                )
                continue
            for proposal in proposals:
                equipment = proposal["equipement"]
                target_ap = proposal.get("ap_propose")
                if target_ap is None:
                    justification = (
                        f"{equipment} est impacté par la panne de {failure['element']}; "
                        f"aucun AP alternatif valide ({proposal['statut']})."
                    )
                    severity = "critical"
                else:
                    justification = (
                        f"{equipment} est impacté par la panne de {failure['element']}; "
                        f"reconnexion proposée vers {target_ap} avec un RSSI de "
                        f"{proposal['rssi_dbm']:g} dBm et une charge projetée de "
                        f"{proposal['charge_apres']:.2f}."
                    )
                    severity = (
                        "critical"
                        if proposal["criticite"]
                        >= self.params["f2"]["criticality_warning_threshold"]
                        else "high"
                    )
                recommendations.append(
                    self._recommendation("F3", severity, justification)
                )

        f4_result = self.findings["F4"]
        if f4_result["congested"]:
            ap_details = ", ".join(
                f"{ap_id} ({load:.2f})"
                for ap_id, load in f4_result["congested_aps"].items()
            )
            details = ap_details or ", ".join(f4_result["saturated_links"])
            recommendations.append(
                self._recommendation(
                    "F4",
                    "high",
                    f"Congestion F4 détectée sur {details}; appliquer la "
                    "classification P0-P3 et limiter P3 selon les seuils configurés.",
                )
            )

        self.recommendations = recommendations
        self.knowledge_base["history"].append(
            {
                "phase": "plan",
                "timestamp": float(self.env.now),
                "recommendations": deepcopy(recommendations),
            }
        )
        return recommendations

    def recommander_technologie(self, profil: dict[str, Any]) -> dict[str, Any]:
        """Call F2 on demand for a technology profile."""
        result = f2_tech.recommander(profil)
        self.knowledge_base["history"].append(
            {
                "phase": "F2",
                "timestamp": float(self.env.now),
                "profile": deepcopy(profil),
                "result": deepcopy(result),
            }
        )
        return result

    def run_cycle(self, state: Mapping[str, Any]) -> list[Recommendation]:
        """Advance simulated time by one period and run Monitor-Analyze-Plan."""
        period = self.params["monitoring_period_s"]
        if isinstance(period, bool) or not isinstance(period, (int, float)) or period <= 0:
            raise ValueError("monitoring_period_s must be positive")
        self.env.run(until=float(self.env.now) + float(period))
        self.monitor(state)
        self.analyze()
        return self.plan()

    def _analyze_failures(self, state: Mapping[str, Any]) -> dict[str, Any]:
        graph = f3_failure.construire_graphe(
            self.knowledge_base["topology"],
            self.knowledge_base["inventory"],
        )
        access_point_status = state.get("access_point_status", {})
        device_status = state.get("device_status", {})
        gateway_status = state.get("gateway_status", {})
        scenario_devices = state.get("scenario_devices", {})
        down_sensors = set(self.measurements["missing_sensor_messages"])
        down_nodes: list[str] = []

        for node_id in graph.nodes:
            status = access_point_status.get(node_id)
            if status is None and isinstance(gateway_status, Mapping):
                status = gateway_status.get(node_id)
            if status is None and isinstance(device_status, Mapping):
                status = device_status.get(node_id)
            if status is None and isinstance(scenario_devices, Mapping):
                status = scenario_devices.get(node_id)
            if status is None and node_id in state.get("aps", {}):
                status = state["aps"][node_id].get("status")

            if node_id in down_sensors:
                status = "down"
            is_down = self._is_down(status)
            graph.nodes[node_id]["probe_state"] = "DOWN" if is_down else "OK"
            if is_down:
                down_nodes.append(node_id)

        link_states = state.get("link_states", {})
        down_edges: list[str] = []
        for source, destination, attributes in graph.edges(data=True):
            link_id = attributes.get("id")
            status = link_states.get(link_id, "up")
            is_down = self._is_down(status)
            attributes["probe_state"] = "DOWN" if is_down else "OK"
            if (
                is_down
                and source not in down_nodes
                and destination not in down_nodes
                and isinstance(link_id, str)
            ):
                down_edges.append(link_id)

        params = self.params["f3"]
        failures = []
        for element in [*down_nodes, *down_edges]:
            detection = f3_failure.detecter_panne(
                graph,
                element,
                t_panne=0,
                periode=params["probe_period_s"],
                seuil=params["failures_to_declare"],
            )
            if detection.mttd is None:
                continue
            impact = f3_failure.analyser_impact(graph, element)
            recovery_state = deepcopy(dict(state))
            recovery_state["mttd_s"] = detection.mttd
            recovery = f3_failure.proposer_reprise(recovery_state, impact)
            failures.append(
                {
                    "element": element,
                    "event_log": detection.log,
                    "mttd_s": detection.mttd,
                    "impact": impact,
                    "recovery": recovery,
                }
            )
        return {
            "failures": failures,
            "failed_nodes": down_nodes,
            "failed_links": down_edges,
        }

    def _analyze_priority(self, state: Mapping[str, Any]) -> dict[str, Any]:
        inventory = self.knowledge_base["inventory"].set_index("id")
        active_alarms = self._active_alarms(state, inventory)
        flow_types = {"P0": "security_alarm"}
        classified_counts = {class_name: 0 for class_name in ("P0", "P1", "P2", "P3")}
        flows = []
        for equipment_flows in state.get("flows_per_equipment", {}).values():
            flows.extend(equipment_flows)
        flows.extend(state.get("scenario_flows", []))

        for flow in flows:
            equipment_id = flow.get("equipment_id")
            row = inventory.loc[equipment_id] if equipment_id in inventory.index else None
            traffic_class = flow.get("traffic_class")
            flow_type = flow.get("type")
            if flow_type is None and traffic_class == "P0":
                flow_type = flow_types["P0"]
            elif flow_type is None and row is not None:
                flow_type = row["type"]
            if flow_type is None:
                flow_type = {
                    "P1": "machine",
                    "P2": "sensor",
                    "P3": "camera",
                }.get(traffic_class, "unknown")
            flow_data = dict(flow)
            flow_data["type"] = flow_type
            if row is not None and "zone" not in flow_data:
                flow_data["zone"] = row["zone"]
            classification = f4_priority.classer_flux(
                flow_data,
                alarmes_actives=active_alarms,
                temps_s=float(self.env.now),
            )
            classified_counts[classification["class"]] += 1

        threshold = self.params["f1"]["load_thresholds"]["congestion"]
        congested_aps = {}
        for ap_id, metrics in state.get("aps", {}).items():
            load = metrics.get("load")
            is_up = not self._is_down(
                state.get("access_point_status", {}).get(ap_id, "up")
            )
            if is_up and isinstance(load, (int, float)) and load >= threshold:
                congested_aps[ap_id] = float(load)
        saturated_links = list(state.get("saturated_links", []))
        return {
            "congested": bool(congested_aps or saturated_links),
            "congested_aps": congested_aps,
            "saturated_links": saturated_links,
            "classified_flow_counts": classified_counts,
            "traffic_per_class": deepcopy(state.get("traffic_per_class", {})),
        }

    @staticmethod
    def _active_alarms(
        state: Mapping[str, Any],
        inventory: pd.DataFrame,
    ) -> dict[str, float]:
        alarms = dict(state.get("active_alarms", {}))
        for event in state.get("scenario_events", []):
            if event.get("event") != "alarm_during_video":
                continue
            equipment_id = event.get("alarm_equipment_id")
            if equipment_id not in inventory.index:
                continue
            zone = inventory.loc[equipment_id, "zone"]
            alarms.setdefault(zone, float(event.get("time_s", 0)))
        return alarms

    def _recommendation(
        self,
        function: PolicyFunction,
        severity: str,
        justification: str,
    ) -> Recommendation:
        if not justification.strip():
            raise ValueError("recommendation justification must not be empty")
        self._recommendation_counter += 1
        return Recommendation(
            id=f"REC-{self._recommendation_counter:04d}",
            function=function,
            severity=severity,
            justification=justification,
            status="pending",
            timestamp=float(self.env.now),
        )

    @staticmethod
    def _is_down(status: Any) -> bool:
        return str(status).strip().lower() in {
            "down",
            "failed",
            "suspect",
            "false",
            "0",
        }

    @classmethod
    def _message_received(cls, value: Any) -> bool:
        if isinstance(value, Mapping):
            value = value.get(
                "state",
                value.get("received", value.get("ok", False)),
            )
        if isinstance(value, str):
            return value.strip().lower() not in {
                "",
                "down",
                "failed",
                "missing",
                "false",
                "0",
            }
        return bool(value)
