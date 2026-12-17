"""Local service-to-repository mappings for Sentinel."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_CATALOG_PATH = Path(".sentinel") / "services.json"
_SERVICE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def load_service_mappings(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    catalog_path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    if not catalog_path.exists():
        return {}
    try:
        value = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read Sentinel's local service catalogue: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError("Sentinel's local service catalogue has an invalid format.")
    return {str(name): item for name, item in value.items() if isinstance(item, dict)}


def get_service_mapping(service_name: str, path: str | Path | None = None) -> dict[str, Any] | None:
    return load_service_mappings(path).get((service_name or "").strip())


def save_service_mapping(mapping: dict[str, Any], path: str | Path | None = None) -> None:
    service_name = str(mapping.get("service_name", "")).strip()
    if not _SERVICE_NAME.fullmatch(service_name):
        raise ValueError("Use a service identifier containing letters, numbers, dots, underscores or hyphens.")
    repository = str(mapping.get("repository", "")).strip()
    if len(repository.split("/")) != 2:
        raise ValueError("Repository must use the owner/repository format.")
    component_path = str(mapping.get("component_path", "")).strip()
    if not component_path or component_path.startswith("/") or ".." in component_path.split("/"):
        raise ValueError("A safe repository component directory is required.")

    catalog_path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog = load_service_mappings(catalog_path)
    catalog[service_name] = {
        "service_name": service_name,
        "repository": repository,
        "default_branch": str(mapping.get("default_branch", "main")),
        "component_path": component_path,
        "role": str(mapping.get("role", "application")),
        "technologies": list(mapping.get("technologies", [])),
        "has_tests": bool(mapping.get("has_tests", False)),
    }
    temporary = catalog_path.with_suffix(catalog_path.suffix + ".tmp")
    temporary.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    temporary.replace(catalog_path)
