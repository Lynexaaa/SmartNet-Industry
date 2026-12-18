"""Generate the project KPI table, chart, and French summary."""

from copy import deepcopy
import csv
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent

from decision_engine import Engine
from loaders import load_params
from modules import f1_load
from modules.f4_priority import simuler_file
from scripts.pt_export import _coherence
from simulate import apply_s1, apply_s3, apply_s4, apply_s5, baseline_state


SEED = 42
KPI_FIELDS = (
    "kpi",
    "cible",
    "valeur_python",
    "valeur_packet_tracer",
    "atteint",
    "coherence_pt_python",
)


def _number(value: float, decimals: int = 3) -> str:
    return f"{float(value):.{decimals}f}"


def _coherence_for(scenario: str) -> str:
    if scenario in ("S1", "S3", "S5"):
        return _coherence(scenario)
    return "non mesure"


def _packet_measures() -> dict[tuple[str, str], str]:
    path = ROOT / "data" / "pt_measures.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as csv_file:
        rows = csv.DictReader(csv_file)
        result = {}
        for row in rows:
            scenario = str(row.get("scenario", "")).strip()
            kpi = str(row.get("kpi", "")).strip()
            value = str(row.get("valeur", "")).strip()
            if kpi:
                result[(scenario, kpi)] = value
                result[("", kpi)] = value
        return result


def _packet_value(
    measures: dict[tuple[str, str], str],
    scenario: str,
    kpi_name: str,
) -> str:
    value = measures.get((scenario, kpi_name))
    if value:
        return value
    return "non mesuré"


def _add_row(
    rows: list[dict[str, str]],
    kpi_name: str,
    target: str,
    python_value: str,
    reached: bool,
    scenario: str,
    packet_measures: dict[tuple[str, str], str],
) -> None:
    rows.append(
        {
            "kpi": kpi_name,
            "cible": target,
            "valeur_python": python_value,
            "valeur_packet_tracer": _packet_value(
                packet_measures, scenario, kpi_name
            ),
            "atteint": "oui" if reached else "non",
            "coherence_pt_python": _coherence_for(scenario),
        }
    )


def _f1_agreement(engine: Engine) -> dict[str, dict[str, float]]:
    state = apply_s1(baseline_state(seed=SEED))
    engine.run_cycle(state)
    finding = engine.findings["F1"]["result"]
    before_loads = finding["charges_avant"]
    after_loads = finding["charges_apres"]
    before = f1_load.indicateurs_charge(before_loads)
    after = f1_load.indicateurs_charge(after_loads)
    return {"before": before, "after": after}


def _f2_agreement(engine: Engine) -> float:
    expectations = {
        "sensor": ("Zigbee", False, []),
        "machine": ("Wi-Fi", True, []),
        "agv": ("Wi-Fi", False, []),
        "camera": ("Wi-Fi", True, []),
        "terminal": ("Wi-Fi", False, []),
        "alarm": ("4G/5G", True, ["4G/5G"]),
        "server": (None, True, []),
        "external_link": ("4G/5G", True, []),
    }
    matches = 0
    for name, profile in engine.params["f2"]["reference_profiles"].items():
        result = engine.recommander_technologie(deepcopy(profile))
        top, wired, required = expectations[name]
        ranked = [item["technologie"] for item in result["classement"]]
        top_matches = top is None or (ranked and ranked[0] == top)
        wired_matches = result["filaire_recommande"] is wired
        required_matches = set(required).issubset(set(ranked))
        matches += int(top_matches and wired_matches and required_matches)
    return 100.0 * matches / len(expectations)


def _f3_metrics(engine: Engine) -> tuple[dict[str, Any], dict[str, Any]]:
    state = apply_s3(baseline_state(seed=SEED))
    engine.run_cycle(state)
    failure = engine.findings["F3"]["failures"][0]
    return failure["recovery"]["metrics"], failure


def build_kpi_table() -> list[dict[str, str]]:
    """Build the KPI rows used by the CSV, chart, and summary."""
    params = load_params()
    engine = Engine()
    packet_measures = _packet_measures()
    rows: list[dict[str, str]] = []

    f1 = _f1_agreement(engine)
    before = f1["before"]
    after = f1["after"]
    max_limit = params["kpi_targets"]["maximum_ap_load_exclusive"]
    jain_limit = params["kpi_targets"]["jain_index_exclusive_minimum"]
    _add_row(
        rows, "F1 S1 - charge maximale AP", f"< {max_limit:.2f}",
        _number(after["max_load"]), after["max_load"] < max_limit, "S1",
        packet_measures,
    )
    _add_row(
        rows, "F1 S1 - indice de Jain", f"> {jain_limit:.2f}",
        _number(after["jain_index"]), after["jain_index"] > jain_limit, "S1",
        packet_measures,
    )
    _add_row(
        rows, "F1 S1 - ecart-type charge avant", "minimiser",
        _number(before["standard_deviation"]), True, "S1", packet_measures,
    )
    _add_row(
        rows, "F1 S1 - ecart-type charge apres",
        f"< avant ({_number(before['standard_deviation'])})",
        _number(after["standard_deviation"]),
        after["standard_deviation"] < before["standard_deviation"],
        "S1",
        packet_measures,
    )

    f2_agreement = _f2_agreement(engine)
    f2_target = params["kpi_targets"]["f2_agreement_percent"]
    _add_row(
        rows, "F2 S2 - accord sur 8 profils", f"{f2_target:.0f} %",
        _number(f2_agreement, 1), f2_agreement >= f2_target, "S2",
        packet_measures,
    )

    f3_metrics, f3_failure = _f3_metrics(engine)
    mttd_target = params["kpi_targets"]["mttd_target_s"]
    mttr_target = params["kpi_targets"]["mttr_target_s"]
    mttd = float(f3_failure["mttd_s"])
    mttr = float(f3_metrics["mttr_s"])
    recovered = float(f3_metrics["pourcentage_recupere"])
    critical_first = float(
        f3_metrics["pourcentage_equipements_critiques_recuperes_en_premier"]
    )
    _add_row(
        rows, "F3 S3 - MTTD", f"<= {mttd_target:.0f} s",
        _number(mttd, 1), mttd <= mttd_target, "S3", packet_measures,
    )
    _add_row(
        rows, "F3 S3 - MTTR", f"< {mttr_target:.0f} s",
        _number(mttr, 1), mttr < mttr_target, "S3", packet_measures,
    )
    _add_row(
        rows, "F3 S3 - pourcentage recupere", "100 %",
        _number(recovered, 1), recovered >= 100.0, "S3", packet_measures,
    )
    _add_row(
        rows, "F3 S3 - pourcentage critiques recuperes en premier",
        "100 %",
        _number(critical_first, 1),
        critical_first >= 100.0,
        "S3",
        packet_measures,
    )

    s4_state = apply_s4(baseline_state(seed=SEED))
    engine.run_cycle(s4_state)

    engine.mode = "simulation"
    s5_state = apply_s5(baseline_state(seed=SEED))
    engine.run_cycle(s5_state)
    f4_recommendation = next(
        item for item in engine.recommendations
        if item.function == "F4"
    )
    outcome = engine.valider(
        f4_recommendation.id,
        "accepted",
        "kpi-python",
    )
    comparison = outcome["state"]["comparison"]
    priority = simuler_file(seed=SEED)["priority"]
    alarm = comparison["alarm_metrics"]["priority"]
    target_alarm = params["kpi_targets"]["alarm_delivery_percent"]
    alarm_delivery = 100.0 * float(alarm["delivery_rate"])
    _add_row(
        rows, "F4 S5 - livraison des alarmes", f"{target_alarm:.0f} %",
        _number(alarm_delivery, 1),
        alarm_delivery >= target_alarm,
        "S5",
        packet_measures,
    )
    p0_delay = float(priority["P0"]["mean_delay_ms"])
    p1_delay = float(priority["P1"]["mean_delay_ms"])
    latency_target = float(params["f4"]["targets"]["p0_p1_max_latency_ms"])
    _add_row(
        rows, "F4 S5 - delai P0", f"<= {latency_target:.0f} ms",
        _number(p0_delay, 1), p0_delay <= latency_target,
        "S5", packet_measures,
    )
    _add_row(
        rows, "F4 S5 - delai P1", f"<= {latency_target:.0f} ms",
        _number(p1_delay, 1), p1_delay <= latency_target,
        "S5", packet_measures,
    )
    for class_name in ("P0", "P1", "P2", "P3"):
        loss = 100.0 * float(priority[class_name]["loss_rate"])
        target = "0 %" if class_name in ("P0", "P1") else "mesurer"
        reached = loss == 0.0 if class_name in ("P0", "P1") else True
        _add_row(
            rows, f"F4 S5 - perte {class_name}", target,
            _number(loss, 1), reached, "S5", packet_measures,
        )

    return rows


def write_template() -> None:
    """Write the empty Packet Tracer measurement template."""
    rows = [
        ("S1", "F1 S1 - charge maximale AP", "<"),
        ("S1", "F1 S1 - indice de Jain", "ratio"),
        ("S1", "F1 S1 - ecart-type charge avant", "ratio"),
        ("S1", "F1 S1 - ecart-type charge apres", "ratio"),
        ("S2", "F2 S2 - accord sur 8 profils", "%"),
        ("S3", "F3 S3 - MTTD", "s"),
        ("S3", "F3 S3 - MTTR", "s"),
        ("S3", "F3 S3 - pourcentage recupere", "%"),
        ("S3", "F3 S3 - pourcentage critiques recuperes en premier", "%"),
        ("S5", "F4 S5 - livraison des alarmes", "%"),
        ("S5", "F4 S5 - delai P0", "ms"),
        ("S5", "F4 S5 - delai P1", "ms"),
        ("S5", "F4 S5 - perte P0", "%"),
        ("S5", "F4 S5 - perte P1", "%"),
        ("S5", "F4 S5 - perte P2", "%"),
        ("S5", "F4 S5 - perte P3", "%"),
    ]
    path = ROOT / "data" / "pt_measures_template.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=("scenario", "kpi", "valeur", "unite", "remarque"),
        )
        writer.writeheader()
        for scenario, kpi, unit in rows:
            writer.writerow(
                {
                    "scenario": scenario,
                    "kpi": kpi,
                    "valeur": "",
                    "unite": unit,
                    "remarque": "",
                }
            )


def write_kpi_csv(rows: list[dict[str, str]]) -> None:
    """Write the KPI table to results/kpi_table.csv."""
    results = ROOT / "results"
    results.mkdir(parents=True, exist_ok=True)
    path = results / "kpi_table.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=KPI_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _chart_value(value: str) -> float:
    try:
        return float(value)
    except ValueError:
        return 0.0


def _target_value(target: str) -> float:
    text = target.replace("<=", "").replace("<", "").replace(">", "")
    text = text.replace("%", "").replace("s", "").replace("ms", "")
    text = text.strip().split()[0]
    if text == "mesurer":
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def write_dashboard(rows: list[dict[str, str]]) -> None:
    """Write the target-versus-value KPI dashboard."""
    grouped = {}
    for row in rows:
        function = str(row["kpi"]).split()[0]
        grouped.setdefault(function, []).append(row)

    figure, axes = plt.subplots(2, 2, figsize=(12, 8))
    axes = axes.ravel()
    for axis, function in zip(axes, ("F1", "F2", "F3", "F4")):
        function_rows = grouped.get(function, [])
        labels = [
            row["kpi"].split(" - ", 1)[-1]
            for row in function_rows
        ]
        targets = [_target_value(row["cible"]) for row in function_rows]
        values = [_chart_value(row["valeur_python"]) for row in function_rows]
        x_positions = range(len(labels))
        axis.bar(
            [position - 0.18 for position in x_positions],
            targets,
            width=0.36,
            label="Cible",
            color="#7f8c8d",
        )
        axis.bar(
            [position + 0.18 for position in x_positions],
            values,
            width=0.36,
            label="Valeur Python",
            color="#2c7fb8",
        )
        axis.set_title(function)
        axis.set_xticks(list(x_positions), labels, rotation=35, ha="right")
        axis.grid(axis="y", linestyle="--", alpha=0.3)
        axis.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(ROOT / "results" / "kpi_dashboard.png", dpi=150)
    plt.close(figure)


def write_summary(rows: list[dict[str, str]]) -> None:
    """Write the short French KPI summary."""
    lines = []
    for function in ("F1", "F2", "F3", "F4"):
        function_rows = [
            row for row in rows
            if str(row["kpi"]).startswith(function)
        ]
        parts = [
            f"{row['kpi'].split(' - ', 1)[-1]} = "
            f"{row['valeur_python']}"
            for row in function_rows
        ]
        lines.append(
            f"{function} : " + "; ".join(parts) + "."
        )
    (ROOT / "results" / "kpi_summary.md").write_text(
        "\n\n".join(lines) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    """Generate every KPI deliverable."""
    write_template()
    rows = build_kpi_table()
    write_kpi_csv(rows)
    write_dashboard(rows)
    write_summary(rows)


if __name__ == "__main__":
    main()
