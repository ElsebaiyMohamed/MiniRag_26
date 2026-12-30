import importlib
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from minirag.models import AssetDataModel, ProjectDataModel
from minirag.models.db_schemas import Asset, Project


@pytest.mark.asyncio
async def test_asset_data_model_crud_filters_and_status(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)
    assets = await AssetDataModel.create_instance(pgvector_session_factory)
    project = await projects.create_project(Project())

    first = await assets.create_asset(Asset(
        asset_project_id=project.project_id,
        asset_type="FILE",
        asset_name="first.txt",
        asset_size=5,
        asset_status=0,
    ))
    assert (await assets.get_asset_by_id(first.asset_id)).asset_name == "first.txt"
    assert (await assets.get_asset_by_name(project.project_id, "first.txt")).asset_id == first.asset_id
    assert await assets.get_asset_by_id(-1) is None
    assert await assets.get_asset_by_name(project.project_id, "missing.txt") is None

    batch = [
        Asset(
            asset_project_id=project.project_id,
            asset_type="FILE",
            asset_name=f"extra-{status}.txt",
            asset_size=status,
            asset_status=status,
        )
        for status in (1, 2)
    ]
    assert await assets.create_many_assets(batch, batch_size=1) == 2
    assert len(await assets.get_all_project_assets(project.project_id, "FILE")) == 3
    assert len(await assets.get_all_project_assets(
        project.project_id, "FILE", asset_status=1
    )) == 1
    assert await assets.get_all_project_assets(project.project_id, "OTHER") == []

    assert await assets.set_asset_status(first.asset_id, 2) is True
    assert (await assets.get_asset_by_id(first.asset_id)).asset_status == 2
    assert await assets.set_asset_status(-1, 2) is False

    assert await assets.delete_asset(first.asset_id) is True
    assert await assets.delete_asset(first.asset_id) is False


@pytest.mark.asyncio
async def test_asset_data_model_enforces_project_name_uniqueness(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)
    assets = await AssetDataModel.create_instance(pgvector_session_factory)
    project = await projects.create_project(Project())

    asset = Asset(
        asset_project_id=project.project_id,
        asset_type="FILE",
        asset_name="duplicate.txt",
        asset_size=1,
        asset_status=0,
    )
    await assets.create_asset(asset)

    with pytest.raises(IntegrityError):
        await assets.create_asset(Asset(
            asset_project_id=project.project_id,
            asset_type="FILE",
            asset_name="duplicate.txt",
            asset_size=2,
            asset_status=0,
        ))
