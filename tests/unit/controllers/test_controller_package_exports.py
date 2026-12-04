from importlib import import_module

import pytest

import controllers


@pytest.mark.parametrize(
    ("attribute", "module_path"),
    [
        ("BaseController", "controllers.BaseController"),
        ("DataController", "controllers.DataController"),
        ("ProjectController", "controllers.ProjectController"),
        ("ProcessController", "controllers.ProcessController"),
        ("NLPController", "controllers.NLPController"),
    ],
)
def test_controller_package_reexports_public_classes(attribute, module_path):
    implementation = import_module(module_path)

    assert getattr(controllers, attribute) is getattr(implementation, attribute)
