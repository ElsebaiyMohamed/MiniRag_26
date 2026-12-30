
from types import SimpleNamespace

import pytest
from sqlalchemy.exc import IntegrityError

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.application.use_cases.ingestion.ports import NewAsset
from minirag.infrastructure.adapters import repositories


class FakeDatabaseError(Exception):
    def __init__(self, constraint_name):
        super().__init__("database integrity violation")
        self.diag = SimpleNamespace(
            constraint_name=constraint_name
        )


def build_asset():
    return NewAsset(
        project_id=1,
        asset_type="text/plain",
        asset_name="document.txt",
        asset_size=100,
        asset_status=0,
    )


def build_integrity_error(constraint_name):
    original_error = FakeDatabaseError(constraint_name)

    error = IntegrityError(
        "INSERT INTO assets ...",
        {},
        original_error,
    )

    return error


@pytest.mark.asyncio
async def test_create_translates_duplicate_asset_constraint(
    monkeypatch,
):
    integrity_error = build_integrity_error(
        "uq_assets_project_asset_name"
    )

    async def fake_create_asset(asset):
        raise integrity_error

    monkeypatch.setattr(
        repositories,
        "AssetDataModel",
        lambda db_client: SimpleNamespace(
            create_asset=fake_create_asset
        ),
    )

    repository = repositories.SqlAlchemyAssetRepository(
        db_client=object()
    )

    with pytest.raises(ApplicationError) as exc_info:
        await repository.create(build_asset())

    assert exc_info.value.code is ErrorCode.ASSET_ALREADY_EXISTS
    assert exc_info.value.__cause__ is integrity_error


@pytest.mark.asyncio
async def test_create_translates_asyncpg_duplicate_asset_constraint(
    monkeypatch,
):
    integrity_error = build_integrity_error(None)
    asyncpg_error = Exception("duplicate key value violates unique constraint")
    asyncpg_error.constraint_name = "uq_assets_project_asset_name"
    integrity_error.orig.__cause__ = asyncpg_error

    async def fake_create_asset(asset):
        raise integrity_error

    monkeypatch.setattr(
        repositories,
        "AssetDataModel",
        lambda db_client: SimpleNamespace(
            create_asset=fake_create_asset
        ),
    )

    repository = repositories.SqlAlchemyAssetRepository(
        db_client=object()
    )

    with pytest.raises(ApplicationError) as exc_info:
        await repository.create(build_asset())

    assert exc_info.value.code is ErrorCode.ASSET_ALREADY_EXISTS
    assert exc_info.value.__cause__ is integrity_error


@pytest.mark.asyncio
async def test_create_reraises_unrelated_integrity_error(
    monkeypatch,
):
    integrity_error = build_integrity_error(
        "some_other_constraint"
    )

    async def fake_create_asset(asset):
        raise integrity_error

    monkeypatch.setattr(
        repositories,
        "AssetDataModel",
        lambda db_client: SimpleNamespace(
            create_asset=fake_create_asset
        ),
    )

    repository = repositories.SqlAlchemyAssetRepository(
        db_client=object()
    )

    with pytest.raises(IntegrityError) as exc_info:
        await repository.create(build_asset())

    assert exc_info.value is integrity_error


@pytest.mark.asyncio
async def test_project_repository_exists(monkeypatch):
    async def fake_get_project(project_id):
        return object() if project_id == 10 else None

    monkeypatch.setattr(
        repositories,
        "ProjectDataModel",
        lambda db_client: SimpleNamespace(get_project=fake_get_project),
    )

    repository = repositories.SqlAlchemyProjectRepository(object())

    assert await repository.exists(10) is True
    assert await repository.exists(11) is False


@pytest.mark.asyncio
async def test_project_repository_get_or_create_returns_project_id(monkeypatch):
    project = SimpleNamespace(project_id=25)
    calls = []

    async def fake_get_project_or_create_one(project_id):
        calls.append(project_id)
        return project

    monkeypatch.setattr(
        repositories,
        "ProjectDataModel",
        lambda db_client: SimpleNamespace(
            get_project_or_create_one=fake_get_project_or_create_one,
        ),
    )

    repository = repositories.SqlAlchemyProjectRepository(object())

    assert await repository.get_or_create(25) == 25
    assert calls == [25]


@pytest.mark.asyncio
async def test_asset_repository_create_maps_new_asset(monkeypatch):
    captured = []
    created_asset = SimpleNamespace(asset_name="stored-document.txt")

    async def fake_create_asset(asset):
        captured.append(asset)
        return created_asset

    monkeypatch.setattr(
        repositories,
        "AssetDataModel",
        lambda db_client: SimpleNamespace(create_asset=fake_create_asset),
    )

    repository = repositories.SqlAlchemyAssetRepository(object())
    result = await repository.create(build_asset())

    assert result.asset_name == "stored-document.txt"
    assert len(captured) == 1
    assert captured[0].asset_project_id == 1
    assert captured[0].asset_type == "text/plain"
    assert captured[0].asset_name == "document.txt"
    assert captured[0].asset_size == 100
    assert captured[0].asset_status == 0
