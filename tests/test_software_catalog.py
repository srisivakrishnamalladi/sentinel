import json

import pytest

from sentinel.software_catalog import (
    get_product_service_mapping,
    get_service_mapping,
    load_products,
    load_service_mappings,
    save_product,
    save_service_mapping,
)


def test_legacy_service_mapping_is_grouped_into_inferred_product(tmp_path):
    legacy = tmp_path / "services.json"
    products_path = tmp_path / "products.json"
    save_service_mapping(
        {
            "service_name": "checkoutservice",
            "repository": "GoogleCloudPlatform/microservices-demo",
            "default_branch": "main",
            "component_path": "src/checkoutservice",
            "role": "backend",
            "technologies": ["Go"],
            "has_tests": False,
        },
        legacy,
    )

    products = load_products(products_path, legacy)
    product_id = "googlecloudplatform-microservices-demo"
    assert products[product_id]["name"] == "Online Boutique"
    assert products[product_id]["services"]["checkoutservice"]["component_path"] == "src/checkoutservice"


def test_save_product_groups_services_and_resolves_only_within_selected_product(tmp_path):
    products_path = tmp_path / "products.json"
    legacy_path = tmp_path / "services.json"
    product_id = save_product(
        "Online Boutique",
        "GoogleCloudPlatform/microservices-demo",
        "main",
        [
            {
                "service_name": "checkoutservice",
                "component_path": "src/checkoutservice",
                "role": "backend",
                "technologies": ["Go"],
                "has_tests": True,
            },
            {
                "service_name": "paymentservice",
                "component_path": "src/paymentservice",
                "role": "backend",
                "technologies": ["Node.js"],
                "has_tests": False,
            },
        ],
        products_path,
        legacy_path,
    )

    checkout = get_product_service_mapping(product_id, "checkoutservice", products_path, legacy_path)
    payment = get_product_service_mapping(product_id, "paymentservice", products_path, legacy_path)
    assert checkout["repository"] == "GoogleCloudPlatform/microservices-demo"
    assert checkout["component_path"] == "src/checkoutservice"
    assert payment["component_path"] == "src/paymentservice"
    assert get_product_service_mapping("different-product", "checkoutservice", products_path, legacy_path) is None


def test_saving_more_services_preserves_existing_product_services(tmp_path):
    products_path = tmp_path / "products.json"
    legacy_path = tmp_path / "services.json"
    product_id = save_product(
        "Online Boutique",
        "GoogleCloudPlatform/microservices-demo",
        "main",
        [{"service_name": "checkoutservice", "component_path": "src/checkoutservice"}],
        products_path,
        legacy_path,
    )
    save_product(
        "Online Boutique",
        "GoogleCloudPlatform/microservices-demo",
        "main",
        [{"service_name": "shippingservice", "component_path": "src/shippingservice"}],
        products_path,
        legacy_path,
    )
    product = load_products(products_path, legacy_path)[product_id]
    assert set(product["services"]) == {"checkoutservice", "shippingservice"}


def test_product_rejects_bad_service_identifier_and_path(tmp_path):
    with pytest.raises(ValueError):
        save_product(
            "Online Boutique",
            "GoogleCloudPlatform/microservices-demo",
            "main",
            [{"service_name": "bad service", "component_path": "src/bad"}],
            tmp_path / "products.json",
            tmp_path / "services.json",
        )
    with pytest.raises(ValueError):
        save_product(
            "Online Boutique",
            "GoogleCloudPlatform/microservices-demo",
            "main",
            [{"service_name": "paymentservice", "component_path": "../secrets"}],
            tmp_path / "products.json",
            tmp_path / "services.json",
        )
