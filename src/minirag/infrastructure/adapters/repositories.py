from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.application.use_cases.indexing.ports import (
    ChunkRepository,
    IndexableChunk,
)
from minirag.application.use_cases.ingestion.ports import (
    AssetRecord,
    AssetProcessingRepository,
    AssetRepository,
    NewAsset,
    NewChunk,
    ProjectAsset,
    ProjectRepository,
)
from minirag.models.asset_data_model import AssetDataModel
from minirag.models.chunk_data_model import ChunkDataModel
from minirag.models.project_data_model import ProjectDataModel
from minirag.models.db_schemas import Asset, DataChunk
from minirag.models.enums.asset_type_enums import AssetStatus


class SqlAlchemyProjectRepository(ProjectRepository):
    def __init__(self, db_client):
        self.model = ProjectDataModel(db_client)

    async def get_or_create(self, project_id: int) -> int:
        project = await self.model.get_project_or_create_one(
            project_id=project_id
        )
        return project.project_id

    async def exists(self, project_id: int) -> bool:
        return await self.model.get_project(project_id=project_id) is not None


class SqlAlchemyAssetRepository(AssetRepository):
    def __init__(self, db_client):
        self.model = AssetDataModel(db_client)

    async def create(self, asset: NewAsset) -> AssetRecord:
        db_asset = Asset(
            asset_project_id=asset.project_id,
            asset_type=asset.asset_type,
            asset_name=asset.asset_name,
            asset_size=asset.asset_size,
            asset_status=asset.asset_status,
        )

        try:
            created_asset = await self.model.create_asset(db_asset)
        except IntegrityError as exc:
            # Drivers expose constraint metadata differently. Psycopg places it
            # under ``orig.diag``; asyncpg exposes it on the underlying
            # exception chained by SQLAlchemy. Inspect the exception chain so
            # the application error contract is consistent across drivers.
            error = exc.orig
            constraint_name = None
            seen_errors = set()
            while error is not None and id(error) not in seen_errors:
                seen_errors.add(id(error))
                diagnostics = getattr(error, "diag", None)
                constraint_name = (
                    getattr(diagnostics, "constraint_name", None)
                    or getattr(error, "constraint_name", None)
                )
                if constraint_name is not None:
                    break
                error = error.__cause__ or error.__context__

            if constraint_name == "uq_assets_project_asset_name":
                raise ApplicationError(
                    ErrorCode.ASSET_ALREADY_EXISTS,
                    f"Asset {asset.asset_name!r} already exists in project {asset.project_id}.",
                ) from exc
            raise

        return AssetRecord(asset_name=created_asset.asset_name)

    async def get_project_assets(
        self,
        project_id: int,
        asset_type: str,
    ) -> list[ProjectAsset]:
        assets = await self.model.get_all_project_assets(
            asset_project_id=project_id,
            asset_type=asset_type,
        )
        return [
            ProjectAsset(
                asset_id=asset.asset_id,
                asset_name=asset.asset_name,
                asset_status=asset.asset_status,
            )
            for asset in assets
        ]

    async def set_status(self, asset_id: int, status: int) -> None:
        await self.model.set_asset_status(asset_id=asset_id, status=status)


class SqlAlchemyAssetProcessingRepository(AssetProcessingRepository):
    """Atomically persists chunks and advances the asset processing state."""

    def __init__(self, db_client):
        self.db_client = db_client

    async def persist(self, asset_id: int, chunks: list[NewChunk]) -> int:
        if not chunks or any(chunk.asset_id != asset_id for chunk in chunks):
            return 0

        async with self.db_client() as session:
            async with session.begin():
                result = await session.execute(
                    update(Asset)
                    .where(Asset.asset_id == asset_id)
                    .values(asset_status=AssetStatus.CHUNKED.value)
                )
                if result.rowcount == 0:
                    return 0

                session.add_all(
                    [
                        DataChunk(
                            chunk_project_id=chunk.project_id,
                            chunk_asset_id=chunk.asset_id,
                            chunk_text=chunk.text,
                            chunk_order=chunk.order,
                            chunk_metadata=chunk.metadata,
                        )
                        for chunk in chunks
                    ]
                )
                await session.flush()

        return len(chunks)


class SqlAlchemyChunkRepository(ChunkRepository):
    def __init__(self, db_client):
        self.model = ChunkDataModel(db_client)

    async def get_page(
        self,
        asset_id: int,
        page_no: int,
        page_size: int,
    ) -> list[IndexableChunk]:
        chunks = await self.model.get_project_asset_chunks(
            asset_id=asset_id,
            page_no=page_no,
            page_size=page_size,
        )
        return [
            IndexableChunk(
                chunk_id=chunk.chunk_id,
                asset_id=chunk.chunk_asset_id,
                text=chunk.chunk_text,
                metadata=chunk.chunk_metadata or {},
            )
            for chunk in chunks
        ]

    async def delete_project(self, project_id: int) -> int:
        return await self.model.delete_chunks_by_project_id(project_id)

    async def count_asset_chunks(self, asset_id: int) -> int:
        return await self.model.count_project_asset_chunks(asset_id)
