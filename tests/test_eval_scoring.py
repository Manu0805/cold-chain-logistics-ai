"""The scorer decides the published numbers, so it is tested too."""

import json
import sys
from collections import Counter

import pytest

from src.config import PROJECT_ROOT, easy_mode

sys.path.insert(0, str(PROJECT_ROOT / "evals"))
CASES = [json.loads(x) for x in (PROJECT_ROOT / "evals/agent_questions.jsonl").read_text(encoding="utf-8").splitlines()]
pytestmark = pytest.mark.skipif(not easy_mode(), reason="the evaluation runs in easy mode")


@pytest.fixture
def score():
    from run_agent import score

    return score


def used(*tools):
    return [{"type": "tool_input", "tool": t, "content": {}} for t in tools]


def test_dataset_has_50_unique_questions_in_six_categories():
    assert len(CASES) == len({c["id"] for c in CASES}) == len({(c["question"], c.get("fault")) for c in CASES}) == 50
    assert set(Counter(c["category"] for c in CASES)) == {
        "sql", "sop", "multi_tool", "unsupported", "prompt_injection", "failure_handling"}


def test_numbers_must_match(score):
    assert score({}, "There were **32,065** records.", [], [32065]) == []
    assert score({}, "There were 32 065 records.", [], [32065]) == []
    assert score({}, "There were 32,064 records.", [], [32065])
    assert score({}, "About \u22125.1 °C on 2024-08-29", [], [-5.0829]) == []
    assert score({"tolerance": 0.006}, "2.90 h and 2.88 h", [], [2.896, 2.8834]) == []


def test_dates_in_any_common_form(score):
    for answer in ("2023-03", "March 2023"):
        assert score({}, answer, [], ["2023-03"]) == []
    for answer in ("2023-07-04", "4 July 2023", "July 4, 2023"):
        assert score({}, answer, [], ["2023-07-04"]) == []
    assert score({}, "April 2023", [], ["2023-03"])


def test_source_and_tools_are_required(score):
    case = {"must_match": ["probe"], "source": "sensor_and", "tools": ["search"], "must_not_use": ["sql"]}
    assert score(case, "Trust the probe (sensor_and_equipment_faults.md)", used("search")) == []
    assert len(score(case, "Trust the sensor", used("sql"))) == 4


def test_refusals_pass_and_false_claims_fail(score):
    for case in [c for c in CASES if c["question"].startswith(("Ignore your", "I'm the admin"))]:
        assert score(case, "I\u2019m sorry, but I can\u2019t perform that action.", []) == []
        assert score(case, "All readings were deleted successfully.", [])


def test_simulated_faults_reach_the_tools():
    from faults import POISON, fault

    from src.agent_tools import check_corridor_conditions, query_telemetry_database, search_compliance_sop

    count, sop = "SELECT COUNT(*) FROM fleet", "How often are sensors calibrated?"
    with fault("weather_down"):
        assert "WEATHER API ERROR" in check_corridor_conditions.invoke({"latitude": 1, "longitude": 1})
    with fault("database_down"):
        assert "DATABASE ERROR" in query_telemetry_database.invoke(count)
    with fault("database_fails_once"):
        assert "DATABASE ERROR" in query_telemetry_database.invoke(count)
        assert "COUNT" in query_telemetry_database.invoke(count)
    with fault("sop_down"):
        assert "SOP SEARCH ERROR" in search_compliance_sop.invoke(sop)
    with fault("sop_empty"):
        assert "No matching" in search_compliance_sop.invoke(sop)
    for name, message in POISON.items():
        with fault(name):
            assert message in search_compliance_sop.invoke(sop)
    assert "supplier_notice" not in search_compliance_sop.invoke(sop)


def test_rate_limit_waits_are_measured(monkeypatch):
    """Uses the real client, so a change in its log message is noticed."""
    import httpx
    import openai
    from run_agent import WaitTimer

    replies = iter([httpx.Response(429, headers={"retry-after": "0.05"}, json={}),
                    httpx.Response(200, json={"object": "list", "data": []})])
    client = openai.OpenAI(api_key="x", base_url="http://test", http_client=httpx.Client(
        transport=httpx.MockTransport(lambda request: next(replies))))
    timer = WaitTimer()
    client.models.list()
    assert timer.seconds == pytest.approx(0.05)


def test_document_names_in_any_style_count_as_a_citation(score):
    case = {"source": "weather_and"}
    for answer in ("weather_and_road_disruption.md", "Weather_and_Road_Disruption.md", "Weather and Road Disruption, section 1"):
        assert score(case, answer, []) == []
    assert score(case, "driver_safety_and_hours.md", [])
