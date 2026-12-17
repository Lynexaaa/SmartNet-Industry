import csv
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
from scripts.pt_export import build_s1, build_s3, build_s5


def _read_pt_state(scenario):
    path = ROOT / "data" / f"pt_state_after_{scenario}.csv"
    if not path.exists():
        pytest.skip("non mesuré")
    with path.open("newline", encoding="utf-8-sig") as csv_file:
        return list(csv.DictReader(csv_file))


def _aliases(row, names):
    for name in names:
        if name in row and row[name] not in (None, ""):
            return str(row[name])
    return None


def _python_after_state(scenario):
    data = {
        "S1": build_s1,
        "S3": build_s3,
        "S5": build_s5,
    }[scenario]()
    state = data["after_state"]
    client_to_ap = state["client_to_ap"]
    catalogue = __import__("loaders", fromlist=["load_catalogue"]).load_catalogue()
    by_id = catalogue.set_index("id")
    params = __import__("loaders", fromlist=["load_params"]).load_params()
    vlan_by_client = {}
    for client_id, ap_id in client_to_ap.items():
        row = by_id.loc[client_id]
        if ap_id in ("AP-PROD", "AP-STOCK", "AP-SUP"):
            vlan_by_client[client_id] = int(
                params["network"]["wifi"]["access_points"][ap_id]["vlan"]
            )
        elif ap_id in params["network"]["wifi"]["iot_gateways"]:
            vlan_by_client[client_id] = int(
                params["network"]["wifi"]["iot_gateways"][ap_id]["vlan"]
            )
        elif str(row["zone"]).lower() in ("production", "stockage", "supervision"):
            vlan_by_client[client_id] = int(
                params["network"]["vlans"][str(row["zone"]).lower()]["id"]
            )
    ap_counts = {
        ap_id: len(
            [
                client_id
                for client_id, associated_ap in client_to_ap.items()
                if associated_ap == ap_id
            ]
        )
        for ap_id in ("AP-PROD", "AP-STOCK", "AP-SUP")
    }
    impacted = set(
        row["equipement"]
        for row in data["rows"]
    )
    return impacted, ap_counts, vlan_by_client


def _compare(scenario):
    pt_rows = _read_pt_state(scenario)
    pt_impacted = set(
        equipment
        for row in pt_rows
        if (equipment := _aliases(row, ("equipement", "equipment", "id", "client")))
    )
    pt_ap_counts = {}
    pt_vlan_by_client = {}
    for row in pt_rows:
        equipment = _aliases(row, ("equipement", "equipment", "id", "client"))
        ap_id = _aliases(row, ("ap_propose", "ap", "ap_actuel"))
        vlan = _aliases(row, ("vlan", "vlan_id"))
        if ap_id:
            pt_ap_counts[ap_id] = pt_ap_counts.get(ap_id, 0) + 1
        if equipment and vlan:
            try:
                pt_vlan_by_client[equipment] = int(vlan)
            except ValueError:
                continue
    python_impacted, python_ap_counts, python_vlan_by_client = (
        _python_after_state(scenario)
    )
    assert pt_impacted == python_impacted
    for ap_id in ("AP-PROD", "AP-STOCK", "AP-SUP"):
        assert pt_ap_counts.get(ap_id, 0) == python_ap_counts[ap_id]
    for equipment_id, vlan in python_vlan_by_client.items():
        if equipment_id in pt_vlan_by_client:
            assert pt_vlan_by_client[equipment_id] == vlan


@pytest.mark.parametrize("scenario", ("S1", "S3", "S5"))
def test_packet_tracer_after_state_matches_python(scenario):
    _compare(scenario)
