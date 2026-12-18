from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sentinel.memory import ensure_investigation_document_id


def test_investigation_document_id_is_stable_for_retries():
    investigation = {"answer": "A database connection pool may be exhausted."}

    first_id = ensure_investigation_document_id(investigation)
    retry_id = ensure_investigation_document_id(investigation)

    assert first_id.startswith("sentinel-investigation-")
    assert retry_id == first_id
    assert investigation["memory_document_id"] == first_id


def test_separate_investigations_receive_separate_document_ids():
    first = ensure_investigation_document_id({"answer": "First incident"})
    second = ensure_investigation_document_id({"answer": "Second incident"})

    assert first != second


def test_existing_document_id_is_preserved():
    investigation = {"memory_document_id": "sentinel-investigation-existing"}

    assert ensure_investigation_document_id(investigation) == "sentinel-investigation-existing"
