import csv

from scripts.f3_report import (
    NO_SECONDARY_LINK_ALERT,
    PT_CSV_FIELDS,
    S3_CSV_FIELDS,
    S4_CSV_FIELDS,
    generate_report_data,
    write_reports,
)


EXPECTED_S3_IMPACT = {
    "STOCK-MACH-01",
    "STOCK-MACH-02",
    "STOCK-AGV-01",
    "STOCK-AGV-02",
    "STOCK-CAM-01",
    "STOCK-TERM-01",
}


def test_s3_reports_exact_impact_and_mttd_range():
    s3 = generate_report_data()["s3"]
    row = s3["summary"]

    assert set(row["impacted"].split(";")) == EXPECTED_S3_IMPACT
    assert 20 < row["MTTD"] <= 30
    assert row["recovered"].split(";") == [
        "STOCK-AGV-01",
        "STOCK-AGV-02",
        "STOCK-MACH-01",
        "STOCK-MACH-02",
        "STOCK-TERM-01",
        "STOCK-CAM-01",
    ]
    assert row["not_recovered"] == ""


def test_s3_records_difference_from_packet_tracer_plan():
    report = generate_report_data()["s3"]

    assert report["expected_clients"] == {
        "AP-PROD": 12,
        "AP-STOCK": 0,
        "AP-SUP": 10,
    }
    proposed_aps = {
        proposal["equipement"]: proposal["ap_propose"]
        for proposal in report["proposals"]
    }
    assert proposed_aps != {
        equipment_id: "AP-SUP" for equipment_id in EXPECTED_S3_IMPACT
    }
    assert sum(ap == "AP-PROD" for ap in proposed_aps.values()) == 2
    assert sum(ap == "AP-SUP" for ap in proposed_aps.values()) == 4
    assert report["maram_expected_clients"] == {
        "AP-PROD": 10,
        "AP-STOCK": 0,
        "AP-SUP": 12,
    }


def test_s4_server_link_failure_has_no_recovery_and_recommends_redundancy():
    s4_rows = generate_report_data()["s4"]
    monitoring_case, data_case = s4_rows
    assert monitoring_case["element"] == "SW-CORE:Gi1/0/6->SRV-01"
    impacted_monitoring = set(monitoring_case["impacted"].split(";"))
    assert "SRV-02" in impacted_monitoring
    assert "SRV-01" not in impacted_monitoring
    assert monitoring_case["recovered"] == ""
    assert monitoring_case["not_recovered"] == monitoring_case["impacted"]
    assert monitoring_case["alert"] == NO_SECONDARY_LINK_ALERT
    assert "second switch" in monitoring_case["redundancy_recommendation"].lower()

    assert data_case["element"].endswith("Gi1/0/7->SRV-02")
    assert data_case["impacted"] == "SRV-02"
    assert data_case["recovered"] == ""


def test_report_script_writes_all_csvs_with_required_columns(tmp_path):
    s3_path, s4_path, pt_path, maram_pt_path = write_reports(tmp_path)

    with s3_path.open(encoding="utf-8-sig", newline="") as file:
        s3_reader = csv.DictReader(file)
        assert tuple(s3_reader.fieldnames) == S3_CSV_FIELDS
    with s4_path.open(encoding="utf-8-sig", newline="") as file:
        s4_reader = csv.DictReader(file)
        assert tuple(s4_reader.fieldnames) == S4_CSV_FIELDS
        assert len(list(s4_reader)) == 2
    with pt_path.open(encoding="utf-8-sig", newline="") as file:
        pt_reader = csv.DictReader(file)
        assert tuple(pt_reader.fieldnames) == PT_CSV_FIELDS
        instructions = list(pt_reader)

    assert len(instructions) == 6
    assert [row["ap_propose"] for row in instructions] == [
        "AP-SUP",
        "AP-SUP",
        "AP-PROD",
        "AP-SUP",
        "AP-SUP",
        "AP-PROD",
    ]
    assert instructions[0]["clients_attendus_par_ap"] == (
        "AP-PROD:12;AP-STOCK:0;AP-SUP:10"
    )

    with maram_pt_path.open(encoding="utf-8-sig", newline="") as file:
        maram_reader = csv.DictReader(file)
        assert tuple(maram_reader.fieldnames) == PT_CSV_FIELDS
        maram_instructions = list(maram_reader)
    assert len(maram_instructions) == 6
    assert {row["ap_propose"] for row in maram_instructions} == {"AP-SUP"}
    assert [row["clients_apres"] for row in maram_instructions] == [
        "7",
        "8",
        "9",
        "10",
        "11",
        "12",
    ]
    assert maram_instructions[0]["clients_attendus_par_ap"] == (
        "AP-PROD:10;AP-STOCK:0;AP-SUP:12"
    )
