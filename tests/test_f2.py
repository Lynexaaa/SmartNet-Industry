import pytest

from loaders import load_params
from modules.f2_tech import explain, recommander


REFERENCE_EXPECTATIONS = {
    "sensor": {"top": ["Zigbee"], "wired": False, "required": []},
    "machine": {"top": ["Wi-Fi"], "wired": True, "required": []},
    "agv": {"top": ["Wi-Fi"], "wired": False, "required": []},
    "camera": {"top": ["Wi-Fi"], "wired": True, "required": []},
    "terminal": {"top": ["Wi-Fi"], "wired": False, "required": []},
    "alarm": {"top": ["4G/5G"], "wired": True, "required": ["4G/5G"]},
    "server": {"top": [], "wired": True, "required": []},
    "external_link": {"top": ["4G/5G"], "wired": True, "required": []},
}


@pytest.fixture(scope="module")
def reference_results():
    profiles = load_params()["f2"]["reference_profiles"]
    return {
        name: recommander(profile)
        for name, profile in profiles.items()
    }


def _matches_reference(name, result):
    expected = REFERENCE_EXPECTATIONS[name]
    ranking = result["classement"]
    ranked_technologies = {item["technologie"] for item in ranking}
    if expected["top"] and ranking[0]["technologie"] not in expected["top"]:
        return False
    if result["filaire_recommande"] is not expected["wired"]:
        return False
    return set(expected["required"]).issubset(ranked_technologies)


def test_d7_example_ranks_lorawan():
    profile = {
        "portee_m": 120,
        "debit_kbps": 0.1,
        "latence_ms": 60000,
        "frequence_s": 300,
        "mobilite": "fixe",
        "alimentation": "pile",
        "criticite": 2,
        "besoin_externe": False,
    }

    result = recommander(profile)
    ranking = {item["technologie"]: item for item in result["classement"]}
    eliminated = {item["technologie"]: item["raison"] for item in result["elimines"]}

    assert result["classement"][0]["technologie"] == "LoRaWAN"
    assert ranking["LoRaWAN"]["score"] == pytest.approx(66 / 90, abs=1e-12)
    assert abs(ranking["LoRaWAN"]["score"] - 0.73) < 0.05
    importance = {
        criterion: detail["importance"]
        for criterion, detail in ranking["LoRaWAN"]["contributions"].items()
    }
    assert importance == {
        "portee": 5,
        "debit": 1,
        "energie": 5,
        "mobilite": 2,
        "latence": 1,
        "frequence": 1,
        "fiabilite": 3,
    }
    assert sum(
        detail["contribution"]
        for detail in ranking["LoRaWAN"]["contributions"].values()
    ) == pytest.approx(ranking["LoRaWAN"]["score"])
    for technology in ("Wi-Fi", "BLE", "Zigbee"):
        assert technology in eliminated
        assert "portée maximale dépassée" in eliminated[technology]
    assert "4G/5G" in eliminated and "Besoin externe" in eliminated["4G/5G"]
    assert set(ranking) == {"LoRaWAN"}
    assert result["alternative"] == "Zigbee avec routeurs relais"
    assert result["avertissements"] == []
    assert result["filaire_recommande"] is False


def test_importance_override_updates_contributions():
    profile = load_params()["f2"]["reference_profiles"]["sensor"].copy()

    result = recommander(
        profile,
        importance_overrides={"portee": 1},
    )

    assert result["classement"]
    assert all(
        item["contributions"]["portee"]["importance"] == 1
        for item in result["classement"]
    )


def test_sat_recommends_wired_fallback():
    profile = {
        "portee_m": 120,
        "debit_kbps": 0.1,
        "latence_ms": 60000,
        "frequence_s": 300,
        "mobilite": "fixe",
        "alimentation": "secteur",
        "criticite": 3,
        "besoin_externe": True,
    }

    result = recommander(profile, method="sat")

    assert result["filaire_recommande"] is True
    assert result["radio_fallback"] == result["classement"][0]["technologie"]
    assert result["avertissements"]
    assert 0 <= result["classement"][0]["score"] <= 1


@pytest.mark.parametrize(
    "profile_name",
    REFERENCE_EXPECTATIONS,
    ids=REFERENCE_EXPECTATIONS,
)
def test_c2_reference_profile(profile_name, reference_results):
    assert _matches_reference(profile_name, reference_results[profile_name])


def test_c2_agreement_percentage(reference_results):
    matches = sum(
        _matches_reference(name, result)
        for name, result in reference_results.items()
    )
    percentage = 100 * matches / len(REFERENCE_EXPECTATIONS)

    print(f"Accord C.2 : {percentage:.0f}% ({matches}/8)")
    assert percentage == 100


def test_sensor_distance_alternatives():
    params = load_params()
    profile = params["f2"]["reference_profiles"]["sensor"].copy()
    short_distance = params["f2"]["sensor_short_distance_m"]
    profile["portee_m"] = short_distance
    short_result = recommander(profile)
    profile["frequence_s"] = params["scenarios"]["S2"]["interval_s"]
    profile["portee_m"] = params["scenarios"]["S2"]["distance_m"]
    wide_result = recommander(profile)

    assert short_result["classement"][0]["technologie"] == "BLE"
    assert wide_result["classement"][0]["technologie"] == "LoRaWAN"


def test_mobility_filter_eliminates_weak_radio():
    profile = load_params()["f2"]["reference_profiles"]["sensor"].copy()
    profile["mobilite"] = "tres_mobile"
    result = recommander(profile)
    eliminated = {item["technologie"]: item["raison"] for item in result["elimines"]}

    assert "Zigbee" in eliminated
    assert "mobilité sous le seuil" in eliminated["Zigbee"]


def test_cadence_filter_eliminates_slow_radio():
    params = load_params()
    profile = params["f2"]["reference_profiles"]["sensor"].copy()
    profile["portee_m"] = params["f2"]["sensor_short_distance_m"]
    profile["debit_kbps"] = params["catalogue"]["profiles"]["sensor"]["debit_kbps"][0]
    profile["frequence_s"] = params["f2"]["reference_profiles"]["machine"]["frequence_s"]
    profile["latence_ms"] = None
    result = recommander(profile)
    eliminated = {item["technologie"]: item["raison"] for item in result["elimines"]}

    assert "LoRaWAN" in eliminated
    assert "cadence sous le seuil" in eliminated["LoRaWAN"]


def test_explain_camera_throughput():
    result = recommander(load_params()["f2"]["reference_profiles"]["camera"])

    assert explain(result) == (
        "LoRaWAN écartée pour une caméra de surveillance : débit insuffisant."
    )
