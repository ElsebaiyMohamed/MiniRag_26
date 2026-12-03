import importlib
import os

from controllers.BaseController import BaseController

base_controller_module = importlib.import_module("controllers.BaseController")


def test_base_controller_initializes_storage_directories(monkeypatch):
    monkeypatch.setattr(base_controller_module, "get_settings", lambda: object())
    makedirs = []
    monkeypatch.setattr(
        base_controller_module.os,
        "makedirs",
        lambda path, exist_ok: makedirs.append((path, exist_ok)),
    )

    controller = BaseController()

    expected_assets = os.path.join(controller.base_dir, "assets")
    expected_tenant = os.path.join(expected_assets, "files")
    expected_database = os.path.join(expected_assets, "vector_database")

    assert controller.assets_dir == expected_assets
    assert controller.tenant_dir == expected_tenant
    assert controller.db_dir == expected_database
    assert makedirs == [
        (expected_assets, True),
        (expected_tenant, True),
        (expected_database, True),
    ]


def test_base_controller_path_and_filesystem_helpers(tmp_path):
    controller = BaseController.__new__(BaseController)
    controller.db_dir = str(tmp_path)

    database_path = controller.get_database_path("tenant-1")

    assert database_path == str(tmp_path / "tenant-1")
    assert (tmp_path / "tenant-1").is_dir()
    assert controller.join_path("root", "child") == os.path.join("root", "child")
    assert controller.file_exist_on_path(database_path) is True
    assert controller.file_exist_on_path(str(tmp_path / "missing")) is False


def test_base_controller_random_string_has_requested_length():
    controller = BaseController.__new__(BaseController)

    value = controller._gen_rand_str(length=32)

    assert len(value) == 32
    assert value.isalnum()
    assert value.islower()
