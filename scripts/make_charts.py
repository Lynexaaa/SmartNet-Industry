"""Regenerate the F1 and F2 presentation charts."""

import csv
import sys
from pathlib import Path

import matplotlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
matplotlib.use("Agg")

import matplotlib.pyplot as plt

from loaders import load_params
from scripts.f1_chart import generate_chart
from scripts.f2_sensitivity import generate_sensitivity


RESULTS = ROOT / "results"
F1_CSV = RESULTS / "f1_s1.csv"
F1_PNG = RESULTS / "f1_before_after.png"
F2_SUMMARY_CSV = RESULTS / "f2_sensitivity_summary.csv"
F2_PNG = RESULTS / "f2_sensitivity.png"
PALETTE = {
    "before": "#4472C4",
    "after": "#ED7D31",
    "attention": "#FFC000",
    "congestion": "#C00000",
}


def _read_rows(path):
    with path.open(encoding="utf-8", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def _chart_f1(params):
    rows = {row["etat"]: row for row in _read_rows(F1_CSV)}
    before = rows["Avant"]
    after = rows["Après"]
    ap_keys = ("ap_prod", "ap_stock", "ap_sup")
    ap_labels = ("AP1 - Production", "AP2 - Stockage", "AP3 - Supervision")
    before_loads = [float(before[f"charge_{key}"]) for key in ap_keys]
    after_loads = [float(after[f"charge_{key}"]) for key in ap_keys]
    positions = list(range(len(ap_keys)))
    width = 0.36

    figure, axis = plt.subplots(figsize=(12, 6.75))
    axis.bar(
        [position - width / 2 for position in positions],
        before_loads,
        width,
        color=PALETTE["before"],
        label="Avant réaffectation",
    )
    axis.bar(
        [position + width / 2 for position in positions],
        after_loads,
        width,
        color=PALETTE["after"],
        label="Après réaffectation",
    )
    thresholds = params["f1"]["load_thresholds"]
    attention = f"{thresholds['attention']:.2f}".replace(".", ",")
    congestion = f"{thresholds['congestion']:.2f}".replace(".", ",")
    axis.axhline(
        thresholds["attention"],
        color=PALETTE["attention"],
        linestyle="--",
        linewidth=2,
        label=f"Attention ({attention})",
    )
    axis.axhline(
        thresholds["congestion"],
        color=PALETTE["congestion"],
        linestyle="--",
        linewidth=2,
        label=f"Congestion ({congestion})",
    )
    axis.set_xticks(positions, ap_labels)
    axis.set_ylim(0, 1)
    axis.set_xlabel("Point d'accès")
    axis.set_ylabel("Charge AP (indice sans unité)")
    axis.set_title("Rééquilibrage de charge Wi-Fi — scénario S1")
    axis.grid(axis="y", alpha=0.25)
    axis.legend(ncol=2, loc="upper right")
    figure.tight_layout()
    figure.savefig(F1_PNG, dpi=180)
    plt.close(figure)


def _chart_f2():
    rows = _read_rows(F2_SUMMARY_CSV)
    labels_by_profile = {
        "sensor": "Capteur",
        "machine": "Machine",
        "agv": "AGV",
        "camera": "Caméra",
        "terminal": "Terminal",
        "alarm": "Alarme",
        "server": "Serveur",
        "external_link": "Lien externe",
    }
    counts = {}
    margins = {}
    for row in rows:
        profile = row["profil"]
        if profile not in labels_by_profile:
            raise ValueError(f"Unknown F2 profile in results: {profile}")
        counts[profile] = int(row["techs_eligibles"])
        margins[profile] = row["marge"]
    profile_names = tuple(counts)
    profile_labels = [labels_by_profile[name] for name in profile_names]
    values = [counts[name] for name in profile_names]
    total_cases = sum(int(row["cas_testes"]) for row in rows)
    total_switches = sum(int(row["bascules"]) for row in rows)
    word = "basculement" if total_switches <= 1 else "basculements"
    subtitle = (
        f"{total_switches} {word} sur {total_cases} cas testés"
    )
    figure, axis = plt.subplots(figsize=(12, 6.75))
    axis.barh(profile_labels, values, color=PALETTE["before"])
    axis.set_xlim(0, max(values, default=0) + 0.7)
    axis.set_xlabel("Nombre de technologies éligibles")
    axis.set_ylabel("Profil")
    axis.set_title(subtitle)
    figure.suptitle("Technologies éligibles après filtrage par profil")
    axis.grid(axis="x", alpha=0.25)
    if "alarm" not in margins or not margins["alarm"]:
        raise ValueError("Alarm profile margin is missing from F2 summary")
    alarm_index = profile_names.index("alarm")
    axis.annotate(
        f"Marge : {float(margins['alarm']):.3f}",
        xy=(values[alarm_index], alarm_index),
        xytext=(8, 0),
        textcoords="offset points",
        va="center",
    )
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    figure.savefig(F2_PNG, dpi=180)
    plt.close(figure)


def main():
    params = load_params()
    generate_chart()
    generate_sensitivity(params)
    _chart_f1(params)
    _chart_f2()
    print(f"F1 chart: {F1_PNG}")
    print(f"F2 chart: {F2_PNG}")


if __name__ == "__main__":
    main()
