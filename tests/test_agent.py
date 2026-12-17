from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentinel.agent import DEFAULT_MODEL, MAX_TOOL_ROUNDS, SYSTEM_PROMPT, TOOLS, _incident_context


def test_default_model_and_tool_loop_are_bounded():
    assert DEFAULT_MODEL == "openai/gpt-oss-120b"
    assert MAX_TOOL_ROUNDS == 5


def test_agent_exposes_semantic_memory_tools():
    names = {tool["function"]["name"] for tool in TOOLS}
    assert names == {
        "search_operational_memory",
        "reflect_on_operational_memory",
    }
    search_tool = next(tool for tool in TOOLS if tool["function"]["name"] == "search_operational_memory")
    assert "query" in search_tool["function"]["parameters"]["required"]
    assert "exact service names" in search_tool["function"]["description"]


def test_system_prompt_requires_memory_and_separates_historical_evidence():
    assert "call search_operational_memory at least once" in SYSTEM_PROMPT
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
