import pytest
from sqlalchemy import func, select

from minirag.infrastructure.adapters.repositories import SqlAlchemyChunkRepository
from minirag.models.db_schemas import Asset, DataChunk, Project
from minirag.models.enums.asset_type_enums import AssetStatus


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


@pytest.mark.asyncio
async def test_get_page_maps_chunk_fields_and_normalizes_empty_metadata(
    pgvector_session_factory,
):
    async with pgvector_session_factory() as session:
        session.add(Project(project_id=77))
        asset = Asset(
            asset_project_id=77,
            asset_type="file",
            asset_name="page.txt",
            asset_size=20,
            asset_status=AssetStatus.CHUNKED.value,
        )
        session.add(asset)
        await session.flush()
        session.add_all(
            [
                DataChunk(
                    chunk_project_id=77,
                    chunk_asset_id=asset.asset_id,
                    chunk_text="first",
                    chunk_order=0,
                    chunk_metadata=None,
                ),
                DataChunk(
                    chunk_project_id=77,
                    chunk_asset_id=asset.asset_id,
                    chunk_text="second",
                    chunk_order=1,
                    chunk_metadata={"page": 2},
                ),
            ]
        )
        await session.commit()
        asset_id = asset.asset_id

    repository = SqlAlchemyChunkRepository(pgvector_session_factory)

    page = await repository.get_page(asset_id, page_no=1, page_size=1)
    assert await repository.count_asset_chunks(asset_id) == 2
    assert await repository.count_asset_chunks(asset_id + 100) == 0
    second_page = await repository.get_page(asset_id, page_no=2, page_size=1)

    assert len(page) == 1
    assert page[0].asset_id == asset_id
    assert page[0].text == "first"
    assert page[0].metadata == {}
    assert len(second_page) == 1
    assert second_page[0].text == "second"
    assert second_page[0].metadata == {"page": 2}
