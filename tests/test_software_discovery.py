from sentinel.integrations.github import discover_components


def test_discovery_maps_multiple_project_components_from_repository_tree():
    tree = [
        {"path": "frontend/package.json", "type": "blob"},
        {"path": "frontend/src/App.tsx", "type": "blob"},
        {"path": "frontend/src/App.test.tsx", "type": "blob"},
        {"path": "backend/pyproject.toml", "type": "blob"},
        {"path": "backend/app/main.py", "type": "blob"},
        {"path": "backend/tests/test_checkout.py", "type": "blob"},
        {"path": "README.md", "type": "blob"},
    ]
    components = discover_components(tree, "example/shop")
    by_path = {component["path"]: component for component in components}

    assert set(by_path) == {"backend", "frontend"}
    assert by_path["frontend"]["role"] == "frontend"
    assert "Node.js" in by_path["frontend"]["technologies"]
    assert by_path["frontend"]["has_tests"] is True
    assert by_path["backend"]["role"] == "backend"
    assert "Python" in by_path["backend"]["technologies"]
    assert by_path["backend"]["has_tests"] is True


def test_discovery_does_not_invent_components_without_manifests():
    assert discover_components(
        [{"path": "README.md", "type": "blob"}, {"path": "src/main.py", "type": "blob"}],
        "example/service",
    ) == []
