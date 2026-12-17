from __future__ import annotations

from typing import Any


def format_incident(incident: dict[str, Any]) -> str:
    """Turn a structured postmortem into a searchable memory narrative."""
    return (
        f"Resolved incident {incident['incident_id']} affecting {incident['service']} "
        f"({incident['severity']}). Symptoms: {incident['symptoms']} "
        f"Root cause: {incident['root_cause']} "
        f"Resolution: {incident['resolution']} "
        f"Prevention: {incident['prevention']}"
    )


def build_recall_query(incident: dict[str, str]) -> str:
    return (
        "Find historical production incidents relevant to this current outage. "
        "Prioritise matching symptoms, error patterns, affected service or dependencies, "
        "recent deployment patterns, verified root causes, mitigations and prevention. "
        f"Current service: {incident['service']}. Severity: {incident['severity']}. "
        f"Observed symptoms: {incident['symptoms']}. "
        f"Recent changes: {incident['recent_changes']}. "
        "Return the most relevant incident memories, including why each may be relevant."
    )


def build_analysis_query(incident: dict[str, str]) -> str:
    return (
        "Act as a cautious production incident-response assistant. Analyse the current incident "
        "using relevant memories in this Hindsight bank. Structure the response as: "
        "(1) concise situation summary, (2) closest historical precedents with their incident IDs, "
        "(3) evidence from memory versus hypotheses, (4) prioritised read-only diagnostic checks, "
        "(5) safe mitigation options with risks, and (6) what evidence would confirm or reject "
        "the leading hypothesis. Do not invent incident history, root causes, metrics or runbook "
        "steps. If no strong precedent exists, say so clearly. Do not recommend destructive actions. "
        f"Current service: {incident['service']}. Severity: {incident['severity']}. "
        f"Symptoms: {incident['symptoms']}. Recent changes: {incident['recent_changes']}."
    )
