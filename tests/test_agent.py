from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentinel.agent import (
    DEFAULT_MODEL,
    MAX_TOOL_ROUNDS,
    MAX_MEMORY_RESULTS,
    MAX_MEMORY_TEXT_CHARS,
    NUM_CTX,
    SYSTEM_PROMPT,
    TOOLS,
    _incident_context,
    _memory_payload,
    _tool_arguments,
)


def test_default_model_and_local_context_are_bounded():
    assert DEFAULT_MODEL == "qwen3.5:4b"
    assert MAX_TOOL_ROUNDS == 3
    assert NUM_CTX == 8192
    assert MAX_MEMORY_RESULTS <= 5
    assert MAX_MEMORY_TEXT_CHARS <= 1200


def test_agent_exposes_semantic_hindsight_memory_search():
    assert len(TOOLS) == 1
    search_tool = TOOLS[0]
    assert search_tool["function"]["name"] == "search_operational_memory"
    assert "query" in search_tool["function"]["parameters"]["required"]
    assert "exact service-name matches" in search_tool["function"]["description"]


def test_system_prompt_requires_memory_and_separates_historical_evidence():
    assert "Search memory before proposing a diagnosis" in SYSTEM_PROMPT
    assert "A historical root cause is not proof" in SYSTEM_PROMPT
    assert "Do not execute commands or remediation" in SYSTEM_PROMPT


def test_incident_context_includes_all_reported_fields():
    incident = {
        "incident_reference": "INC-TEST-1",
        "service": "payments",
        "severity": "SEV-2",
        "symptoms": "intermittent 503s and elevated latency",
        "recent_changes": "new release",
    }
    result = _incident_context(incident)
    assert "Service: payments" in result
    assert "Symptoms and observed evidence: intermittent 503s and elevated latency" in result
    assert "Recent changes: new release" in result


def test_tool_arguments_accept_mapping_and_json():
    assert _tool_arguments({"query": "connection pool pressure"})["query"] == "connection pool pressure"
    assert _tool_arguments('{"query": "connection pool pressure"}')["query"] == "connection pool pressure"


def test_memory_payload_truncates_long_records():
    payload = _memory_payload({"id": "mem-1", "type": "fact", "text": "x" * 2000})
    assert payload["id"] == "mem-1"
    assert len(payload["text"]) == MAX_MEMORY_TEXT_CHARS
