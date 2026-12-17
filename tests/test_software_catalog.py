import json

import pytest

from sentinel.software_catalog import get_service_mapping, load_service_mappings, save_service_mapping


def test_service_mapping_round_trips_to_local_catalog(tmp_path):
    path = tmp_path / ".sentinel" / "services.json"
    mapping = {
        "service_name": "payment-service",
        "repository": "example/shop",
        "default_branch": "main",
        "component_path": "backend/payments",
        "role": "backend",
        "technologies": ["Python"],
        "has_tests": True,
    }

    save_service_mapping(mapping, path)

    assert get_service_mapping("payment-service", path) == mapping
    assert load_service_mappings(path)["payment-service"]["repository"] == "example/shop"
    assert json.loads(path.read_text())["payment-service"]["component_path"] == "backend/payments"


def test_service_mapping_rejects_invalid_identifier(tmp_path):
    with pytest.raises(ValueError):
        save_service_mapping(
            {"service_name": "payment service; rm -rf", "repository": "example/shop", "component_path": "."},
            tmp_path / "services.json",
        )
