import asyncio
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from minirag.application.errors import (
    ApplicationError,
    DocumentLoadError,
    ErrorCode,
)
from minirag.application.ports import (
    AssetRepository,
    ChunkRepository,
    LoaderResolver,
    ProjectRepository,
)
from minirag.application.use_cases.process_asset import (
    ProcessAsset,
    ProcessAssetCommand,
)
from minirag.domain.ingestion import InvalidChunkParamsError, validate_chunk_params
from minirag.domain.projects import (
    AssetStatus,
    AssetType,
    ProjectAssetSummary,
    plan_processing,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessProjectCommand:
    project_id: int
    chunker: str | None = None
    chunk_size: int | None = 1000
    overlap_size: int | None = 20
    do_reset: bool = False


@dataclass(frozen=True)
class ProcessedFile:
    file_name: str
    file_type: str
    outcome: str
    duration_seconds: float
    error: str | None = None


@dataclass(frozen=True)
class ProcessProjectResult:
    outcome: str
    total_no_files: int
    no_files_proceeds: int
    no_files_success: int
    no_records_added: int
    file_results: list[ProcessedFile]


class ProcessProject:
    """Coordinates project-level selection and processing of uploaded assets."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        asset_repository: AssetRepository,
        chunk_repository: ChunkRepository,
        process_asset: ProcessAsset,
        loader_registry: LoaderResolver,
        processing_semaphore: asyncio.Semaphore,
    ):
        self.project_repository = project_repository
        self.asset_repository = asset_repository
        self.chunk_repository = chunk_repository
        self.process_asset = process_asset
        self.loader_registry = loader_registry
        self.processing_semaphore = processing_semaphore

    async def execute(
        self,
        command: ProcessProjectCommand,
    ) -> ProcessProjectResult:
        try:
            chunk_size, overlap_size = validate_chunk_params(
                command.chunk_size,
                command.overlap_size,
            )
        except InvalidChunkParamsError as exc:
            raise ApplicationError(
                ErrorCode.INVALID_CHUNK_PARAMS,
                str(exc),
            ) from exc

        if not await self.project_repository.exists(command.project_id):
            raise ApplicationError(
                ErrorCode.PROJECT_NOT_FOUND,
                f"Project {command.project_id} was not found.",
            )

        assets = await self.asset_repository.get_project_assets(
            project_id=command.project_id,
            asset_type=AssetType.FILE.value,
        )
        total_files = len(assets)
        plan = plan_processing(
            [
                ProjectAssetSummary(
                    asset_id=asset.asset_id,
                    asset_status=asset.asset_status,
                )
                for asset in assets
            ],
            do_reset=command.do_reset,
        )
        if plan.outcome == "no_files":
            return self._result("no_files", total_files, 0, 0, 0, [])

        for asset_id in plan.reset_asset_ids:
            await self.asset_repository.set_status(
                asset_id=asset_id,
                status=AssetStatus.UPLOADED.value,
            )
        if plan.delete_project_chunks:
            await self.chunk_repository.delete_project(command.project_id)

        if plan.outcome == "already_processed":
            return self._result(
                "already_processed", total_files, 0, 0, 0, []
            )

        selected_id_set = set(plan.selected_asset_ids)
        selected_assets = [
            asset for asset in assets if asset.asset_id in selected_id_set
        ]

        file_results: list[ProcessedFile] = []
        chunks_added = 0
        successful_files = 0
        supported_extensions = self.loader_registry.supported_extensions()

        for asset in selected_assets:
            extension = Path(asset.asset_name).suffix.lower()
            file_type = (
                extension.lstrip(".")
                if extension in supported_extensions
                else "other"
            )
            started = time.perf_counter()
            outcome = "failure"
            error: str | None = None

            try:
                async with self.processing_semaphore:
                    result = await self.process_asset.execute(
                        ProcessAssetCommand(
                            project_id=command.project_id,
                            asset_id=asset.asset_id,
                            asset_name=asset.asset_name,
                            chunker=command.chunker,
                            chunk_size=chunk_size,
                            overlap_size=overlap_size,
                        )
                    )
                if result.success:
                    chunks_added += result.chunk_count
                    successful_files += 1
                    outcome = "success"
                else:
                    error = "No chunks were produced or persisted."
                    logger.warning(
                        "Asset %s in project %s produced no persisted chunks",
                        asset.asset_id,
                        command.project_id,
                    )


            except DocumentLoadError as exc:

                error = str(exc)

                logger.warning(

                    "Could not load asset %s in project %s: %s",

                    asset.asset_id,

                    command.project_id,

                    error,

                )

            except Exception:

                error = "File processing failed."

                logger.exception(

                    "Failed to process asset %s in project %s",

                    asset.asset_id,

                    command.project_id,

                )
            finally:
                file_results.append(
                    ProcessedFile(
                        file_name=asset.asset_name,
                        file_type=file_type,
                        outcome=outcome,
                        duration_seconds=time.perf_counter() - started,
                        error=error,
                    )
                )

        return self._result(
            "processed",
            total_files,
            len(selected_assets),
            successful_files,
            chunks_added,
            file_results,
        )

    @staticmethod
    def _result(
        outcome: str,
        total_files: int,
        files_processed: int,
        files_success: int,
        chunks_added: int,
        file_results: list[ProcessedFile],
    ) -> ProcessProjectResult:
        return ProcessProjectResult(
            outcome=outcome,
            total_no_files=total_files,
            no_files_proceeds=files_processed,
            no_files_success=files_success,
            no_records_added=chunks_added,
            file_results=file_results,
        )
