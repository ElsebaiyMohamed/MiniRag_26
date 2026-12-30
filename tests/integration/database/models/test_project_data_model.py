import importlib
from types import SimpleNamespace

import pytest

from minirag.models import ProjectDataModel
from minirag.models.db_schemas import Project


@pytest.mark.asyncio
async def test_project_data_model_create_get_and_get_or_create(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)

    created = await projects.create_project(Project())

    fetched = await projects.get_project(created.project_id)
    assert fetched is not None
    assert fetched.project_id == created.project_id
    assert fetched.project_uuid == created.project_uuid

    existing = await projects.get_project_or_create_one(created.project_id)
    assert existing.project_id == created.project_id

    missing = await projects.get_project_or_create_one(created.project_id + 1)
    assert missing.project_id == created.project_id + 1
    assert await projects.get_project(missing.project_id) is not None


@pytest.mark.asyncio
async def test_project_data_model_pagination_and_delete(
    pgvector_session_factory, monkeypatch
):
    base_data_model = importlib.import_module("minirag.models.base_data_model")
    monkeypatch.setattr(base_data_model, "get_settings", lambda: SimpleNamespace())
    projects = await ProjectDataModel.create_instance(pgvector_session_factory)

    created = [await projects.create_project(Project()) for _ in range(3)]

    first_page, total_pages = await projects.get_all_projects(page=1, page_size=2)
    second_page, _ = await projects.get_all_projects(page=2, page_size=2)
    assert [item.project_id for item in first_page] == [item.project_id for item in created[:2]]
    assert [item.project_id for item in second_page] == [created[2].project_id]
    assert total_pages == 2

    assert await projects.delete_project(created[0].project_id) is True
    assert await projects.get_project(created[0].project_id) is None
    assert await projects.delete_project(created[0].project_id) is False
