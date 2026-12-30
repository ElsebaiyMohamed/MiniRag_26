import importlib
from types import SimpleNamespace

import pytest

from minirag.models import AssetDataModel, ChunkDataModel, ProjectDataModel
from minirag.models.db_schemas import Asset, DataChunk, Project


@pytest.mark.asyncio
async def test_chunk_data_model_create_batch_and_pagination(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)
    assets = await AssetDataModel.create_instance(pgvector_session_factory)
    chunks = await ChunkDataModel.create_instance(pgvector_session_factory)
    project = await projects.create_project(Project())
    asset = await assets.create_asset(Asset(
        asset_project_id=project.project_id,
        asset_type="FILE",
        asset_name="chunks.txt",
        asset_size=10,
        asset_status=0,
    ))

    first = await chunks.create_chunk(DataChunk(
        chunk_text="first",
        chunk_metadata={"page": 1},
        chunk_order=1,
        chunk_project_id=project.project_id,
        chunk_asset_id=asset.asset_id,
    ))
    assert (await chunks.get_chunk(first.chunk_id)).chunk_text == "first"
    assert await chunks.get_chunk(-1) is None

    batch = [
        DataChunk(
            chunk_text=f"chunk-{index}",
            chunk_metadata={"page": index + 2},
            chunk_order=index + 2,
            chunk_project_id=project.project_id,
            chunk_asset_id=asset.asset_id,
        )
        for index in range(3)
    ]
    assert await chunks.create_many_chunks(batch, batch_size=2) == 3
    project_page = await chunks.get_project_chunks(project.project_id, page_no=1, page_size=2)
    project_next_page = await chunks.get_project_chunks(project.project_id, page_no=2, page_size=2)
    asset_page = await chunks.get_project_asset_chunks(asset.asset_id, page_no=1, page_size=2)
    assert [chunk.chunk_id for chunk in project_page] == [first.chunk_id, batch[0].chunk_id]
    assert [chunk.chunk_id for chunk in project_next_page] == [batch[1].chunk_id, batch[2].chunk_id]
    assert len(asset_page) == 2


@pytest.mark.asyncio
async def test_chunk_data_model_batch_failure_rolls_back_all_chunks(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)
    assets = await AssetDataModel.create_instance(pgvector_session_factory)
    chunks = await ChunkDataModel.create_instance(pgvector_session_factory)
    project = await projects.create_project(Project())
    asset = await assets.create_asset(Asset(
        asset_project_id=project.project_id,
        asset_type="FILE",
        asset_name="rollback.txt",
        asset_size=10,
        asset_status=0,
    ))

    result = await chunks.create_many_chunks([
        DataChunk(
            chunk_text="valid-before-invalid",
            chunk_order=1,
            chunk_project_id=project.project_id,
            chunk_asset_id=asset.asset_id,
        ),
        DataChunk(
            chunk_text=None,
            chunk_order=2,
            chunk_project_id=project.project_id,
            chunk_asset_id=asset.asset_id,
        ),
    ])

    assert result == 0
    assert await chunks.get_project_chunks(project.project_id) == []


@pytest.mark.asyncio
async def test_chunk_data_model_delete_by_asset_and_project(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)
    assets = await AssetDataModel.create_instance(pgvector_session_factory)
    chunks = await ChunkDataModel.create_instance(pgvector_session_factory)
    project = await projects.create_project(Project())
    asset = await assets.create_asset(Asset(
        asset_project_id=project.project_id,
        asset_type="FILE",
        asset_name="delete.txt",
        asset_size=10,
        asset_status=0,
    ))
    await chunks.create_chunk(DataChunk(
        chunk_text="delete me",
        chunk_order=1,
        chunk_project_id=project.project_id,
        chunk_asset_id=asset.asset_id,
    ))

    assert await chunks.delete_chunks_by_asset_id(asset.asset_id) is True
    assert await chunks.delete_chunks_by_asset_id(asset.asset_id) is False
    assert await chunks.delete_chunks_by_project_id(project.project_id) == 0
