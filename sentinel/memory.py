from __future__ import annotations

from typing import Any
from uuid import uuid4


def ensure_investigation_document_id(investigation: dict[str, Any]) -> str:
    """Return one stable Hindsight document ID for this investigation object.

    Streamlit reruns the script after interactions. Keeping the ID on the
    investigation result makes a failed or repeated save target the same
    Hindsight document instead of creating additional documents.
    """
    existing = investigation.get("memory_document_id")
    if isinstance(existing, str) and existing.strip():
        return existing.strip()

    document_id = f"sentinel-investigation-{uuid4().hex}"
    investigation["memory_document_id"] = document_id
    return document_id
