"""Coordinate the F1-F4 policies through a simulated MAPE-K cycle."""

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import pandas as pd
import simpy

from loaders import ROOT, load_catalogue, load_params, load_topologie
from modules import f1_load, f2_tech, f3_failure, f4_priority


RecommendationStatus = Literal["pending", "accepted", "rejected"]
PolicyFunction = Literal["F1", "F2", "F3", "F4"]
WorkflowMode = Literal["recommandation", "simulation"]


@dataclass
class Recommendation:
    id: str
    function: PolicyFunction
    severity: str
    justification: str
    status: RecommendationStatus
    timestamp: float
    action: dict[str, Any] | None = None


class Engine:
    """Maintain project knowledge and coordinate one policy cycle at a time."""

    def __init__(self, mode: WorkflowMode = "recommandation") -> None:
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
        self._simulation_state: dict[str, Any] | None = None
        self._recommendations_by_id: dict[str, Recommendation] = {}
        self.history_path = ROOT / "data" / "history.jsonl"
        self._mode: WorkflowMode = "recommandation"
        self.mode = mode

    @property
    def mode(self) -> WorkflowMode:
        return self._mode

    @mode.setter
    def mode(self, value: WorkflowMode) -> None:
        if value not in {"recommandation", "simulation"}:
            raise ValueError("mode must be recommandation or simulation")
        self._mode = value
        if value == "simulation" and self._state is not None:
            self._simulation_state = deepcopy(self._state)
        elif value == "recommandation":
            self._simulation_state = None

    def monitor(self, state: Mapping[str, Any]) -> dict[str, Any]:
        """Snapshot network measures and expected sensor-message status."""
        if not isinstance(state, Mapping):
            raise TypeError("state must be a mapping")
        aps = state.get("aps")
        if not isinstance(aps, Mapping):
            raise ValueError("state must contain an AP mapping")

        self._state = deepcopy(dict(state))
        if self.mode == "simulation":
            self._simulation_state = deepcopy(self._state)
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
        f1_result = f1_load.proposer_reaffectation(self._state)
        loads_before = f1_result.get(
            "charges_avant",
            {
                ap_id: float(metrics["load"])
                for ap_id, metrics in self._state["aps"].items()
            },
        )
        loads_after = f1_result.get("charges_apres", loads_before)
        f1_result["charges_avant"] = loads_before
        f1_result["charges_apres"] = loads_after
        f1_result["metriques_avant"] = f1_load.indicateurs_charge(
            loads_before
        )
        f1_result["metriques_apres"] = f1_load.indicateurs_charge(
            loads_after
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
                    action={"type": "F1", "proposal": proposal},
                )
            )
        if (
            self.findings["F1"]["congested_aps"]
            and not f1_result.get("propositions")
        ):
            congested_names = ", ".join(
                self.findings["F1"]["congested_aps"]
            )
            alert = (
                f1_result.get("alerte_technicien")
                or "une réaffectation est à étudier."
            )
            recommendations.append(
                self._recommendation(
                    "F1",
                    "high",
                    f"Congestion détectée sur {congested_names}; {alert}",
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
                        action={
                            "type": "F3",
                            "element": failure["element"],
                            "impact": failure["impact"],
                        },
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
                    self._recommendation(
                        "F3",
                        severity,
                        justification,
                        action={
                            "type": "F3",
                            "element": failure["element"],
                            "impact": failure["impact"],
                            "proposal": proposal,
                        },
                    )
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
                    action={"type": "F4"},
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

    def recommander_technologie(
        self,
        profil: dict[str, Any],
        importance_overrides: Mapping[str, int] | None = None,
    ) -> dict[str, Any]:
        """Call F2 on demand for a technology profile."""
        result = f2_tech.recommander(
            profil,
            importance_overrides=importance_overrides,
        )
        result["explication"] = f2_tech.explain(result)
        self.knowledge_base["history"].append(
            {
                "phase": "F2",
                "timestamp": float(self.env.now),
                "profile": deepcopy(profil),
                "result": deepcopy(result),
            }
        )
        return result

    def simuler_priorites(
        self,
        capacity_mbps: float | None = None,
        p0_cap_percent: float | None = None,
    ) -> dict[str, Any]:
        """Run the F4 queue simulation with optional display parameter overrides."""
        return f4_priority.simuler_file(
            seed=self.params["catalogue"]["seed"],
            capacity_mbps=capacity_mbps,
            p0_cap_percent=p0_cap_percent,
        )

    def classer_flux(
        self,
        flux: Mapping[str, Any],
        alarmes_actives: Mapping[str, float] | None = None,
        temps_s: float | None = None,
    ) -> dict[str, Any]:
        """Classify a flow through F4 at the requested simulation time."""
        return f4_priority.classer_flux(
            flux,
            alarmes_actives=alarmes_actives,
            temps_s=float(self.env.now) if temps_s is None else temps_s,
        )

    def run_cycle(self, state: Mapping[str, Any]) -> list[Recommendation]:
        """Advance simulated time by one period and run Monitor-Analyze-Plan."""
        period = self.params["monitoring_period_s"]
        if isinstance(period, bool) or not isinstance(period, (int, float)) or period <= 0:
            raise ValueError("monitoring_period_s must be positive")
        self.env.run(until=float(self.env.now) + float(period))
        self.monitor(state)
        self.analyze()
        return self.plan()

    def _simulate_action(
        self,
        state: dict[str, Any],
        recommendation: Recommendation,
    ) -> tuple[dict[str, Any], dict[str, Any], bool]:
        action = recommendation.action
        if action is None:
            summary = self._state_summary(state)
            return state, {
                "metric": "state",
                "before": summary,
                "after": deepcopy(summary),
            }, False

        action_type = action.get("type")
        if action_type == "F1":
            proposal = action.get("proposal")
            if not isinstance(proposal, Mapping):
                summary = self._state_summary(state)
                return state, {
                    "metric": "state",
                    "before": summary,
                    "after": deepcopy(summary),
                }, False
            ap_ids = [proposal["ap_actuel"], proposal["ap_propose"]]
            before = self._ap_loads(state, ap_ids)
            after_state = deepcopy(state)
            self._apply_client_move(
                after_state,
                proposal["client"],
                proposal["ap_propose"],
            )
            from simulate import _refresh_derived_state

            _refresh_derived_state(after_state)
            return after_state, {
                "metric": "load",
                "before": before,
                "after": self._ap_loads(after_state, ap_ids),
            }, True

        if action_type == "F3":
            proposal = action.get("proposal")
            impact = action.get("impact", [])
            impacted_ids = sorted(
                item["id"] if isinstance(item, Mapping) else str(item)
                for item in impact
            )
            recovered = set(state.get("recovered_clients", []))
            before_ids = [
                equipment_id
                for equipment_id in impacted_ids
                if equipment_id not in recovered
            ]
            after_state = deepcopy(state)
            if not isinstance(proposal, Mapping) or not proposal.get("ap_propose"):
                return after_state, {
                    "metric": "failure_impact",
                    "before": {
                        "count": len(before_ids),
                        "equipment": before_ids,
                    },
                    "after": {
                        "count": len(before_ids),
                        "equipment": before_ids,
                    },
                }, False

            equipment_id = proposal["equipement"]
            target_ap = proposal["ap_propose"]
            self._apply_client_move(after_state, equipment_id, target_ap)
            recovered.add(equipment_id)
            after_state["recovered_clients"] = sorted(recovered)
            after_ids = [
                item_id for item_id in before_ids if item_id != equipment_id
            ]
            after_state["failure_impact"] = {
                "element": action.get("element"),
                "impacted_equipment": after_ids,
            }
            from simulate import _refresh_derived_state

            _refresh_derived_state(after_state)
            return after_state, {
                "metric": "failure_impact",
                "before": {
                    "count": len(before_ids),
                    "equipment": before_ids,
                },
                "after": {
                    "count": len(after_ids),
                    "equipment": after_ids,
                },
            }, True

        if action_type == "F4":
            result = f4_priority.simuler_file(seed=state.get("seed"))
            before = {
                class_name: metrics["delivery_rate"]
                for class_name, metrics in result["fifo"].items()
            }
            after = {
                class_name: metrics["delivery_rate"]
                for class_name, metrics in result["priority"].items()
            }
            after_state = deepcopy(state)
            after_state["qos_mode"] = "priority"
            after_state["delivery_rate_by_class"] = after
            comparison = {
                "metric": "delivery_rate",
                "before": before,
                "after": after,
                "alarm_metrics": result["metadata"]["alarm_metrics"],
                "alarm_served_first_within_100ms": result["metadata"][
                    "alarm_served_first_within_100ms"
                ],
                "video_degraded_first": result["metadata"][
                    "video_degraded_first"
                ],
                "priority_loss_rates": {
                    class_name: metrics["loss_rate"]
                    for class_name, metrics in result["priority"].items()
                },
            }
            return after_state, {
                **comparison,
            }, True

        raise ValueError(f"Unknown recommendation action: {action_type}")

    @staticmethod
    def _apply_client_move(
        state: dict[str, Any],
        equipment_id: str,
        target_ap: str,
    ) -> None:
        if equipment_id not in state.get("client_to_ap", {}):
            raise ValueError(f"{equipment_id} is not a Wi-Fi client in this state")
        if target_ap not in state.get("aps", {}):
            raise ValueError(f"Unknown target AP: {target_ap}")
        if Engine._is_down(state["aps"][target_ap].get("status", "up")):
            raise ValueError(f"Target AP is not available: {target_ap}")
        if Engine._is_down(
            state.get("access_point_status", {}).get(target_ap, "up")
        ):
            raise ValueError(f"Target AP is not available: {target_ap}")

        state["client_to_ap"][equipment_id] = target_ap
        link_id = f"simulation:{equipment_id}:{target_ap}"
        state.setdefault("client_link_ids", {})[equipment_id] = link_id
        state.setdefault("link_states", {})[link_id] = "up"
        for flows in state.get("flows_per_equipment", {}).values():
            for flow in flows:
                if flow.get("equipment_id") == equipment_id:
                    flow["ap"] = target_ap
        for flow in state.get("scenario_flows", []):
            if flow.get("equipment_id") == equipment_id:
                flow["ap"] = target_ap

    @staticmethod
    def _ap_loads(
        state: Mapping[str, Any],
        ap_ids: Sequence[str],
    ) -> dict[str, float | None]:
        return {
            ap_id: (
                float(state["aps"][ap_id]["load"])
                if state["aps"][ap_id].get("load") is not None
                else None
            )
            for ap_id in ap_ids
        }

    @classmethod
    def _state_summary(cls, state: Mapping[str, Any]) -> dict[str, Any]:
        ap_loads = {
            ap_id: (
                float(metrics["load"])
                if metrics.get("load") is not None
                else None
            )
            for ap_id, metrics in state.get("aps", {}).items()
        }
        failed_aps = sorted(
            ap_id
            for ap_id, status in state.get("access_point_status", {}).items()
            if cls._is_down(status)
        )
        failed_links = sorted(
            link_id
            for link_id, status in state.get("link_states", {}).items()
            if cls._is_down(status)
        )
        return {
            "ap_loads": ap_loads,
            "failed_access_points": failed_aps,
            "failed_links": failed_links,
            "recovered_clients": sorted(state.get("recovered_clients", [])),
            "qos_mode": state.get("qos_mode", "fifo"),
            "delivery_rate_by_class": deepcopy(
                state.get("delivery_rate_by_class", {})
            ),
            "alarm_metrics": deepcopy(state.get("alarm_metrics", {})),
            "failure_impact": deepcopy(state.get("failure_impact", {})),
        }

    def valider(
        self,
        recommendation_id: str,
        decision: RecommendationStatus,
        auteur: str,
    ) -> dict[str, Any]:
        """Record a technician decision and optionally simulate its action."""
        if decision not in {"accepted", "rejected"}:
            raise ValueError("decision must be accepted or rejected")
        if not isinstance(auteur, str) or not auteur.strip():
            raise ValueError("auteur must be a non-empty string")
        recommendation = self._recommendations_by_id.get(recommendation_id)
        if recommendation is None:
            raise KeyError(f"Unknown recommendation: {recommendation_id}")
        if recommendation.status != "pending":
            raise ValueError(
                f"Recommendation {recommendation_id} already has a decision"
            )
        if self._state is None:
            raise RuntimeError("run_cycle(state) must run before valider()")

        base_state = (
            self._simulation_state
            if self.mode == "simulation" and self._simulation_state is not None
            else self._state
        )
        before_state = deepcopy(base_state)
        after_state = deepcopy(base_state)
        applied = False
        if self.mode == "simulation" and decision == "accepted":
            after_state, comparison, applied = self._simulate_action(
                after_state,
                recommendation,
            )
        else:
            summary = self._state_summary(before_state)
            comparison = {
                "metric": "state",
                "before": summary,
                "after": deepcopy(summary),
            }

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "recommendation": recommendation_id,
            "function": recommendation.function,
            "decision": decision,
            "author": auteur.strip(),
            "state": {
                "mode": self.mode,
                "applied": applied,
                "before": self._state_summary(before_state),
                "after": self._state_summary(after_state),
                "comparison": comparison,
            },
        }
        history_path = Path(self.history_path)
        history_path.parent.mkdir(parents=True, exist_ok=True)
        with history_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event, ensure_ascii=False) + "\n")

        if self.mode == "simulation" and applied:
            self._simulation_state = deepcopy(after_state)
        recommendation.status = decision
        self.knowledge_base["history"].append(
            {"phase": "decision", **deepcopy(event)}
        )
        return {
            **event,
            "applied": applied,
            "before": comparison["before"],
            "after": comparison["after"],
            "state_after": after_state,
        }

    def historique(
        self,
        filtre: Mapping[str, Any] | None = None,
    ) -> pd.DataFrame:
        """Read technician decisions as a filterable dashboard DataFrame."""
        columns = [
            "timestamp",
            "recommendation",
            "function",
            "decision",
            "author",
            "state",
        ]
        history_path = Path(self.history_path)
        if not history_path.exists():
            frame = pd.DataFrame(columns=columns)
        else:
            records = []
            with history_path.open(encoding="utf-8") as file:
                for line in file:
                    if line.strip():
                        records.append(json.loads(line))
            frame = pd.DataFrame(records, columns=columns)

        if filtre is None:
            return frame.reset_index(drop=True)
        if not isinstance(filtre, Mapping):
            raise TypeError("filtre must be a mapping")
        for key, value in filtre.items():
            column = "author" if key == "auteur" else key
            if column not in frame.columns:
                raise KeyError(f"Unknown history field: {key}")
            if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
                frame = frame[frame[column].isin(value)]
            else:
                frame = frame[frame[column] == value]
        return frame.reset_index(drop=True)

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
        flow_classifications = {}
        flows = []
        for equipment_flows in state.get("flows_per_equipment", {}).values():
            flows.extend(equipment_flows)
        flows.extend(state.get("scenario_flows", []))

        for flow_index, flow in enumerate(flows):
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
            flow_id = flow.get("id", equipment_id or f"flow-{flow_index}")
            flow_classifications[str(flow_id)] = classification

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
            "flow_classifications": flow_classifications,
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
        action: Mapping[str, Any] | None = None,
    ) -> Recommendation:
        if not justification.strip():
            raise ValueError("recommendation justification must not be empty")
        recommendation = Recommendation(
            id=f"REC-{uuid4().hex}",
            function=function,
            severity=severity,
            justification=justification,
            status="pending",
            timestamp=float(self.env.now),
            action=deepcopy(dict(action)) if action is not None else None,
        )
        self._recommendations_by_id[recommendation.id] = recommendation
        return recommendation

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
