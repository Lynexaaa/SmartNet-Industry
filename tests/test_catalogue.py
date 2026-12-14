import csv
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "scripts" / "make_catalogue.py"
CATALOGUE_PATH = ROOT / "data" / "catalogue.csv"
PARAMS_PATH = ROOT / "config" / "params.yaml"


def test_generated_catalogue_matches_project_parameters():
    subprocess.run([sys.executable, str(SCRIPT_PATH)], cwd=ROOT, check=True)
    first_output = CATALOGUE_PATH.read_bytes()
    subprocess.run([sys.executable, str(SCRIPT_PATH)], cwd=ROOT, check=True)
    assert CATALOGUE_PATH.read_bytes() == first_output

    with PARAMS_PATH.open(encoding="utf-8") as params_file:
        params = yaml.safe_load(params_file)
    with CATALOGUE_PATH.open(encoding="utf-8", newline="") as catalogue_file:
        rows = list(csv.DictReader(catalogue_file))

    equipment = params["equipment"]
    catalogue_params = params["catalogue"]
    assert len(rows) == equipment["total"]

    type_counts = Counter(row["type"] for row in rows)
    expected_type_counts = {
        device_type: equipment["counts"][inventory_key]
        for device_type, inventory_key in catalogue_params[
            "inventory_count_keys"
        ].items()
    }
    assert type_counts == expected_type_counts
    assert Counter(row["zone"] for row in rows) == equipment["by_zone"]

    positions_by_zone = catalogue_params["positions_m"]
    for zone, type_counts_by_zone in equipment["zone_type_counts"].items():
        zone_rows = [row for row in rows if row["zone"] == zone]
        assert Counter(row["type"] for row in zone_rows) == {
            catalogue_type: type_counts_by_zone[inventory_key]
            for catalogue_type, inventory_key in catalogue_params[
                "inventory_count_keys"
            ].items()
            if type_counts_by_zone[inventory_key]
        }
        for device_type, expected_positions in positions_by_zone[zone].items():
            actual_positions = [
                (float(row["x_m"]), float(row["y_m"]))
                for row in zone_rows
                if row["type"] == device_type
            ]
            assert actual_positions == [tuple(position) for position in expected_positions]

    stockage_wifi = [
        row
        for row in rows
        if row["zone"] == "stockage" and row["mode_acces"] == "wifi"
    ]
    assert len(stockage_wifi) == catalogue_params["wifi_devices_in_stockage"]

    factory = params["factory"]
    origin = factory["coordinate_origin_m"]
    y_min = origin["y"]
    y_max = y_min + factory["dimensions_m"]["width"]
    x_min = origin["x"]
    for zone, zone_params in factory["zones"].items():
        x_max = x_min + zone_params["length_m"]
        for row in (item for item in rows if item["zone"] == zone):
            assert x_min <= float(row["x_m"]) <= x_max
            assert y_min <= float(row["y_m"]) <= y_max
        x_min = x_max
    assert x_min == origin["x"] + factory["dimensions_m"]["length"]

    alarm_sensors = [
        row
        for row in rows
        if row["type"] == "sensor" and row["alarm_capable"] == "true"
    ]
    assert len(alarm_sensors) == catalogue_params["alarm_capable_sensors"]
    assert all(
        int(row["criticite"]) == catalogue_params["alarm_sensor_criticality"]
        for row in alarm_sensors
    )
