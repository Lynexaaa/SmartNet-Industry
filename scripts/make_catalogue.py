"""Generate the reproducible equipment catalogue from config/params.yaml."""

import csv
import math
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
TYPE_LABELS = {
    "sensor": "capteur",
    "machine": "machine",
    "agv": "agv",
    "camera": "camera",
    "terminal": "terminal",
    "server": "serveur",
    "iot_gateway": "passerelle",
}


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
    factory = params["factory"]
    ap_positions = factory["access_points"]["position_m"]
    ap_radii = factory["access_points"]["radius_m"]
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
            if profiles[device_type]["mode_acces"] == "wifi":
                access_point = factory["zones"][zone]["access_point"]
                center_x, center_y = ap_positions[access_point]
                radius = ap_radii[access_point]
                if any(
                    math.hypot(x - center_x, y - center_y) > radius
                    for x, y in positions
                ):
                    raise ValueError(
                        f"{zone}.{device_type} positions must be inside "
                        f"{access_point}'s coverage radius"
                    )

    configured_wifi_clients = {
        access_point: sum(
            zone_type_counts[zone].get(count_keys[device_type], 0)
            for zone in zone_type_counts
            if factory["zones"][zone]["access_point"] == access_point
            for device_type, profile in profiles.items()
            if profile["mode_acces"] == "wifi"
        )
        for access_point in factory["access_points"]["radius_m"]
    }
    expected_wifi_clients = {
        access_point: details["total"]
        for access_point, details in equipment["wifi_clients_per_ap"].items()
    }
    if configured_wifi_clients != expected_wifi_clients:
        raise ValueError("Wi-Fi client counts must match equipment.wifi_clients_per_ap")

    production_ap = factory["zones"]["production"]["access_point"]
    stockage_ap = factory["zones"]["stockage"]["access_point"]
    production_center = ap_positions[production_ap]
    stockage_center = ap_positions[stockage_ap]
    overlap_candidates = [
        position
        for device_type in ("camera", "terminal")
        if profiles[device_type]["mode_acces"] == "wifi"
        for position in positions_by_zone["production"][device_type]
        if math.hypot(
            position[0] - production_center[0],
            position[1] - production_center[1],
        )
        <= ap_radii[production_ap]
        and math.hypot(
            position[0] - stockage_center[0],
            position[1] - stockage_center[1],
        )
        <= ap_radii[stockage_ap]
    ]
    min_overlap = catalogue["minimum_movable_clients_in_ap_overlap"]
    if len(overlap_candidates) < min_overlap:
        raise ValueError(
            "Production cameras and terminals must include at least "
            f"{min_overlap} clients in AP-PROD/AP-STOCK overlap"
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


def _device_id(device_type, zone, instance, params):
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
    convention = params["equipment"]["naming_convention"]
    zone_code = dict(
        zip(
            params["factory"]["zones"],
            convention["zone_codes"],
        )
    )
    return convention[device_type].replace("ZONE", zone_code[zone]).replace(
        "nn", f"{instance:02d}"
    )


def _gateway_for_zone(zone, params):
    gateways = params["network"]["wifi"]["iot_gateways"]
    matches = [
        gateway_id
        for gateway_id, details in gateways.items()
        if zone in details["sensor_zones"]
    ]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one IoT gateway for {zone}")
    return matches[0]


def _make_row(device_type, instance, total_instance, zone, params, rng):
    profile = params["catalogue"]["profiles"][device_type]
    x_m, y_m = params["catalogue"]["positions_m"][zone][device_type][instance - 1]
    alarm_capable = (
        device_type == "sensor"
        and total_instance <= params["catalogue"]["alarm_capable_sensors"]
    )

    if profile["mode_acces"] == "wifi":
        access_point = params["factory"]["zones"][zone]["access_point"]
    elif profile["mode_acces"] == "gateway":
        access_point = _gateway_for_zone(zone, params)
    else:
        access_point = params["network"]["devices"]["core"]["name"]

    criticality = profile["criticite"]
    if alarm_capable:
        criticality = params["catalogue"]["alarm_sensor_criticality"]

    if profile["vlan"] == "zone_specific":
        vlan = profile["vlan_by_zone"][zone]
    else:
        vlan = params["network"]["vlans"][profile["vlan"]]["id"]
    return {
        "id": _device_id(device_type, zone, instance, params),
        "type": TYPE_LABELS[device_type],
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
    total_instance_counts = {
        device_type: 0 for device_type in params["catalogue"]["profiles"]
    }
    zone_instances = {
        zone: {device_type: 0 for device_type in total_instance_counts}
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
                zone_instances[zone][device_type] += 1
                total_instance_counts[device_type] += 1
                rows.append(
                    _make_row(
                        device_type,
                        zone_instances[zone][device_type],
                        total_instance_counts[device_type],
                        zone,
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
