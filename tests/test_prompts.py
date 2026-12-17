import sys
from pathlib import Path

# Ensure the repository root is importable when pytest is launched as a console script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentinel.prompts import build_analysis_query, build_recall_query, format_incident
from sentinel.sample_data import DEMO_INCIDENTS


def test_demo_incidents_have_unique_ids_and_required_fields():
    ids = [incident["incident_id"] for incident in DEMO_INCIDENTS]
    assert len(ids) == len(set(ids))
    required = {
        "incident_id", "service", "severity", "symptoms", "impact",
        "root_cause", "resolution", "prevention", "runbook",
    }
    for incident in DEMO_INCIDENTS:
        assert required.issubset(incident)
        assert all(str(incident[field]).strip() for field in required)


def test_demo_history_contains_two_different_checkout_failure_modes():
    checkout = [item for item in DEMO_INCIDENTS if item["service"] == "checkout-api"]
    assert len(checkout) >= 2
    assert checkout[0]["root_cause"] != checkout[1]["root_cause"]


def test_format_incident_preserves_operational_details():
    incident = DEMO_INCIDENTS[0]
    formatted = format_incident(incident)
    assert incident["incident_id"] in formatted
    assert incident["root_cause"] in formatted
    assert incident["runbook"] in formatted


def test_recall_query_includes_current_incident_context():
    incident = {
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": "HTTP 503 and database pool wait timeouts",
        "recent_changes": "release 2.8.4",
    }
    query = build_recall_query(incident)
    assert "checkout-api" in query
    assert "HTTP 503" in query
    assert "release 2.8.4" in query


def test_analysis_prompt_separates_memory_evidence_from_hypotheses():
    incident = {
        "service": "checkout-api",
        "severity": "SEV-2",
        "symptoms": "HTTP 503",
        "recent_changes": "release 2.8.4",
    }
    query = build_analysis_query(incident)
    assert "historical evidence" in query
    assert "Do not present a historical cause as confirmed" in query
