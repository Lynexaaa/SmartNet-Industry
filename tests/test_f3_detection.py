import pytest

from loaders import load_catalogue, load_topologie
from modules.f3_failure import construire_graphe, detecter_panne


@pytest.fixture
def graph():
    return construire_graphe(load_topologie(), load_catalogue())


@pytest.mark.parametrize("failure_phase", [1, 3, 4, 9])
def test_default_f3_params_use_params_yaml(graph, failure_phase):
    log, mttd = detecter_panne(graph, "AP-STOCK", failure_phase)
    assert 5 < mttd <= 10
    assert log[-1].state == "DOWN"


@pytest.mark.parametrize("failure_phase", [1, 5, 9, 19])
def test_mttd_with_10_second_period_and_3_failures(graph, failure_phase):
    log, mttd = detecter_panne(
        graph,
        "AP-STOCK",
        failure_phase,
        periode=10,
        seuil=3,
    )
    assert 20 < mttd <= 30
    assert log[-1].state == "DOWN"


@pytest.mark.parametrize("failure_phase", [1, 3, 6, 9])
def test_mttd_with_5_second_period_and_3_failures(graph, failure_phase):
    log, mttd = detecter_panne(
        graph,
        "AP-STOCK",
        failure_phase,
        periode=5,
        seuil=3,
    )
    assert 10 < mttd <= 15
    assert log[-1].state == "DOWN"


def test_one_miss_then_answer_resets_suspect(graph):
    log, mttd = detecter_panne(
        graph,
        "AP-STOCK",
        1,
        periode=5,
        seuil=3,
        recovery_time=10,
    )
    assert mttd is None
    states = [entry.state for entry in log]
    assert states[0] == "SUSPECT"
    assert "OK" in states
