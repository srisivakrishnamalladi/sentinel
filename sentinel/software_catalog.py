"""Local product and service inventory for Sentinel."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEFAULT_PRODUCTS_PATH = Path(".sentinel") / "products.json"
DEFAULT_CATALOG_PATH = Path(".sentinel") / "services.json"
_SERVICE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def _read_mapping(path: Path, description: str) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read Sentinel's {description}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"Sentinel's {description} has an invalid format.")
    return {str(key): item for key, item in value.items() if isinstance(item, dict)}


def load_service_mappings(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Load the original flat service catalogue for backwards compatibility."""
    catalog_path = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    return _read_mapping(catalog_path, "legacy service catalogue")


def _product_id(repository: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", repository.casefold()).strip("-")


def _display_name(repository: str) -> str:
    if repository.casefold() == "googlecloudplatform/microservices-demo":
        return "Online Boutique"
    return repository.split("/", 1)[-1].replace("-", " ").replace("_", " ").title()


def _service_record(name: str, mapping: dict[str, Any]) -> dict[str, Any]:
    if not _SERVICE_NAME.fullmatch(name):
        raise RuntimeError(f"Invalid service identifier in catalogue: {name!r}")
    return {
        "service_name": name,
        "repository": str(mapping.get("repository", "")),
        "default_branch": str(mapping.get("default_branch", "main")),
        "component_path": str(mapping.get("component_path", "")),
        "role": str(mapping.get("role", "application")),
        "technologies": list(mapping.get("technologies", [])),
        "has_tests": bool(mapping.get("has_tests", False)),
    }


def load_products(
    products_path: str | Path | None = None,
    legacy_services_path: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Load product inventory and merge any earlier flat service mappings."""
    path = Path(products_path) if products_path is not None else DEFAULT_PRODUCTS_PATH
    legacy_path = Path(legacy_services_path) if legacy_services_path is not None else DEFAULT_CATALOG_PATH
    products = _read_mapping(path, "product inventory")

    # Upgrade legacy flat service mappings in memory so existing local mappings
    # (including checkoutservice) appear under their repository immediately.
    legacy = load_service_mappings(legacy_path)
    for service_name, mapping in legacy.items():
        repository = str(mapping.get("repository", "")).strip()
        if not repository or len(repository.split("/")) != 2:
            continue
        product = next(
            (item for item in products.values() if item.get("repository") == repository),
            None,
        )
        if product is None:
            key = _product_id(repository)
            product = products.setdefault(
                key,
                {
                    "product_id": key,
                    "name": _display_name(repository),
                    "repository": repository,
                    "default_branch": str(mapping.get("default_branch", "main")),
                    "services": {},
                },
            )
        product.setdefault("services", {})
        product["services"].setdefault(service_name, _service_record(service_name, mapping))
    return products


def suggest_product_name(repository: str) -> str:
    """Return a human-friendly default product name for a repository."""
    return _display_name(repository.strip())


def save_product(
    name: str,
    repository: str,
    default_branch: str,
    services: list[dict[str, Any]],
    products_path: str | Path | None = None,
    legacy_services_path: str | Path | None = None,
) -> str:
    """Save a product and its selected service-to-component mappings."""
    display_name = (name or "").strip()
    if not 2 <= len(display_name) <= 100 or any(ord(char) < 32 for char in display_name):
        raise ValueError("Enter a product name between 2 and 100 characters.")
    repo = (repository or "").strip().strip("/")
    parts = repo.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", p) for p in parts):
        raise ValueError("Repository must use the owner/repository format.")
    if not services:
        raise ValueError("Select at least one discovered service component.")

    path = Path(products_path) if products_path is not None else DEFAULT_PRODUCTS_PATH
    legacy_path = Path(legacy_services_path) if legacy_services_path is not None else DEFAULT_CATALOG_PATH
    products = load_products(path, legacy_path)
    product_id = _product_id(repo)
    existing = products.get(product_id)
    if existing and existing.get("repository") != repo:
        raise ValueError("Product identifier collision. Choose a different repository.")

    # If a repository was already migrated from the old catalogue, preserve its
    # existing mappings while adding the selected components.
    merged_services = dict((existing or {}).get("services", {}))
    for raw in services:
        service_name = str(raw.get("service_name", "")).strip()
        if not _SERVICE_NAME.fullmatch(service_name):
            raise ValueError("Service identifiers may contain letters, numbers, dots, underscores or hyphens.")
        component_path = str(raw.get("component_path", "")).strip()
        if not component_path or component_path.startswith("/") or ".." in component_path.split("/"):
            raise ValueError(f"Invalid component directory for service {service_name}.")
        merged_services[service_name] = {
            "service_name": service_name,
            "repository": repo,
            "default_branch": default_branch or "main",
            "component_path": component_path,
            "role": str(raw.get("role", "application")),
            "technologies": list(raw.get("technologies", [])),
            "has_tests": bool(raw.get("has_tests", False)),
        }

    products[product_id] = {
        "product_id": product_id,
        "name": display_name,
        "repository": repo,
        "default_branch": default_branch or "main",
        "services": merged_services,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(products, indent=2), encoding="utf-8")
    temporary.replace(path)
    return product_id



def validate_product_service_selection(
    products: dict[str, dict[str, Any]],
    product_id: str | None,
    service_name: str | None,
) -> str | None:
    """Return a user-facing error when an incident lacks a valid mapped service."""
    if not products:
        return "Connect an application in Software connections before starting an investigation."

    product_key = (product_id or "").strip()
    product = products.get(product_key)
    if product is None:
        return "Select an application from the connected product inventory."

    services = product.get("services")
    if not isinstance(services, dict) or not services:
        product_name = str(product.get("name") or product_key)
        return (
            f"No services are mapped to {product_name}. Add at least one service "
            "in Software connections before investigating."
        )

    selected_service = (service_name or "").strip()
    if not selected_service:
        return "Select the affected service before starting the investigation."
    if selected_service not in services:
        return "Choose a service listed under the selected application."

    return None

def get_product_service_mapping(
    product_id: str,
    service_name: str,
    products_path: str | Path | None = None,
    legacy_services_path: str | Path | None = None,
) -> dict[str, Any] | None:
    """Resolve a service only within the selected product."""
    product = load_products(products_path, legacy_services_path).get(product_id)
    if not product:
        return None
    return (product.get("services") or {}).get((service_name or "").strip())


# Backwards-compatible helpers for older callers and tests.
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
    catalog[service_name] = _service_record(service_name, mapping)
    temporary = catalog_path.with_suffix(catalog_path.suffix + ".tmp")
    temporary.write_text(json.dumps(catalog, indent=2), encoding="utf-8")
    temporary.replace(catalog_path)
