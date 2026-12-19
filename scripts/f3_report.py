"""Generate F3 S3/S4 metrics and Packet Tracer recovery instructions."""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from loaders import load_catalogue, load_params, load_topologie
from modules.f3_failure import (
    analyser_impact,
    construire_graphe,
    detecter_panne,
    proposer_reprise,
)
from simulate import apply_s3, baseline_state


RESULTS = ROOT / "results"
# Failure instant used for MTTD: the same as decision_engine (t_panne=0), so the
# CSV files, the KPI table and the dashboard always show the same value.
FAILURE_TIME_S = 0
S3_CSV_FIELDS = (
    "element",
    "MTTD",
    "MTTR",
    "impacted",
    "recovered",
    "critical_recovered_first",
    "not_recovered",
    "alert",
    "redundancy_recommendation",
)
S4_CSV_FIELDS = S3_CSV_FIELDS
PT_CSV_FIELDS = (
    "equipement",
    "ap_actuel",
    "ap_propose",
    "ssid",
    "vlan",
    "dhcp_action",
    "clients_apres",
    "clients_attendus_par_ap",
)
SERVER_LINK_CASES = (
    ("SW-CORE:Gi1/0/6->SRV-01", "SRV-01"),
    ("SW-CORE:Gi1/0/7->SRV-02", "SRV-02"),
)
NO_SECONDARY_LINK_ALERT = "non récupérable sans lien secondaire"
REDUNDANCY_RECOMMENDATION = (
    "Ajouter un second lien indépendant vers le serveur ou un second switch."
)


def _new_graph():
    return construire_graphe(load_topologie(), load_catalogue())


def _names(items):
    return [item["id"] for item in items]


def _summarize(element, mttd, mttr, impacted, proposals, alert="", recommendation=""):
    recovered_ids = [
        proposal["equipement"]
        for proposal in proposals
        if proposal.get("ap_propose")
    ]
    recovered_set = set(recovered_ids)
    impacted_ids = _names(impacted)
    critical_threshold = load_params()["f2"]["criticality_warning_threshold"]
    critical_impacted = [
        item
        for item in impacted
        if item["criticite"] >= critical_threshold
    ]
    critical_recovered = sum(
        proposal["ap_propose"] is not None
        for proposal in proposals
        if proposal["criticite"] >= critical_threshold
    )
    return {
        "element": element,
        "MTTD": mttd,
        "MTTR": mttr,
        "impacted": ";".join(impacted_ids),
        "recovered": ";".join(recovered_ids),
        "critical_recovered_first": (
            100.0 * critical_recovered / len(critical_impacted)
            if critical_impacted
            else 0.0
        ),
        "not_recovered": ";".join(
            equipment_id
            for equipment_id in impacted_ids
            if equipment_id not in recovered_set
        ),
        "alert": alert,
        "redundancy_recommendation": recommendation,
    }


def _run_s3(seed=42):
    params = load_params()
    graph = _new_graph()
    detection = detecter_panne(graph, "AP-STOCK", FAILURE_TIME_S)

    state = apply_s3(baseline_state(seed=seed))
    state["mttd_s"] = detection.mttd
    impact = analyser_impact(_new_graph(), "AP-STOCK")
    recovery = proposer_reprise(state, impact)
    summary = _summarize(
        "AP-STOCK:Gi1/0/2",
        detection.mttd,
        recovery["metrics"]["mttr_s"],
        impact,
        recovery["propositions"],
        alert=recovery["alerte_technicien"] or "",
    )

    expected_clients = {
        ap_id: metrics["client_count"]
        for ap_id, metrics in state["aps"].items()
    }
    maram_expected_clients = expected_clients.copy()
    instructions = []
    maram_instructions = []
    for proposal in recovery["propositions"]:
        target_ap = proposal["ap_propose"]
        if target_ap is not None:
            expected_clients[target_ap] += 1
        instruction = {
            "equipement": proposal["equipement"],
            "ap_actuel": proposal["ap_actuel"],
            "ap_propose": target_ap or "",
            "ssid": proposal.get("ssid_propose", ""),
            "vlan": proposal.get("vlan_propose", ""),
            "dhcp_action": proposal.get("dhcp_action", ""),
            "clients_apres": proposal.get("clients_apres", ""),
        }
        instructions.append(instruction)

        maram_ap = "AP-SUP"
        maram_expected_clients[maram_ap] += 1
        maram_network = params["network"]["wifi"]["access_points"][maram_ap]
        maram_instructions.append(
            {
                "equipement": proposal["equipement"],
                "ap_actuel": proposal["ap_actuel"],
                "ap_propose": maram_ap,
                "ssid": maram_network["ssid"],
                "vlan": maram_network["vlan"],
                "dhcp_action": "request_new_address",
                "clients_apres": maram_expected_clients[maram_ap],
            }
        )

    expected_summary = ";".join(
        f"{ap_id}:{expected_clients[ap_id]}"
        for ap_id in ("AP-PROD", "AP-STOCK", "AP-SUP")
    )
    maram_expected_summary = ";".join(
        f"{ap_id}:{maram_expected_clients[ap_id]}"
        for ap_id in ("AP-PROD", "AP-STOCK", "AP-SUP")
    )
    for instruction in instructions:
        instruction["clients_attendus_par_ap"] = expected_summary
    for instruction in maram_instructions:
        instruction["clients_attendus_par_ap"] = maram_expected_summary

    return {
        "summary": summary,
        "proposals": recovery["propositions"],
        "instructions": instructions,
        "expected_clients": expected_clients,
        "maram_instructions": maram_instructions,
        "maram_expected_clients": maram_expected_clients,
        "detection": detection,
    }


def _run_s4_link(link_id):
    graph = _new_graph()
    detection = detecter_panne(graph, link_id, FAILURE_TIME_S)
    impact = analyser_impact(_new_graph(), link_id)
    impacted_ids = _names(impact)
    no_recovery_proposals = [
        {
            "equipement": equipment_id,
            "criticite": item["criticite"],
            "ap_propose": None,
        }
        for equipment_id, item in zip(impacted_ids, impact)
    ]
    summary = _summarize(
        link_id,
        detection.mttd,
        "",
        impact,
        no_recovery_proposals,
        alert=NO_SECONDARY_LINK_ALERT,
        recommendation=REDUNDANCY_RECOMMENDATION,
    )
    summary["critical_recovered_first"] = 0.0
    return summary


def generate_report_data(seed=42):
    s3 = _run_s3(seed)
    s4 = [
        _run_s4_link(link_id)
        for link_id, _ in SERVER_LINK_CASES
    ]
    return {"s3": s3, "s4": s4}


def _write_csv(path, fieldnames, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_reports(results_dir=RESULTS, seed=42):
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    data = generate_report_data(seed)

    s3_path = results_dir / "f3_s3.csv"
    s4_path = results_dir / "f3_s4.csv"
    pt_path = results_dir / "pt_instructions_S3.csv"
    maram_pt_path = results_dir / "pt_instructions_S3_variante_maram.csv"
    _write_csv(s3_path, S3_CSV_FIELDS, [data["s3"]["summary"]])
    _write_csv(s4_path, S4_CSV_FIELDS, data["s4"])
    _write_csv(pt_path, PT_CSV_FIELDS, data["s3"]["instructions"])
    _write_csv(
        maram_pt_path,
        PT_CSV_FIELDS,
        data["s3"]["maram_instructions"],
    )
    return s3_path, s4_path, pt_path, maram_pt_path


def main():
    paths = write_reports()
    for path in paths:
        print(f"CSV: {path}")
    expected = generate_report_data()["s3"]["expected_clients"]
    print(f"S3 expected clients per AP: {expected}")
    print(
        "The main S3 instructions use the F3 split plan; the separate "
        "Maram-variant CSV sends all six clients to AP-SUP."
    )


if __name__ == "__main__":
    main()
