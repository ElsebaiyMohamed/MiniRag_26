import asyncio
import logging
import random
import time
from dataclasses import dataclass, field

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.models.enums.asset_type_enums import AssetStatus, AssetType

from minirag.application.ports import (
    AssetRepository,
    ProjectRepository,
    ChunkRepository,
    Embedder,
    EmbeddingResult,
    IndexingMetrics,
    VectorStore,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexProjectCommand:
    project_id: int
    do_reset: bool = False
    page_size: int | None = None


@dataclass(frozen=True)
class IndexProjectResult:
    outcome: str
    project_status_before_run: dict[str, int]
    call_status: dict[str, int]
    embedding_tokens: int = 0
    failed_chunk_ids: list[int] = field(default_factory=list)


class IndexProject:
    """Indexes a project's chunked assets into a vector store."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        asset_repository: AssetRepository,
        chunk_repository: ChunkRepository,
        embedder: Embedder,
        vector_store: VectorStore,
        page_size: int = 500,
        embedding_batch_size: int = 100,
        max_concurrency: int = 1,
        max_retries: int = 3,
        retry_base_delay: float = 0.5,
        sleep=None,
        metrics: IndexingMetrics | None = None,
        jitter=None,
    ):
        self.project_repository = project_repository
        self.asset_repository = asset_repository
        self.chunk_repository = chunk_repository
        self.embedder = embedder
        self.vector_store = vector_store
        self.page_size = page_size
        self.embedding_batch_size = embedding_batch_size
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.sleep = sleep or asyncio.sleep
        self.metrics = metrics
        self.jitter = jitter or random.uniform
        if embedding_batch_size < 1 or page_size < 1 or max_concurrency < 1:
            raise ValueError("Indexing batch, page, and concurrency sizes must be positive")

        if max_retries < 0 or retry_base_delay < 0:
            raise ValueError("Retry settings must be nonnegative")
        self.embedding_semaphore = asyncio.Semaphore(max_concurrency)

    async def execute(
        self,
        command: IndexProjectCommand,
    ) -> IndexProjectResult:
        if not await self.project_repository.exists(command.project_id):
            raise ApplicationError(
                ErrorCode.PROJECT_NOT_FOUND,
                f"Project {command.project_id} was not found.",
            )

        assets = await self.asset_repository.get_project_assets(
            project_id=command.project_id,
            asset_type=AssetType.FILE.value,
        )

        call_status = {
            "file_success": 0,
            "file_failed": 0,
            "chunk_success": 0,
            "chunk_failed": 0,
        }
        embedding_tokens = 0
        failed_chunk_ids: list[int] = []

        if not assets:
            return IndexProjectResult(
                outcome="no_files",
                project_status_before_run={
                    "total_files": 0,
                    "uploaded_files": 0,
                    "chunked_files": 0,
                    "indexed_files": 0,
                },
                call_status=call_status,
            )

        project_status = {
            "total_files": len(assets),
            "uploaded_files": sum(
                asset.asset_status == AssetStatus.UPLOADED.value
                for asset in assets
            ),
            "chunked_files": sum(
                asset.asset_status == AssetStatus.CHUNKED.value
                for asset in assets
            ),
            "indexed_files": sum(
                asset.asset_status == AssetStatus.INDEXED.value
                for asset in assets
            ),
        }

        if command.do_reset:
            for asset in assets:
                if asset.asset_status == AssetStatus.INDEXED.value:
                    await self.asset_repository.set_status(
                        asset_id=asset.asset_id,
                        status=AssetStatus.CHUNKED.value,
                    )

            collection_created = await self.vector_store.create_collection(
                project_id=command.project_id,
                embedding_size=self.embedder.embedding_size,
                do_reset=True,
            )

            if not collection_created:
                return IndexProjectResult(
                    outcome="collection_error",
                    project_status_before_run=project_status,
                    call_status=call_status,
                )

            assets_to_index = [
                asset
                for asset in assets
                if asset.asset_status in (
                    AssetStatus.CHUNKED.value,
                    AssetStatus.INDEXED.value,
                )
            ]

            if not assets_to_index:
                outcome = (
                    "needs_chunking"
                    if project_status["uploaded_files"] > 0
                    else "nothing_to_index"
                )
                return IndexProjectResult(
                    outcome=outcome,
                    project_status_before_run=project_status,
                    call_status=call_status,
                )
        else:
            assets_to_index = [
                asset
                for asset in assets
                if asset.asset_status == AssetStatus.CHUNKED.value
            ]

            if not assets_to_index:
                outcome = (
                    "needs_chunking"
                    if project_status["uploaded_files"] > 0
                    else "nothing_to_index"
                )
                return IndexProjectResult(
                    outcome=outcome,
                    project_status_before_run=project_status,
                    call_status=call_status,
                )

            collection_created = await self.vector_store.create_collection(
                project_id=command.project_id,
                embedding_size=self.embedder.embedding_size,
                do_reset=False,
            )

            if not collection_created:
                return IndexProjectResult(
                    outcome="collection_error",
                    project_status_before_run=project_status,
                    call_status=call_status,
                )

        for asset in assets_to_index:
            asset_started = time.perf_counter()
            page_no = 1
            processed = 0
            failed = False
            total_chunks = await self.chunk_repository.count_asset_chunks(asset.asset_id)

            # Remove old vectors first, making retries safe.
            await self.vector_store.delete_asset_vectors(
                project_id=command.project_id,
                asset_id=asset.asset_id,
            )

            while True:
                chunks = await self.chunk_repository.get_page(
                    asset_id=asset.asset_id,
                    page_no=page_no,
                    page_size=command.page_size or self.page_size,
                )

                if not chunks:
                    break

                batches = [
                    chunks[offset:offset + self.embedding_batch_size]
                    for offset in range(0, len(chunks), self.embedding_batch_size)
                ]
                results = await asyncio.gather(*(
                    self._embed_with_retries([chunk.text for chunk in batch])
                    for batch in batches
                ))
                # gather preserves input order. Keep writes serial and metadata aligned.
                for batch, result in zip(batches, results, strict=True):
                    embedding_tokens += result.total_tokens or 0
                    ids = [chunk.chunk_id for chunk in batch]
                    if not result.success or len(result.vectors) != len(batch):
                        failed_chunk_ids.extend(ids)
                        failed = True
                        continue
                    try:
                        inserted = await self.vector_store.insert_many(
                            project_id=command.project_id,
                            texts=[chunk.text for chunk in batch],
                            vectors=result.vectors,
                            chunk_ids=ids,
                            asset_ids=[chunk.asset_id for chunk in batch],
                            metadatas=[chunk.metadata for chunk in batch],
                        )
                    except Exception as error:
                        logger.error("Vector insert failed (%s)", type(error).__name__)
                        failed_chunk_ids.extend(ids)
                        failed = True
                        continue
                    if inserted.failed or inserted.success != len(batch):
                        failed_chunk_ids.extend(inserted.failed_chunk_ids or ids)
                        failed = True

                processed += len(chunks)
                logger.info(
                    "Indexing asset=%s page=%s done=%s total=%s rate=%.2f chunks/s",
                    asset.asset_id, page_no, processed, total_chunks,
                    processed / max(time.perf_counter() - asset_started, 0.001),
                )
                page_no += 1

            # An asset is indexed only when every chunk was inserted.
            if failed or processed == 0:
                call_status["file_failed"] += 1
                call_status["chunk_failed"] += processed

                await self.vector_store.delete_asset_vectors(
                    project_id=command.project_id,
                    asset_id=asset.asset_id,
                )
            else:
                await self.asset_repository.set_status(
                    asset_id=asset.asset_id,
                    status=AssetStatus.INDEXED.value,
                )
                call_status["file_success"] += 1
                call_status["chunk_success"] += processed

            if self.metrics:
                self.metrics.chunks("failed" if failed else "indexed", processed)

        outcome = (
            "success"
            if call_status["file_success"] > 0
            else "failed"
        )

        return IndexProjectResult(
            outcome=outcome,
            project_status_before_run=project_status,
            call_status=call_status,
            embedding_tokens=embedding_tokens,
            failed_chunk_ids=failed_chunk_ids,
        )

    async def _embed_with_retries(self, texts: list[str]) -> EmbeddingResult:
        delay = min(self.retry_base_delay, 30.0)
        for attempt in range(self.max_retries + 1):
            async with self.embedding_semaphore:
                started = time.perf_counter()
                try:
                    result = await self.embedder.embed(texts)
                except Exception as error:  # noqa: BLE001 - isolate unexpected adapter failures to this batch
                    logger.error("Embedding failed (%s)", type(error).__name__)
                    result = EmbeddingResult([], False, error=type(error).__name__)
                if self.metrics:
                    valid = result.success and len(result.vectors) == len(texts)
                    self.metrics.embedding(
                        "success" if valid else "failure", time.perf_counter() - started
                    )

            status = result.status_code or 0
            if result.success or (status != 429 and not 500 <= status < 600):
                break
            if attempt == self.max_retries:
                break
            backoff = min(30.0, delay + self.jitter(0, delay * 0.25))
            await self.sleep(max(result.retry_after_seconds or 0, backoff))
            delay = min(delay * 2, 30.0)
        return result
