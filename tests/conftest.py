from types import SimpleNamespace

import os
import sys

import pytest


# Keep imports stable when pytest is invoked directly from a source checkout.
SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../src"))
if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)


@pytest.fixture
def settings_stub(monkeypatch):
    """Provide an empty settings object for legacy controller tests."""
    from importlib import import_module

    base_controller = import_module("controllers.BaseController")
    monkeypatch.setattr(base_controller, "get_settings", lambda: SimpleNamespace())


def pytest_collection_modifyitems(items):
    """Classify tests automatically from their top-level test directory."""
    import pytest

    marker_by_directory = {
        "unit": pytest.mark.unit,
        "integration": pytest.mark.integration,
        "contract": pytest.mark.contract,
        "e2e": pytest.mark.e2e,
        "performance": pytest.mark.performance,
    }

    tests_root = os.path.abspath(os.path.dirname(__file__))
    for item in items:
        relative_path = os.path.relpath(str(item.path), tests_root)
        top_level_directory = relative_path.split(os.sep, maxsplit=1)[0]
        marker = marker_by_directory.get(top_level_directory)
        if marker is not None:
            item.add_marker(marker)
