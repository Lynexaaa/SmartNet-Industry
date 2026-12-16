import pytest

from modules.f4_priority import classer_flux


@pytest.mark.parametrize(
    ("flow_type", "expected_class", "expected_dscp", "expected_wmm"),
    [
        ("security_alarm", "P0", "EF", "AC_VO"),
        ("machine", "P1", "AF41", "AC_VI"),
        ("agv", "P1", "AF41", "AC_VI"),
        ("sensor", "P2", "AF31", "AC_BE"),
        ("terminal", "P2", "AF31", "AC_BE"),
        ("camera", "P3", "CS1", "AC_BK"),
        ("update", "P3", "CS1", "AC_BK"),
    ],
)
def test_classifies_each_traffic_type(
    flow_type,
    expected_class,
    expected_dscp,
    expected_wmm,
):
    result = classer_flux({"type": flow_type})

    assert result["class"] == expected_class
    assert result["dscp"] == expected_dscp
    assert result["wmm_category"] == expected_wmm


def test_classifier_uses_vlan_ip_port_order():
    rules = {
        "vlan": {10: "P0"},
        "ip": {"192.0.2.10": "P1"},
        "port": {554: "P3"},
    }
    flow = {
        "vlan": 10,
        "source_ip": "192.0.2.10",
        "port": 554,
        "type": "camera",
    }

    assert classer_flux(flow, regles=rules)["class"] == "P0"
    del flow["vlan"]
    assert classer_flux(flow, regles=rules)["class"] == "P1"
    del flow["source_ip"]
    assert classer_flux(flow, regles=rules)["class"] == "P3"


def test_unknown_flow_defaults_to_p2():
    result = classer_flux({"type": "unclassified"})

    assert result["class"] == "P2"
    assert result["classified_by"] == "default"


def test_camera_promotion_expires_after_600_seconds():
    camera = {"type": "camera", "zone": "production"}
    alarm = {"type": "security_alarm", "zone": "production"}
    active_alarm = {"production": 0}

    before_alarm = classer_flux(camera, temps_s=0)
    assert classer_flux(alarm)["class"] == "P0"

    at_alarm_start = classer_flux(
        camera,
        alarmes_actives=active_alarm,
        temps_s=0,
    )
    before_expiry = classer_flux(
        camera,
        alarmes_actives=active_alarm,
        temps_s=599,
    )
    after_expiry = classer_flux(
        camera,
        alarmes_actives=active_alarm,
        temps_s=600,
    )
    other_zone = classer_flux(
        {"type": "camera", "zone": "stockage"},
        alarmes_actives=active_alarm,
        temps_s=599,
    )

    assert before_alarm["class"] == "P3"
    assert at_alarm_start["class"] == "P1"
    assert before_expiry["dscp"] == "AF41"
    assert before_expiry["class"] == "P1"
    assert before_expiry["promoted_until_s"] == 600
    assert after_expiry["class"] == "P3"
    assert after_expiry["promoted_until_s"] is None
    assert other_zone["class"] == "P3"
