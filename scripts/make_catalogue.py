"""Generate the reproducible equipment catalogue from config/params.yaml."""

import csv
import random
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
PARAMS_PATH = ROOT / "config" / "params.yaml"
OUTPUT_PATH = ROOT / "data" / "catalogue.csv"
FIELDS = (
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
)


def _sample_range(rng, value_range):
    if value_range is None:
        return ""
    lower, upper = value_range
    if isinstance(lower, int) and isinstance(upper, int):
        return rng.randint(lower, upper)
    return round(rng.uniform(lower, upper), 2)


def _validate_distribution(params):
    equipment = params["equipment"]
    catalogue = params["catalogue"]
    profiles = catalogue["profiles"]
    count_keys = catalogue["inventory_count_keys"]
    zone_type_counts = equipment["zone_type_counts"]

    totals_by_inventory_type = {
        inventory_key: sum(
            zone_counts.get(inventory_key, 0)
            for zone_counts in zone_type_counts.values()
        )
        for inventory_key in equipment["counts"]
    }
    if totals_by_inventory_type != equipment["counts"]:
        raise ValueError("zone_type_counts must add up to equipment.counts")

    if {
        zone: sum(type_counts.values())
        for zone, type_counts in zone_type_counts.items()
    } != equipment["by_zone"]:
        raise ValueError("zone_type_counts must add up to equipment.by_zone")

    total_rows = sum(equipment["counts"].values())
    if total_rows != equipment["total"]:
        raise ValueError("equipment.counts must add up to equipment.total")

    stockage_wifi_count = sum(
        zone_type_counts["stockage"].get(count_keys[device_type], 0)
        for device_type, profile in profiles.items()
        if profile["mode_acces"] == "wifi"
    )
    if stockage_wifi_count != catalogue["wifi_devices_in_stockage"]:
        raise ValueError(
            "The stockage Wi-Fi allocation must match "
            "catalogue.wifi_devices_in_stockage"
        )

    if len(catalogue["gateway_ids"]) != equipment["counts"]["iot_gateways"]:
        raise ValueError("gateway_ids must match the configured gateway count")

    bounds_by_zone = _zone_bounds(params)
    positions_by_zone = catalogue["positions_m"]
    for zone, type_counts in zone_type_counts.items():
        x_min, x_max, y_min, y_max = bounds_by_zone[zone]
        for inventory_key, count in type_counts.items():
            device_type = next(
                name
                for name, count_key in count_keys.items()
                if count_key == inventory_key
            )
            positions = positions_by_zone[zone][device_type]
            if len(positions) != count:
                raise ValueError(
                    f"{zone}.{device_type} positions must match its configured count"
                )
            if any(
                len(position) != 2
                or not x_min <= position[0] <= x_max
                or not y_min <= position[1] <= y_max
                for position in positions
            ):
                raise ValueError(
                    f"{zone}.{device_type} positions must be inside the zone"
                )


def _zone_bounds(params):
    factory = params["factory"]
    origin = factory["coordinate_origin_m"]
    x_start = origin["x"]
    y_min = origin["y"]
    y_max = y_min + factory["dimensions_m"]["width"]
    bounds = {}

    for zone, zone_params in factory["zones"].items():
        x_end = x_start + zone_params["length_m"]
        bounds[zone] = (x_start, x_end, y_min, y_max)
        x_start = x_end

    if x_start != origin["x"] + factory["dimensions_m"]["length"]:
        raise ValueError("Zone lengths must equal the configured factory length")
    return bounds


def _device_id(device_type, instance, params):
    catalogue = params["catalogue"]
    if device_type == "iot_gateway":
        return catalogue["gateway_ids"][instance - 1]
    if device_type == "server":
        server_params = params["network"]["devices"]["servers"]
        server_ids = [
            server_params["supervision"]["name"],
            server_params["data"]["name"],
        ]
        return server_ids[instance - 1]
    return f"{catalogue['id_prefixes'][device_type]}-{instance:03d}"


def _make_row(device_type, instance, zone, position_index, params, rng):
    profile = params["catalogue"]["profiles"][device_type]
    x_m, y_m = params["catalogue"]["positions_m"][zone][device_type][
        position_index
    ]
    alarm_capable = (
        device_type == "sensor"
        and instance <= params["catalogue"]["alarm_capable_sensors"]
    )

    if profile["mode_acces"] == "wifi":
        access_point = params["factory"]["zones"][zone]["access_point"]
    elif profile["mode_acces"] == "gateway":
        gateway_ids = params["catalogue"]["gateway_ids"]
        access_point = gateway_ids[(instance - 1) % len(gateway_ids)]
    else:
        access_point = ""

    criticality = profile["criticite"]
    if alarm_capable:
        criticality = params["catalogue"]["alarm_sensor_criticality"]

    vlan = params["network"]["vlans"][profile["vlan"]]["id"]
    return {
        "id": _device_id(device_type, instance, params),
        "type": device_type,
        "zone": zone,
        "x_m": x_m,
        "y_m": y_m,
        "ap": access_point,
        "vlan": vlan,
        "alimentation": profile["alimentation"],
        "debit_kbps": _sample_range(rng, profile["debit_kbps"]),
        "latence_ms": _sample_range(rng, profile["latence_ms"]),
        "frequence_s": _sample_range(rng, profile["frequence_s"]),
        "mobilite": profile["mobilite"],
        "criticite": criticality,
        "mode_acces": profile["mode_acces"],
        "alarm_capable": str(alarm_capable).lower(),
    }


def generate_catalogue(params):
    _validate_distribution(params)
    rng = random.Random(params["catalogue"]["seed"])
    instance_counts = {device_type: 0 for device_type in params["catalogue"]["profiles"]}
    zone_type_instance_counts = {
        zone: {device_type: 0 for device_type in instance_counts}
        for zone in params["equipment"]["zone_type_counts"]
    }
    rows = []

    for zone, type_counts in params["equipment"]["zone_type_counts"].items():
        for inventory_key, count in type_counts.items():
            device_type = next(
                name
                for name, count_key in params["catalogue"][
                    "inventory_count_keys"
                ].items()
                if count_key == inventory_key
            )
            for _ in range(count):
                instance_counts[device_type] += 1
                zone_type_instance_counts[zone][device_type] += 1
                rows.append(
                    _make_row(
                        device_type,
                        instance_counts[device_type],
                        zone,
                        zone_type_instance_counts[zone][device_type] - 1,
                        params,
                        rng,
                    )
                )

    if len(rows) != params["equipment"]["total"]:
        raise ValueError("Generated catalogue does not match equipment.total")
    return rows


def main():
    with PARAMS_PATH.open(encoding="utf-8") as params_file:
        params = yaml.safe_load(params_file)

    rows = generate_catalogue(params)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as catalogue_file:
        writer = csv.DictWriter(catalogue_file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
