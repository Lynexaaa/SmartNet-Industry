"""Replay the integrated F1-F4 factory scenario."""

import argparse
from copy import deepcopy
from pathlib import Path
import tempfile
from typing import Any

from decision_engine import Engine
from loaders import ROOT
from simulate import apply_s1, apply_s3, apply_s5, baseline_state


def build_output(seed: int = 42) -> str:
    """Return a deterministic Markdown replay for one random seed."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    with tempfile.TemporaryDirectory() as folder:
        engine = Engine()
        engine.history_path = Path(folder) / "history.jsonl"
        equipment_id = "NEW-ALARM-01"
        profile = deepcopy(engine.params["f2"]["reference_profiles"]["alarm"])
        profile["equipement"] = equipment_id
        state = baseline_state(seed=seed)
        state["scenario_devices"][equipment_id] = {
            "type": "security_alarm",
            "zone": "production",
            "criticite": profile["criticite"],
        }
        flow_id = f"new:{equipment_id}"
        state["flows_per_equipment"][equipment_id] = [
            {
                "id": flow_id,
                "equipment_id": equipment_id,
                "kind": "alarm",
                "type": "security_alarm",
                "zone": "production",
                "criticite": profile["criticite"],
                "traffic_class": "P0",
                "throughput_mbps": 0.01,
                "ap": "AP-PROD",
            }
        ]
        technology = engine.recommander_technologie(profile)
        selected_technology = technology["classement"][0]
        engine.monitor(state)
        engine.analyze()
        engine.plan()
        classification = engine.findings["F4"]["flow_classifications"][flow_id]

        lines = [
            f"# Global scenario (seed {seed})",
            "",
            "## 1) New equipment and F2 technology recommendation",
            (
                f"- Added {equipment_id} in production with criticality "
                f"{profile['criticite']}."
            ),
            (
                f"- F2 recommends {selected_technology['technologie']} "
                f"(score {selected_technology['score']:.3f}), the highest "
                "scoring eligible technology. "
                f"{technology['explication']}"
            ),
            "",
            "## 2) F4 criticality classification",
            (
                f"- {equipment_id}: {classification['class']}, "
                f"DSCP {classification['dscp']} "
                f"({classification['dscp_decimal']}), "
                f"WMM {classification['wmm_category']}."
            ),
            "",
        ]

        s1_state = apply_s1(state)
        engine.run_cycle(s1_state)
        f1 = engine.findings["F1"]
        lines.extend(
            [
                "## 3) AP-PROD load increase (S1)",
                (
                    f"- F1 congestion alert: {f1['statuses']['AP-PROD']}; "
                    f"load {s1_state['aps']['AP-PROD']['load']:.3f}."
                ),
                "- F1 reassignments:",
            ]
        )
        proposals = f1["result"].get("propositions", [])
        if proposals:
            for proposal in proposals:
                lines.append(
                    f"  - {proposal['client']}: {proposal['ap_actuel']} -> "
                    f"{proposal['ap_propose']}."
                )
        else:
            lines.append(
                f"  - {f1['result'].get('alerte_technicien') or 'No reassignment proposed.'}"
            )
        lines.append("")

        s3_state = apply_s3(s1_state)
        engine.run_cycle(s3_state)
        failures = engine.findings["F3"]["failures"]
        lines.extend(["## 4) AP-STOCK failure and recovery (S3)"])
        recovery_recommendations = [
            item
            for item in engine.recommendations
            if item.function == "F3"
        ]
        if failures:
            for failure in failures:
                impacted = [
                    item["id"] for item in failure["impact"]
                ]
                lines.append(
                    f"- F3 detects {failure['element']} (MTTD "
                    f"{failure['mttd_s']:.0f} s); impacted: "
                    f"{', '.join(impacted)}."
                )
                for proposal in failure["recovery"]["propositions"]:
                    target = proposal.get("ap_propose") or "non récupérable"
                    lines.append(
                        f"  - {proposal['equipement']} -> {target} "
                        f"({proposal['statut']})."
                    )
        else:
            lines.append("- F3 reports no failed element.")

        engine.mode = "simulation"
        recovered_state: dict[str, Any] = deepcopy(s3_state)
        for recommendation in recovery_recommendations:
            action = recommendation.action or {}
            proposal = action.get("proposal")
            if not isinstance(proposal, dict) or not proposal.get("ap_propose"):
                continue
            result = engine.valider(
                recommendation.id,
                "accepted",
                "global-scenario",
            )
            recovered_state = result["state_after"]

        engine.run_cycle(recovered_state)
        post_recovery_f1 = engine.findings["F1"]
        post_recovery_loads = engine.measurements["access_points"]
        lines.append(
            "- F1 recomputes loads after simulated recovery: "
            + ", ".join(
                f"{ap_id}={metrics['load']:.3f}"
                for ap_id, metrics in post_recovery_loads.items()
            )
            + "."
        )
        lines.append(
            f"- F1 status after recovery: "
            f"{post_recovery_f1['statuses']}."
        )
        lines.append("")

        s5_state = apply_s5(recovered_state)
        engine.run_cycle(s5_state)
        f4_recommendation = next(
            (
                item
                for item in engine.recommendations
                if item.function == "F4"
            ),
            None,
        )
        lines.extend(["## 5) Saturated network (S5)"])
        if f4_recommendation is None:
            lines.append("- F4 produced no priority recommendation.")
        else:
            outcome = engine.valider(
                f4_recommendation.id,
                "accepted",
                "global-scenario",
            )
            comparison = outcome["state"]["comparison"]
            alarms = comparison["alarm_metrics"]["priority"]
            losses = comparison["priority_loss_rates"]
            lines.extend(
                [
                    (
                        f"- F4 priority alarm delivery: "
                        f"{alarms['delivery_rate']:.1%}; served first within "
                        f"100 ms: {comparison['alarm_served_first_within_100ms']}."
                    ),
                    (
                        f"- Priority P3 video loss: {losses['P3']:.1%}; "
                        f"P0 loss: {losses['P0']:.1%}; "
                        f"P1 loss: {losses['P1']:.1%}."
                    ),
                    (
                        f"- Video degraded first: "
                        f"{comparison['video_degraded_first']}."
                    ),
                ]
            )

        return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    output = build_output(args.seed)
    output_path = ROOT / "results" / "global_scenario.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(output, encoding="utf-8")
    print(output, end="")


if __name__ == "__main__":
    main()
