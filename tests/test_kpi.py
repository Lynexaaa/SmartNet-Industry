import csv
from pathlib import Path

import kpi


ROOT = Path(__file__).resolve().parents[1]
KPI_FIELDS = (
    "kpi",
    "cible",
    "valeur_python",
    "valeur_packet_tracer",
    "atteint",
    "coherence_pt_python",
)


def test_kpi_script_generates_required_outputs():
    kpi.main()
    table_path = ROOT / "results" / "kpi_table.csv"
    template_path = ROOT / "data" / "pt_measures_template.csv"
    dashboard_path = ROOT / "results" / "kpi_dashboard.png"
    summary_path = ROOT / "results" / "kpi_summary.md"

    assert table_path.exists()
    assert template_path.exists()
    assert dashboard_path.exists()
    assert dashboard_path.read_bytes().startswith(b"\x89PNG")
    assert summary_path.exists()


def test_kpi_table_has_required_columns_and_rows():
    with (ROOT / "results" / "kpi_table.csv").open(
        newline="", encoding="utf-8-sig"
    ) as csv_file:
        reader = csv.DictReader(csv_file)
        rows = list(reader)

    assert tuple(reader.fieldnames) == KPI_FIELDS
    assert len(rows) >= 12
    assert all(row["valeur_packet_tracer"] for row in rows)
    assert all(row["coherence_pt_python"] for row in rows)


def test_template_has_expected_empty_kpi_rows():
    with (ROOT / "data" / "pt_measures_template.csv").open(
        newline="", encoding="utf-8-sig"
    ) as csv_file:
        rows = list(csv.DictReader(csv_file))

    assert len(rows) >= 12
    assert all(row["valeur"] == "" for row in rows)
    assert {row["scenario"] for row in rows} >= {"S1", "S2", "S3", "S5"}
