from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentinel.report_generator import generate_incident_report


def test_generate_incident_report_returns_pdf_bytes():
    incident = {
        "incident_reference": "INC-TEST-42",
        "product": "Online Boutique",
        "service": "checkoutservice",
        "severity": "SEV-2",
        "symptoms": "Checkout returns HTTP 503 after deployment.",
        "recent_changes": "Release 2.8.4",
    }
    investigation = {
        "model": "qwen3:8b",
        "answer": (
            "## Situation summary\n"
            "Checkout requests are returning HTTP 503.\n\n"
            "## Leading hypothesis\n"
            "- Connection pool exhaustion is unconfirmed."
        ),
        "memories": [
            {
                "id": "memory-test-1",
                "type": "fact",
                "text": "A previous incident involved connection pool saturation.",
                "matched_queries": ["connection pool saturation after deployment"],
            }
        ],
        "memory_status": "recalled",
        "memory_search_count": 1,
        "memory_successful_searches": 1,
        "trace": [
            {
                "tool": "search_operational_memory",
                "status": "success",
                "reason": "Compare the failure pattern with prior incidents.",
                "query": "connection pool saturation after deployment",
                "result_count": 1,
            }
        ],
        "performance": {
            "total_ms": 1200,
            "ollama_total_wall_ms": 800,
            "hindsight_total_ms": 300,
        },
        "repository_inspection": None,
        "repository_inspection_error": None,
        "reflection": None,
    }

    pdf = generate_incident_report(incident, investigation)

    assert isinstance(pdf, bytes)
    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1500


def test_generate_incident_report_handles_missing_investigation_fields():
    pdf = generate_incident_report(
        {"service": "payments", "severity": "SEV-3"},
        {"answer": "", "memories": [], "trace": []},
    )

    assert pdf.startswith(b"%PDF-")
    assert len(pdf) > 1000
