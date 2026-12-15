"""Generate the S1 F1 load chart and measurements."""

import csv
import statistics
import sys
from copy import deepcopy
from pathlib import Path

import matplotlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from loaders import load_params
from modules.f1_load import _refresh_ap_metrics, indice_jain, proposer_reaffectation
from simulate import apply_s1, baseline_state


RESULTS = ROOT / "results"
CSV_PATH = RESULTS / "f1_s1.csv"
PNG_PATH = RESULTS / "f1_before_after.png"
AP_IDS = ("AP-PROD", "AP-STOCK", "AP-SUP")
AP_LABELS = ("AP1 - Production", "AP2 - Stockage", "AP3 - Supervision")
CSV_FIELDS = (
    "etat",
    "charge_max",
    "ecart_type",
    "indice_jain",
    "nombre_deplacements",
    "charge_ap_prod",
    "charge_ap_stock",
    "charge_ap_sup",
)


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
        _refresh_ap_metrics(projected, source_ap, params)
        _refresh_ap_metrics(projected, target_ap, params)
    return projected


def _metrics(state, moves):
    loads = [state["aps"][ap_id]["load"] for ap_id in AP_IDS]
    return {
        "charge_max": max(loads),
        "ecart_type": statistics.pstdev(loads),
        "indice_jain": indice_jain(loads),
        "nombre_deplacements": moves,
        "charge_ap_prod": state["aps"]["AP-PROD"]["load"],
        "charge_ap_stock": state["aps"]["AP-STOCK"]["load"],
        "charge_ap_sup": state["aps"]["AP-SUP"]["load"],
    }


def generate_chart():
    params = load_params()
    before = apply_s1(baseline_state())
    proposals = proposer_reaffectation(before)["propositions"]
    after = _apply_proposals(before, proposals)
    before_metrics = _metrics(before, len(proposals))
    after_metrics = _metrics(after, len(proposals))
    rows = [
        {"etat": "Avant", **before_metrics},
        {"etat": "Après", **after_metrics},
    ]

    RESULTS.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    before_loads = [before["aps"][ap_id]["load"] for ap_id in AP_IDS]
    after_loads = [after["aps"][ap_id]["load"] for ap_id in AP_IDS]
    positions = list(range(len(AP_IDS)))
    width = 0.36
    figure, axis = plt.subplots(figsize=(9, 5))
    axis.bar(
        [position - width / 2 for position in positions],
        before_loads,
        width,
        label="Avant réaffectation",
    )
    axis.bar(
        [position + width / 2 for position in positions],
        after_loads,
        width,
        label="Après réaffectation",
    )
    thresholds = params["f1"]["load_thresholds"]
    axis.axhline(
        thresholds["attention"],
        color="orange",
        linestyle="--",
        label="Seuil attention (0,60)",
    )
    axis.axhline(
        thresholds["congestion"],
        color="red",
        linestyle="--",
        label="Seuil congestion (0,80)",
    )
    axis.set_xticks(positions, AP_LABELS)
    axis.set_ylim(0, 1)
    axis.set_ylabel("Charge normalisée")
    axis.set_title("Scénario S1 : charge des points d'accès")
    axis.legend()
    figure.tight_layout()
    figure.savefig(PNG_PATH, dpi=150)
    plt.close(figure)
    return rows


def main():
    rows = generate_chart()
    print(f"Nombre de déplacements proposés : {rows[0]['nombre_deplacements']}")
    print(f"CSV : {CSV_PATH}")
    print(f"Graphique : {PNG_PATH}")


if __name__ == "__main__":
    main()
