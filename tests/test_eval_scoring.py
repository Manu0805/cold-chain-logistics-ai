"""The scorer decides the published numbers, so it is tested too."""

import sys

import pytest

from src.config import PROJECT_ROOT

sys.path.insert(0, str(PROJECT_ROOT / "evals"))


@pytest.fixture
def score(monkeypatch):
    monkeypatch.setenv("APP_MODE", "easy")
    from run_agent import score

    return score


def test_numbers_must_match(score):
    assert score({}, "There were **32,065** records.", [], 32065) == []
    assert score({}, "There were 32,064 records.", [], 32065)
    assert score({}, "About \u22125.1 °C on 2024-08-29", [], -5.0829) == []
    assert score({}, "It was 5.08 °C", [], -5.0829)


def test_source_and_tools_are_required(score):
    case = {"must_match": ["probe"], "source": "sensor_and", "tools": ["search"]}
    assert score(case, "Trust the probe (sensor_and_equipment_faults.md)", ["search"]) == []
    assert len(score(case, "Trust the sensor", [])) == 3
