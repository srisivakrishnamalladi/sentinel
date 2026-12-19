"""Conservative novelty classification for Sentinel."""
from __future__ import annotations
from typing import Any

def classify_memory_coverage(memory_status: str, memories: list[dict[str, Any]], successful_searches: int) -> dict[str, Any]:
    """Classify Hindsight coverage without claiming global novelty."""
    if successful_searches <= 0 or memory_status == "unavailable":
        return {"state": "memory_unavailable", "label": "Memory unavailable",
                "description": "Recall did not complete. Novelty cannot be assessed; continue evidence-led investigation.",
                "requires_relevance_assessment": True}
    if not memories:
        return {"state": "no_historical_matches", "label": "No historical matches returned",
                "description": "Searches completed but returned no records. This is a knowledge gap, not proof no similar incident exists.",
                "requires_relevance_assessment": False}
    return {"state": "historical_matches_require_assessment", "label": "Historical matches require assessment",
            "description": "Retrieved records must be compared by failure mechanics, symptoms, dependencies and timeline.",
            "requires_relevance_assessment": True}

def novel_investigation_guidance(novelty: dict[str, Any]) -> str:
    state = novelty.get("state")
    if state == "no_historical_matches":
        return ("NOVEL-INCIDENT PATH: Hindsight searches returned no records. Do not claim global novelty. "
                "Continue evidence-first investigation. Generate at least three distinct, testable hypotheses when evidence permits. "
                "For each, state supporting observations, contradicting evidence, missing evidence and prioritised read-only checks. "
                "Explain what results would raise or lower confidence. Never invent telemetry or claim checks were executed.")
    if state == "memory_unavailable":
        return ("MEMORY-UNAVAILABLE PATH: Hindsight recall failed. Do not call the incident novel or imply memory was searched successfully. "
                "Continue reasoning from supplied evidence and disclose that historical context is missing.")
    return ("HISTORICAL-COMPARISON PATH: Compare retrieved records by failure mechanics, symptoms, dependencies and timeline. "
            "A superficial match is not a precedent. If none is meaningfully related, explain that and use evidence-first novel-incident reasoning.")
