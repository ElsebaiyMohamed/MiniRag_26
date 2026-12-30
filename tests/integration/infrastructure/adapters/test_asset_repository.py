
import uuid

import pytest
from sqlalchemy import select

from minirag.application.use_cases.ingestion.ports import (
    AssetRecord,
    NewAsset,
)
from minirag.infrastructure.adapters.repositories import SqlAlchemyAssetRepository
from minirag.models.db_schemas import Asset, Project


@pytest.mark.asyncio
async def test_create_asset_persists_asset_and_returns_record(
    pgvector_session_factory,
):
    async with pgvector_session_factory() as session:
        session.add(Project(project_id=50))
        await session.commit()

    repository = SqlAlchemyAssetRepository(pgvector_session_factory)

    new_asset = NewAsset(
        project_id=50,
        asset_type="file",
        asset_name="stored_document.txt",
        asset_size=128,
        asset_status=0,
    )

    result = await repository.create(new_asset)

    assert result == AssetRecord(asset_name="stored_document.txt")

    async with pgvector_session_factory() as session:
        asset = await session.scalar(
            select(Asset).where(Asset.asset_name == "stored_document.txt")
        )

        project = await session.get(Project, 50)

    assert asset is not None

    # Verify the repository persisted all supplied fields.
    assert asset.asset_project_id == 50
    assert asset.asset_type == "file"
    assert asset.asset_name == "stored_document.txt"
    assert asset.asset_size == 128
    assert asset.asset_status == 0

    # Verify generated and default fields.
    assert isinstance(asset.asset_uuid, uuid.UUID)
    assert asset.asset_config is None
    assert asset.asset_pushed_at is not None

    # Verify the asset references the expected existing project.
    assert project is not None
    assert asset.asset_project_id == project.project_id


@pytest.mark.asyncio
async def test_create_asset_translates_project_name_conflict(
    pgvector_session_factory,
):
    from minirag.application.errors import ApplicationError, ErrorCode

    async with pgvector_session_factory() as session:
        session.add(Project(project_id=51))
        await session.commit()

    repository = SqlAlchemyAssetRepository(pgvector_session_factory)
    asset = NewAsset(
        project_id=51,
        asset_type="file",
        asset_name="duplicate.txt",
        asset_size=10,
        asset_status=0,
    )

    await repository.create(asset)

    with pytest.raises(ApplicationError) as exc_info:
        await repository.create(asset)
    assert exc_info.value.code is ErrorCode.ASSET_ALREADY_EXISTS


@pytest.mark.asyncio
async def test_get_project_assets_filters_by_project_and_type(
    pgvector_session_factory,
):
    async with pgvector_session_factory() as session:
        session.add_all([Project(project_id=52), Project(project_id=53)])
        await session.flush()
        session.add_all(
            [
                Asset(
                    asset_project_id=52,
                    asset_type="file",
                    asset_name="first.txt",
                    asset_size=1,
                    asset_status=0,
                ),
                Asset(
                    asset_project_id=52,
                    asset_type="url",
                    asset_name="second.txt",
                    asset_size=2,
                    asset_status=1,
                ),
                Asset(
                    asset_project_id=53,
                    asset_type="file",
                    asset_name="third.txt",
                    asset_size=3,
                    asset_status=2,
                ),
            ]
        )
        await session.commit()

    repository = SqlAlchemyAssetRepository(pgvector_session_factory)

    assets = await repository.get_project_assets(52, "file")

    assert len(assets) == 1
    assert assets[0].asset_name == "first.txt"
    assert assets[0].asset_status == 0
    assert assets[0].asset_id > 0


@pytest.mark.asyncio
async def test_set_status_updates_existing_asset_and_ignores_missing_id(
    pgvector_session_factory,
):
    async with pgvector_session_factory() as session:
        session.add(Project(project_id=54))
        asset = Asset(
            asset_project_id=54,
            asset_type="file",
            asset_name="status.txt",
            asset_size=10,
            asset_status=0,
        )
        session.add(asset)
        await session.commit()
        asset_id = asset.asset_id

    repository = SqlAlchemyAssetRepository(pgvector_session_factory)

    assert await repository.set_status(asset_id, 2) is None
    assert await repository.set_status(-1, 1) is None

    async with pgvector_session_factory() as session:
        persisted = await session.get(Asset, asset_id)

    assert persisted.asset_status == 2
