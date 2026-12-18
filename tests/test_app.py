import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest

from pages_ui.vue_ensemble import _charge_figure, _plant_figure
from simulate import baseline_state


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _open_overview():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("Vue d'ensemble").run()
    return app


@pytest.mark.parametrize(
    "scenario",
    ("Baseline", "S1", "S2", "S3", "S4", "S5"),
)
def test_overview_loads_every_scenario(scenario):
    app = _open_overview()
    app.selectbox[0].set_value(scenario).run(timeout=60)

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 2
    assert len(app.get("progress")) == 3


def test_overview_charge_bars_and_map_markers_are_visible():
    state = baseline_state(seed=42)
    statuses = {ap_id: "normal" for ap_id in state["aps"]}
    charge_figure = _charge_figure(state, statuses)
    equipment_figure = _plant_figure(state)

    assert len(charge_figure.data) == 1
    assert charge_figure.data[0].orientation == "h"
    assert list(charge_figure.data[0].y) == list(state["aps"])
    assert charge_figure.layout.yaxis.type == "category"
    assert charge_figure.layout.xaxis.range[1] > 1
    assert all(
        trace.marker.line.color is None
        for trace in equipment_figure.data
        if trace.mode == "markers" or trace.mode == "markers+text"
    )
    assert all(
        trace.marker.color != "#000000"
        for trace in equipment_figure.data
        if trace.mode == "markers"
    )


def test_overview_accept_click_once(tmp_path):
    app = _open_overview()
    app.selectbox[0].set_value("S1").run(timeout=60)
    app.session_state["engine"].history_path = (
        tmp_path / "history.jsonl"
    )
    accept_buttons = [
        button
        for button in app.button
        if button.label == "Accepter"
    ]
    if accept_buttons:
        accept_buttons[0].click().run(timeout=60)

    assert not app.exception


def test_f1_s1_displays_proposal():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F1 Charge").run(timeout=60)
    scenario = next(
        item for item in app.selectbox if item.label == "État à analyser"
    )
    scenario.set_value("S1").run(timeout=60)

    assert not app.exception
    assert any("PROD-TERM-01" in str(table.value) for table in app.dataframe)


@pytest.mark.parametrize(
    "scenario",
    ("Baseline", "S1", "S2", "S3", "S4", "S5"),
)
def test_f1_page_loads_every_scenario(scenario):
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    scenario_select = next(
        item for item in app.selectbox if item.label == "Scénario"
    )
    scenario_select.set_value(scenario).run(timeout=60)
    app.sidebar.radio[0].set_value("F1 Charge").run(timeout=60)

    assert not app.exception


def test_f2_sensor_profile_selects_lorawan():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F2 Technologie").run(timeout=60)

    assert not app.exception
    assert any(
        "Technologie recommandée : LoRaWAN" in item.value
        for item in app.subheader
    )
    assert len(app.slider) >= 8


def test_f3_s3_lists_six_impacted_equipment():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F3 Pannes").run(timeout=60)
    element = next(
        item for item in app.selectbox if item.label == "Élément en panne"
    )
    element.set_value("AP-STOCK").run(timeout=60)

    assert not app.exception
    assert any("Équipements impactés — 6" in item.value for item in app.subheader)
    mttd = next(
        item for item in app.metric if item.label == "MTTD mesuré / cible"
    )
    assert mttd.value == "10 s / 15 s"


def test_f3_s4_shows_missing_link_alert():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F3 Pannes").run(timeout=60)
    element = next(
        item for item in app.selectbox if item.label == "Élément en panne"
    )
    element.set_value("Lien SW-CORE → SRV-01").run(timeout=60)

    assert not app.exception
    assert any(
        "non récupérable sans lien secondaire" in item.value.lower()
        for item in app.error
    )


def test_f4_s5_delivers_p0_fully():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F4 Priorités").run(timeout=60)

    assert not app.exception
    p0_delivery = next(
        item
        for item in app.metric
        if item.label == "Livraison P0 avec priorité"
    )
    assert p0_delivery.value == "100%"


def test_f4_alarm_promotes_zone_cameras():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("F4 Priorités").run(timeout=60)
    next(
        button for button in app.button if button.label == "Émettre une alarme"
    ).click().run(timeout=60)

    assert not app.exception
    assert any(
        "Temps restant avant le retour en P3" in item.label
        for item in app.metric
    )
    assert any(
        "STOCK-CAM-01" in str(table.value) and "P1" in str(table.value)
        for table in app.dataframe
    )


def test_journal_loads_filters_and_export():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("Journal").run()

    assert not app.exception
    assert len(app.selectbox) >= 2
    app.selectbox[0].set_value("F1").run(timeout=60)
    app.selectbox[1].set_value("accepted").run(timeout=60)
    assert not app.exception
