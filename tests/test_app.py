import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest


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
    app.selectbox[0].set_value(scenario).run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 2


def test_overview_accept_click_once():
    app = _open_overview()
    app.selectbox[0].set_value("S1").run()
    accept_buttons = [
        button
        for button in app.button
        if button.label == "Accepter"
    ]
    if accept_buttons:
        accept_buttons[0].click().run()

    assert not app.exception


def test_journal_loads_filters_and_export():
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    app.sidebar.radio[0].set_value("Journal").run()

    assert not app.exception
    assert len(app.selectbox) >= 2
    app.selectbox[0].set_value("F1").run()
    app.selectbox[1].set_value("accepted").run()
    assert not app.exception
