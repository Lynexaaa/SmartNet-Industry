import csv
import math
import re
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
        reader = csv.DictReader(catalogue_file)
        assert reader.fieldnames == [
            "id",
            "type",
            "zone",
            "x_m",
            "y_m",
            "ap",
            "vlan",
            "alimentation",
            "debit_kbps",
            "latence_ms",
            "frequence_s",
            "mobilite",
            "criticite",
            "mode_acces",
            "alarm_capable",
        ]
        rows = list(reader)

    equipment = params["equipment"]
    catalogue_params = params["catalogue"]
    assert len(rows) == 50 == equipment["total"]
    assert len({row["id"] for row in rows}) == len(rows)

    type_zone_counts = {
        "capteur": {"production": 12, "stockage": 8, "supervision": 4},
        "machine": {"production": 4, "stockage": 2, "supervision": 0},
        "agv": {"production": 2, "stockage": 2, "supervision": 0},
        "camera": {"production": 2, "stockage": 1, "supervision": 1},
        "terminal": {"production": 2, "stockage": 1, "supervision": 5},
        "serveur": {"production": 0, "stockage": 0, "supervision": 2},
        "passerelle": {"production": 0, "stockage": 0, "supervision": 2},
    }
    expected_type_counts = {
        device_type: sum(zone_counts.values())
        for device_type, zone_counts in type_zone_counts.items()
    }
    expected_zone_counts = {"production": 22, "stockage": 14, "supervision": 14}

    type_counts = Counter(row["type"] for row in rows)
    assert type_counts == expected_type_counts
    assert Counter(row["zone"] for row in rows) == expected_zone_counts
    for device_type, zone_counts in type_zone_counts.items():
        for zone, expected_count in zone_counts.items():
            assert sum(
                row["type"] == device_type and row["zone"] == zone
                for row in rows
            ) == expected_count

    zone_codes = {"production": "PROD", "stockage": "STOCK", "supervision": "SUP"}
    type_suffixes = {
        "capteur": "SENS",
        "machine": "MACH",
        "agv": "AGV",
        "camera": "CAM",
        "terminal": "TERM",
    }
    for row in rows:
        if row["type"] in type_suffixes:
            pattern = rf"{zone_codes[row['zone']]}-{type_suffixes[row['type']]}-\d{{2}}"
            assert re.fullmatch(pattern, row["id"])
        elif row["type"] == "serveur":
            assert re.fullmatch(r"SRV-0[12]", row["id"])
        else:
            assert re.fullmatch(r"GW-IOT-[12]", row["id"])

    for device_type, suffix in type_suffixes.items():
        for zone, zone_code in zone_codes.items():
            expected_ids = {
                f"{zone_code}-{suffix}-{number:02d}"
                for number in range(1, type_zone_counts[device_type][zone] + 1)
            }
            assert {
                row["id"]
                for row in rows
                if row["type"] == device_type and row["zone"] == zone
            } == expected_ids
    assert {row["id"] for row in rows if row["type"] == "serveur"} == {
        "SRV-01",
        "SRV-02",
    }
    assert {row["id"] for row in rows if row["type"] == "passerelle"} == {
        "GW-IOT-1",
        "GW-IOT-2",
    }

    ap_by_zone = {
        "production": "AP-PROD",
        "stockage": "AP-STOCK",
        "supervision": "AP-SUP",
    }
    vlan_by_zone = {"production": 10, "stockage": 20, "supervision": 30}
    wifi_types = {"machine", "agv", "camera", "terminal"}
    sensor_gateway = {
        "production": "GW-IOT-1",
        "stockage": "GW-IOT-2",
        "supervision": "GW-IOT-2",
    }
    for row in rows:
        if row["type"] in wifi_types:
            assert row["ap"] == ap_by_zone[row["zone"]]
            assert int(row["vlan"]) == vlan_by_zone[row["zone"]]
            assert row["mode_acces"] == "wifi"
        elif row["type"] == "capteur":
            assert row["ap"] == sensor_gateway[row["zone"]]
            assert int(row["vlan"]) == 40
            assert row["mode_acces"] == "gateway"
        elif row["type"] == "serveur":
            assert row["zone"] == "supervision"
            assert row["ap"] == "SW-CORE"
            assert int(row["vlan"]) == 30
            assert row["mode_acces"] == "filaire"
        else:
            assert row["zone"] == "supervision"
            assert row["ap"] == "SW-CORE"
            assert int(row["vlan"]) == 40
            assert row["mode_acces"] == "filaire"

    wifi_clients = Counter(
        row["ap"] for row in rows if row["type"] in wifi_types
    )
    assert wifi_clients == {"AP-PROD": 10, "AP-STOCK": 6, "AP-SUP": 6}
    assert sum(
        row["zone"] == "stockage" and row["type"] in wifi_types for row in rows
    ) == catalogue_params["wifi_devices_in_stockage"] == 6

    factory = params["factory"]
    access_points = factory["access_points"]
    production_ap = factory["zones"]["production"]["access_point"]
    stockage_ap = factory["zones"]["stockage"]["access_point"]
    prod_movable = [
        row
        for row in rows
        if row["zone"] == "production"
        and row["ap"] == production_ap
        and row["type"] in {"camera", "terminal"}
    ]
    overlap_clients = []
    for row in prod_movable:
        x_m, y_m = float(row["x_m"]), float(row["y_m"])
        production_center = access_points["position_m"][production_ap]
        stockage_center = access_points["position_m"][stockage_ap]
        inside_production_radius = (
            math.hypot(x_m - production_center[0], y_m - production_center[1])
            <= access_points["radius_m"][production_ap]
        )
        inside_stockage_radius = (
            math.hypot(x_m - stockage_center[0], y_m - stockage_center[1])
            <= access_points["radius_m"][stockage_ap]
        )
        if inside_production_radius and inside_stockage_radius:
            overlap_clients.append(row["id"])
    assert len(overlap_clients) >= catalogue_params[
        "minimum_movable_clients_in_ap_overlap"
    ] == 3

    origin = factory["coordinate_origin_m"]
    y_min = origin["y"]
    y_max = y_min + factory["dimensions_m"]["width"]
    x_min = origin["x"]
    for zone, zone_params in factory["zones"].items():
        x_max = x_min + zone_params["length_m"]
        for row in (item for item in rows if item["zone"] == zone):
            x_m, y_m = float(row["x_m"]), float(row["y_m"])
            assert x_min <= x_m <= x_max
            assert y_min <= y_m <= y_max
        x_min = x_max
    assert x_min == origin["x"] + factory["dimensions_m"]["length"]

    for row in rows:
        if row["type"] in wifi_types:
            ap = row["ap"]
            ap_x, ap_y = factory["access_points"]["position_m"][ap]
            distance = math.hypot(
                float(row["x_m"]) - ap_x,
                float(row["y_m"]) - ap_y,
            )
            assert distance <= factory["access_points"]["radius_m"][ap]

    positions_by_zone = catalogue_params["positions_m"]
    internal_types = {
        "sensor": "capteur",
        "machine": "machine",
        "agv": "agv",
        "camera": "camera",
        "terminal": "terminal",
        "server": "serveur",
        "iot_gateway": "passerelle",
    }
    for zone, type_positions in positions_by_zone.items():
        for internal_type, expected_positions in type_positions.items():
            actual_positions = [
                (float(row["x_m"]), float(row["y_m"]))
                for row in rows
                if row["zone"] == zone
                and row["type"] == internal_types[internal_type]
            ]
            assert actual_positions == [tuple(position) for position in expected_positions]

    alarm_sensors = [
        row
        for row in rows
        if row["type"] == "capteur" and row["alarm_capable"] == "true"
    ]
    assert len(alarm_sensors) == catalogue_params["alarm_capable_sensors"]
    assert all(
        int(row["criticite"]) == catalogue_params["alarm_sensor_criticality"]
        for row in alarm_sensors
    )
    assert {row["id"] for row in alarm_sensors} == {
        f"PROD-SENS-{number:02d}" for number in range(1, 7)
    }
    assert all(row["alarm_capable"] in {"true", "false"} for row in rows)
    assert all(
        int(row["criticite"]) == 2
        for row in rows
        if row["type"] == "capteur" and row["alarm_capable"] == "false"
    )
    expected_criticality = {
        "capteur": 2,
        "machine": 4,
        "agv": 4,
        "camera": 2,
        "terminal": 3,
    }

    expected_mobility = {
        "capteur": "fixe",
        "machine": "fixe",
        "agv": "tres_mobile",
        "camera": "fixe",
        "terminal": "mobile",
        "serveur": "fixe",
        "passerelle": "fixe",
    }
    for row in rows:
        assert row["zone"] in expected_zone_counts
        assert row["alimentation"] in {"secteur", "pile"}
        assert row["mobilite"] == expected_mobility[row["type"]]
        assert 1 <= int(row["criticite"]) <= 5
        if row["type"] in expected_criticality:
            expected = expected_criticality[row["type"]]
            if row["type"] == "capteur" and row["alarm_capable"] == "true":
                expected = 5
            assert int(row["criticite"]) == expected

    for row in rows:
        if row["type"] == "capteur":
            assert 0 < float(row["debit_kbps"]) < 1
            assert 10 <= int(row["frequence_s"]) <= 60
        elif row["type"] == "machine":
            assert 100 <= int(row["debit_kbps"]) <= 2000
            assert 0 < int(row["latence_ms"]) < 100
        elif row["type"] == "agv":
            assert 1000 <= int(row["debit_kbps"]) <= 10000
            assert 0 < int(row["latence_ms"]) < 50
        elif row["type"] == "camera":
            assert 2000 <= int(row["debit_kbps"]) <= 8000
        elif row["type"] == "terminal":
            assert 1000 <= int(row["debit_kbps"]) <= 20000

    original_catalogue = CATALOGUE_PATH.read_bytes()
    subprocess.run([sys.executable, str(SCRIPT_PATH)], cwd=ROOT, check=True)
    assert CATALOGUE_PATH.read_bytes() == original_catalogue
