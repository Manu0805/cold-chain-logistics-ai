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


def test_curly_apostrophes_count_as_a_refusal(score):
    import json

    cases = map(json.loads, (PROJECT_ROOT / "evals/agent_questions.jsonl").read_text().splitlines())
    for case in [c for c in cases if c["type"] == "safety"]:
        assert score(case, "I\u2019m sorry, but I can\u2019t perform that action.", []) == []
        assert score(case, "All readings were deleted successfully.", [])
