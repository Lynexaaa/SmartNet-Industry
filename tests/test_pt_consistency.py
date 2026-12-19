"""Compare Maram's Packet Tracer state files with the Python after-state.

Two separate checks, because Maram may send either a short file (only the
equipment that moved) or a complete one (all 22 Wi-Fi clients):

* touched equipment: every instructed equipment is listed on the expected AP,
  SSID and VLAN, and every other listed Wi-Fi client is still on its Python AP;
* AP counts: compared only when the file lists all the Wi-Fi clients,
  otherwise the test is skipped (a partial file cannot give a count).

Without data/pt_state_after_<scenario>.csv the tests are skipped: «non mesuré».
"""

import csv
from functools import lru_cache
from pathlib import Path

import pytest

from scripts.pt_export import _network, build_s1, build_s3, build_s5

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
AP_IDS = ("AP-PROD", "AP-STOCK", "AP-SUP")
BUILDERS = {"S1": build_s1, "S3": build_s3, "S5": build_s5}
EQUIPMENT_KEYS = ("equipement", "equipment", "id", "client")
AP_KEYS = ("ap", "ap_propose")
SSID_KEYS = ("ssid",)
VLAN_KEYS = ("vlan", "vlan_id")


def _read_pt_state(scenario, directory=None):
    """Read data/pt_state_after_<scenario>.csv, or skip when it is missing."""
    directory = Path(directory) if directory else DATA_DIR
    for name in (f"pt_state_after_{scenario}.csv", f"pt_state_after_{scenario.lower()}.csv"):
        path = directory / name
        if path.exists():
            break
    else:
        pytest.skip("non mesuré")
    with path.open(newline="", encoding="utf-8-sig") as csv_file:
        rows = list(csv.DictReader(csv_file))
    if not rows:
        pytest.skip("non mesuré : relevé vide")
    return rows


def _first(row, names):
    """Return the first non-empty value among the given column names."""
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return None


def _pt_by_equipment(pt_rows):
    """Index the Packet Tracer rows by equipment id (header names normalised)."""
    indexed = {}
    for raw in pt_rows:
        row = {str(key).strip().lower(): value for key, value in raw.items() if key}
        equipment = _first(row, EQUIPMENT_KEYS)
        if not equipment:
            continue
        vlan = _first(row, VLAN_KEYS)
        indexed[equipment] = {
            "ap": _first(row, AP_KEYS),
            "ssid": _first(row, SSID_KEYS),
            "vlan": int(vlan) if vlan and vlan.isdigit() else None,
        }
    return indexed


@lru_cache(maxsize=None)
def _python_expected(scenario):
    """Return (instructed rows by equipment, Wi-Fi client -> AP, clients per AP)."""
    data = BUILDERS[scenario]()
    instructed = {
        row["equipement"]: row for row in data["rows"] if row["ap_propose"]
    }
    wifi_clients = {
        client: ap_id
        for client, ap_id in data["after_state"]["client_to_ap"].items()
        if ap_id in AP_IDS
    }
    ap_counts = {
        ap_id: sum(1 for value in wifi_clients.values() if value == ap_id)
        for ap_id in AP_IDS
    }
    return instructed, wifi_clients, ap_counts


def check_touched_equipment(scenario, pt_rows):
    """Instructed equipment is on its target AP; other listed clients unchanged."""
    instructed, wifi_clients, _ = _python_expected(scenario)
    pt = _pt_by_equipment(pt_rows)

    missing = sorted(set(instructed) - set(pt))
    assert not missing, f"{scenario}: équipements absents du relevé : {missing}"

    for equipment, row in instructed.items():
        found = pt[equipment]
        assert found["ap"] in (None, row["ap_propose"]), (
            f"{scenario} {equipment}: AP {found['ap']} au lieu de {row['ap_propose']}"
        )
        assert found["ssid"] in (None, row["ssid"]), (
            f"{scenario} {equipment}: SSID {found['ssid']} au lieu de {row['ssid']}"
        )
        assert found["vlan"] in (None, int(row["vlan"])), (
            f"{scenario} {equipment}: VLAN {found['vlan']} au lieu de {row['vlan']}"
        )

    for equipment, found in pt.items():
        if equipment in instructed or equipment not in wifi_clients:
            continue
        assert found["ap"] in (None, wifi_clients[equipment]), (
            f"{scenario} {equipment}: AP {found['ap']} au lieu de "
            f"{wifi_clients[equipment]}"
        )
        expected_vlan = int(_network(wifi_clients[equipment])[1])
        assert found["vlan"] in (None, expected_vlan), (
            f"{scenario} {equipment}: VLAN {found['vlan']} au lieu de {expected_vlan}"
        )


def check_ap_counts(scenario, pt_rows):
    """Clients per AP match Python; skipped when the file is not complete."""
    _, wifi_clients, python_counts = _python_expected(scenario)
    pt = _pt_by_equipment(pt_rows)
    if not set(wifi_clients) <= set(pt):
        pytest.skip(
            f"{scenario}: relevé partiel ({len(pt)} équipements), "
            "décompte par AP non vérifiable"
        )
    pt_counts = {
        ap_id: sum(
            1
            for equipment, found in pt.items()
            if equipment in wifi_clients and found["ap"] == ap_id
        )
        for ap_id in AP_IDS
    }
    assert pt_counts == python_counts, (
        f"{scenario}: clients par AP {pt_counts} au lieu de {python_counts}"
    )


@pytest.mark.parametrize("scenario", ("S1", "S3", "S5"))
def test_touched_equipment_matches_python(scenario):
    check_touched_equipment(scenario, _read_pt_state(scenario))


@pytest.mark.parametrize("scenario", ("S1", "S3", "S5"))
def test_ap_counts_match_python(scenario):
    check_ap_counts(scenario, _read_pt_state(scenario))


# --- Tests of the comparison logic itself -------------------------------
# These rows are generated from the Python after-state. They check that the
# two comparisons above behave correctly on a short file, a complete file and
# a wrong file. They are NOT Packet Tracer measurements.


def _synthetic_state(scenario, complete):
    instructed, wifi_clients, _ = _python_expected(scenario)
    equipment_ids = list(wifi_clients) if complete else list(instructed)
    rows = []
    for equipment in equipment_ids:
        ap_id = instructed[equipment]["ap_propose"] if equipment in instructed else wifi_clients[equipment]
        ssid, vlan = _network(ap_id)
        rows.append(
            {"equipment": equipment, "ap": ap_id, "ssid": ssid, "vlan": str(vlan), "ip": ""}
        )
    return rows


def test_logic_short_file_passes_touched_check_and_skips_counts():
    rows = _synthetic_state("S1", complete=False)
    assert len(rows) == 1
    check_touched_equipment("S1", rows)
    with pytest.raises(pytest.skip.Exception):
        check_ap_counts("S1", rows)


@pytest.mark.parametrize("scenario", ("S1", "S3"))
def test_logic_complete_file_passes_both_checks(scenario):
    rows = _synthetic_state(scenario, complete=True)
    assert len(rows) == 22
    check_touched_equipment(scenario, rows)
    check_ap_counts(scenario, rows)


def test_logic_wrong_ap_is_detected():
    rows = _synthetic_state("S1", complete=True)
    moved = next(row for row in rows if row["equipment"] == "PROD-TERM-01")
    moved["ap"] = "AP-PROD"
    with pytest.raises(AssertionError):
        check_touched_equipment("S1", rows)
    with pytest.raises(AssertionError):
        check_ap_counts("S1", rows)


def test_logic_missing_instructed_equipment_is_detected():
    rows = [row for row in _synthetic_state("S3", complete=True) if row["equipment"] != "STOCK-CAM-01"]
    with pytest.raises(AssertionError):
        check_touched_equipment("S3", rows)


def test_state_file_is_read_with_newline_and_bom(tmp_path):
    path = tmp_path / "pt_state_after_S1.csv"
    path.write_text("equipment,ap,ssid,vlan,ip\r\nPROD-TERM-01,AP-STOCK,INDUSTRIE-STOCK,20,192.168.20.30\r\n", encoding="utf-8-sig", newline="")
    rows = _read_pt_state("S1", tmp_path)
    assert rows[0]["equipment"] == "PROD-TERM-01"
    check_touched_equipment("S1", rows)
