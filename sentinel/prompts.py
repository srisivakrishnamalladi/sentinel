from __future__ import annotations

from typing import Any


def format_incident(incident: dict[str, Any]) -> str:
    """Turn a resolved postmortem into a detailed, searchable memory narrative."""
    return (
        f"Fictional example incident {incident['incident_id']} affected "
        f"{incident['service']} (severity {incident['severity']}). "
        f"What people reported: {incident['symptoms']} "
        f"Impact: {incident['impact']} "
        f"What the investigation confirmed: {incident['root_cause']} "
        f"How the team restored service: {incident['resolution']} "
        f"What changed to reduce the chance of a repeat: {incident['prevention']} "
        f"Useful checks for a future responder: {incident['runbook']}"
    )


def build_recall_query(incident: dict[str, str]) -> str:
    return (
        "Find the most relevant resolved production incidents for this active outage. "
        "Do not rely only on exact service-name matches. Compare symptom patterns, error "
        "codes, dependencies, resource saturation, recent deployments, upstream failures, "
        "retry behaviour, verified root causes, mitigations and runbook checks. "
        f"Current service: {incident['service']}. "
        f"Severity: {incident['severity']}. "
        f"Observed symptoms: {incident['symptoms']}. "
        f"Recent changes: {incident['recent_changes']}. "
        "Return relevant precedents and explain the matching evidence. Include incident IDs "
        "when they are present in memory. If there is no strong match, say so."
    )


def build_analysis_query(incident: dict[str, str]) -> str:
    return (
        "You are Sentinel, a cautious production incident-response assistant. "
        "Investigate the current incident using the operational experience stored in this "
        "Hindsight bank. Do not merely repeat memories; compare them with the present evidence. Clearly separate historical evidence in the bank from present-day evidence in the active incident. "
        "Write a useful incident brief with these sections: "
        "1. Situation summary. "
        "2. Most relevant historical incidents, with IDs and the specific similarities and differences. "
        "3. Evidence from stored memories versus hypotheses about the current incident. "
        "4. Prioritised read-only diagnostic checks, with the reason for each check. "
        "5. Safe mitigation options, prerequisites and risks; never execute actions. "
        "6. Evidence that would confirm or reject the leading hypothesis. "
        "7. Knowledge gaps and what responders should record after resolution. "
        "Do not invent incident IDs, metrics, root causes, telemetry, runbook steps or outcomes. "
        "Do not present a historical cause as confirmed for the current incident. "
        "If memory is weak or conflicting, explicitly state the uncertainty. "
        "Prefer reversible, human-approved actions and read-only diagnostics. "
        f"Current service: {incident['service']}. "
        f"Severity: {incident['severity']}. "
        f"Symptoms and observed evidence: {incident['symptoms']}. "
        f"Recent changes: {incident['recent_changes']}."
    )
