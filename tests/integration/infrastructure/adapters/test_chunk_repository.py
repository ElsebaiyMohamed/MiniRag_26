import pytest
from sqlalchemy import func, select

from infrastructure.adapters.repositories import SqlAlchemyChunkRepository
from models.db_schemas import Asset, DataChunk, Project
from models.enums.AssetTypeEnums import AssetStatus


@pytest.mark.asyncio
async def test_delete_project_removes_chunks_in_one_transaction(
    pgvector_session_factory,
):
    async with pgvector_session_factory() as session:
        session.add(Project(project_id=76))
        asset = Asset(
            asset_project_id=76,
            asset_type="file",
            asset_name="reset.txt",
            asset_size=20,
            asset_status=AssetStatus.CHUNKED.value,
        )
        session.add(asset)
        await session.flush()
        session.add(
            DataChunk(
                chunk_project_id=76,
                chunk_asset_id=asset.asset_id,
                chunk_text="chunk to remove",
                chunk_order=0,
                chunk_metadata={},
            )
        )
        await session.commit()

    repository = SqlAlchemyChunkRepository(pgvector_session_factory)

    assert await repository.delete_project(76) == 1

    async with pgvector_session_factory() as session:
        remaining = await session.scalar(
            select(func.count())
            .select_from(DataChunk)
            .where(DataChunk.chunk_project_id == 76)
        )

    assert remaining == 0
