import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from minirag.api.deps import (
    get_answer_question_use_case,
    get_index_project_use_case,
    get_ingest_file_use_case,
    get_process_project_use_case,
    get_search_project_use_case,
)
from minirag.api.handlers import PROBLEM_MEDIA_TYPE, install_exception_handlers
from minirag.application.use_cases.indexing.index_project import IndexProject
from minirag.application.use_cases.ingestion.ingest_file import IngestFile
from minirag.application.use_cases.ingestion.process_project import ProcessProject
from minirag.application.use_cases.rag.answer_question import AnswerQuestion
from minirag.application.use_cases.rag.search_project import SearchProject
from minirag.helpers import get_settings
from minirag.routes.data import data_router
from minirag.routes.nlp import nlp_router


class RecordingProjectRepository:
    def __init__(self) -> None:
        self.projects: set[int] = set()
        self.get_or_create_calls: list[int] = []
        self.exists_calls: list[int] = []

    async def get_or_create(self, project_id: int) -> int:
        self.get_or_create_calls.append(project_id)
        self.projects.add(project_id)
        return project_id

    async def exists(self, project_id: int) -> bool:
        self.exists_calls.append(project_id)
        return project_id in self.projects


class UnusedDependency:
    """Fails immediately if a non-creating or invalid request proceeds past lookup/validation."""

    def __getattr__(self, name: str):
        raise AssertionError(f"Unexpected dependency access: {name}")


def _build_matrix_app() -> tuple[FastAPI, RecordingProjectRepository]:
    projects = RecordingProjectRepository()
    unused = UnusedDependency()

    ingest_file = IngestFile(
        loader_registry=unused,
        file_storage=unused,
        project_repository=projects,
        asset_repository=unused,
        allowed_mime_types={"text/plain"},
        max_size_bytes=1024,
        chunk_size=64,
    )
    process_project = ProcessProject(
        project_repository=projects,
        asset_repository=unused,
        chunk_repository=unused,
        process_asset=unused,
        loader_registry=unused,
        processing_semaphore=asyncio.Semaphore(1),
    )
    index_project = IndexProject(
        project_repository=projects,
        asset_repository=unused,
        chunk_repository=unused,
        embedder=unused,
        vector_store=unused,
    )
    search_project = SearchProject(
        project_repository=projects,
        query_embedder=unused,
        vector_store=unused,
    )
    answer_question = AnswerQuestion(
        search_project=search_project,
        prompt_builder=unused,
        answer_generator=unused,
    )

    app = FastAPI()
    install_exception_handlers(app)
    app.dependency_overrides[get_settings] = lambda: SimpleNamespace(
        AUTH_ENABLED=False,
        API_KEYS="",
        AUTH_HEADER="X-API-Key",
        METRICS_TOKEN=None,
    )
    app.include_router(data_router)
    app.include_router(nlp_router)
    app.dependency_overrides[get_ingest_file_use_case] = lambda: ingest_file
    app.dependency_overrides[get_process_project_use_case] = lambda: process_project
    app.dependency_overrides[get_index_project_use_case] = lambda: index_project
    app.dependency_overrides[get_search_project_use_case] = lambda: search_project
    app.dependency_overrides[get_answer_question_use_case] = lambda: answer_question
    return app, projects


NON_CREATING_ROUTES = [
    ("/api/v1/data/process/{project_id}", {"json": {"chunk_size": 100, "overlap_size": 20}}),
    ("/api/v1/nlp/index/push/{project_id}", {"json": {"do_reset": 0}}),
    ("/api/v1/nlp/index/search/{project_id}", {"json": {"text": "hello", "limit": 3}}),
    ("/api/v1/nlp/index/answer/{project_id}", {"json": {"text": "hello", "limit": 3}}),
]

ALL_PROJECT_ROUTES = [
    ("/api/v1/data/upload/{project_id}", {"files": {"file": ("a.txt", b"body", "text/plain")}}),
    *NON_CREATING_ROUTES,
]


@pytest.mark.asyncio
@pytest.mark.parametrize(("route_template", "kwargs"), NON_CREATING_ROUTES)
async def test_non_creating_routes_return_404_problem_without_creating_project(
    route_template: str,
    kwargs: dict[str, object],
):
    app, projects = _build_matrix_app()
    path = route_template.format(project_id=999)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(path, **kwargs)

    assert response.status_code == 404
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["type"] == "urn:minirag:error:project-not-found"
    assert body["status"] == 404
    assert body["instance"] == path
    assert body["code"] == "PROJECT_NOT_FOUND"
    assert projects.projects == set()
    assert projects.get_or_create_calls == []
    assert projects.exists_calls == [999]


@pytest.mark.asyncio
@pytest.mark.parametrize(("route_template", "kwargs"), ALL_PROJECT_ROUTES)
@pytest.mark.parametrize("raw_project_id", ["abc", "0", "-1"])
async def test_project_routes_reject_non_positive_or_non_integer_project_id(
    route_template: str,
    kwargs: dict[str, object],
    raw_project_id: str,
):
    app, projects = _build_matrix_app()
    path = route_template.format(project_id=raw_project_id)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(path, **kwargs)

    assert response.status_code == 422
    assert response.headers["content-type"].startswith(PROBLEM_MEDIA_TYPE)
    body = response.json()
    assert body["type"] == "urn:minirag:error:validation-failed"
    assert body["status"] == 422
    assert body["instance"] == path
    assert body["code"] == "VALIDATION_FAILED"
    assert any(err["field"].endswith("project_id") for err in body["errors"])
    assert projects.projects == set()
    assert projects.get_or_create_calls == []
    assert projects.exists_calls == []
