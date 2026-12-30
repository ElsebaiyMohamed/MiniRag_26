from sqlalchemy import select, delete, func

from .base_data_model import BaseDataModel
from .db_schemas import DataChunk


class ChunkDataModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client)
        self.db_client = db_client

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        return instance

    async def create_chunk(self, chunk: DataChunk):
        async with self.db_client() as session:
            async with session.begin():
                session.add(chunk)
            await session.refresh(chunk)

        return chunk

    async def get_chunk(self, chunk_id: int):
        async with self.db_client() as session:
                query = select(DataChunk).where(DataChunk.chunk_id==chunk_id)
                chunk =( await session.execute(query)).scalar_one_or_none()
                return chunk

    async def create_many_chunks(self, chunks: list, batch_size: int=100):
        async with self.db_client() as session:
            try:
                async with session.begin():
                    for i in range(0, len(chunks), batch_size):
                        session.add_all(chunks[i:i+batch_size])
                        await session.flush()
            except Exception as e:
                return 0
        return len(chunks)

    async def get_project_chunks(self, project_id: int, page_no: int = 1 , page_size:
    int=10):
        async with self.db_client() as session:
            stmt = (
                select(DataChunk)
                .where(DataChunk.chunk_project_id == project_id)
                .order_by(DataChunk.chunk_id)
                .offset((page_no - 1) * page_size)
                .limit(page_size)
            )
            result = await session.execute(stmt)
            records = result.scalars().all()
            return records
    async def get_project_asset_chunks(self, asset_id: int, page_no: int = 1, page_size: int=10):
        async with self.db_client() as session:
            stmt = select(DataChunk).where(DataChunk.chunk_asset_id == asset_id).order_by(DataChunk.chunk_id).offset((page_no - 1) * page_size).limit(page_size)
            result = await session.execute(stmt)
            records = result.scalars().all()
            return records

    async def count_project_asset_chunks(self, asset_id: int) -> int:
        async with self.db_client() as session:
            stmt = select(func.count(DataChunk.chunk_id)).where(
                DataChunk.chunk_asset_id == asset_id
            )
            return int((await session.execute(stmt)).scalar_one())

    async def delete_chunks_by_project_id(self, project_id: int):
        async with self.db_client() as session:
            async with session.begin():
                stmt = delete(DataChunk).where(
                    DataChunk.chunk_project_id == project_id
                )
                result = await session.execute(stmt)

        return result.rowcount

    async def delete_chunks_by_asset_id(self, asset_id: int):
        async with self.db_client() as session:
            async with session.begin():
                stmt = delete(DataChunk).where(DataChunk.chunk_asset_id == asset_id)
                result = await session.execute(stmt)
        return bool(result.rowcount)
