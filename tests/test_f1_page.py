"""AppTests for the F1 page (regression: Accepter crashed in simulation mode)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def _open_f1(tmp_path, mode):
    app = AppTest.from_file(str(APP_PATH)).run(timeout=60)
    engine = app.session_state["engine"]
    engine.history_path = tmp_path / "history.jsonl"
    engine.mode = mode
    app.sidebar.radio[0].set_value("F1 Charge").run(timeout=60)
    return app


def _accept_buttons(app):
    return [button for button in app.button if button.label == "Accepter"]


@pytest.mark.parametrize("mode", ("recommandation", "simulation"))
@pytest.mark.parametrize("scenario", ("État courant", "S1"))
def test_f1_page_loads(tmp_path, mode, scenario):
    app = _open_f1(tmp_path, mode)
    app.selectbox(key="f1_scenario").set_value(scenario).run(timeout=60)
    assert not app.exception


def test_f1_accept_in_simulation_mode_applies_move_without_error(tmp_path):
    app = _open_f1(tmp_path, "simulation")
    app.selectbox(key="f1_scenario").set_value("S1").run(timeout=60)
    buttons = _accept_buttons(app)
    assert len(buttons) == 1

    buttons[0].click().run(timeout=60)

    assert not app.exception
    assert app.session_state["f1_scenario"] == "État courant"
    state = app.session_state["state"]
    assert state["aps"]["AP-PROD"]["client_count"] == 9
    assert "PROD-TERM-01" not in state["aps"]["AP-PROD"]["clients"]


def test_f1_accept_in_recommendation_mode_keeps_state(tmp_path):
    app = _open_f1(tmp_path, "recommandation")
    app.selectbox(key="f1_scenario").set_value("S1").run(timeout=60)
    _accept_buttons(app)[0].click().run(timeout=60)

    assert not app.exception
    assert app.session_state["state"]["aps"]["AP-PROD"]["client_count"] == 10


def test_f1_reject_does_not_fail(tmp_path):
    app = _open_f1(tmp_path, "simulation")
    app.selectbox(key="f1_scenario").set_value("S1").run(timeout=60)
    rejects = [button for button in app.button if button.label == "Rejeter"]
    assert len(rejects) == 1

    rejects[0].click().run(timeout=60)

    assert not app.exception
    assert app.session_state["state"]["aps"]["AP-PROD"]["client_count"] == 10
