import asyncio
import logging
import random
import time
from dataclasses import dataclass, field

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.domain.indexing import (
    JITTER_RATIO,
    MAX_RETRY_DELAY_SECONDS,
    decide_retry,
    evaluate_asset_indexing,
    is_retryable_status,
    resolve_project_index_outcome,
    slice_batches,
    validate_indexing_config,
)
from minirag.domain.projects import (
    AssetStatus,
    AssetType,
    ProjectAssetSummary,
    plan_indexing,
)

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
        validate_indexing_config(
            page_size=page_size,
            embedding_batch_size=embedding_batch_size,
            max_concurrency=max_concurrency,
            max_retries=max_retries,
            retry_base_delay=retry_base_delay,
        )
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

        plan = plan_indexing(
            [
                ProjectAssetSummary(
                    asset_id=asset.asset_id,
                    asset_status=asset.asset_status,
                )
                for asset in assets
            ],
            do_reset=command.do_reset,
        )
        project_status = plan.status_before_run.to_dict()

        if plan.outcome == "no_files":
            return IndexProjectResult(
                outcome="no_files",
                project_status_before_run=project_status,
                call_status=call_status,
            )

        for asset_id in plan.reset_asset_ids:
            await self.asset_repository.set_status(
                asset_id=asset_id,
                status=AssetStatus.CHUNKED.value,
            )

        if plan.should_create_collection:
            collection_created = await self.vector_store.create_collection(
                project_id=command.project_id,
                embedding_size=self.embedder.embedding_size,
                do_reset=command.do_reset,
            )
            if not collection_created:
                return IndexProjectResult(
                    outcome="collection_error",
                    project_status_before_run=project_status,
                    call_status=call_status,
                )

        if plan.outcome in ("needs_chunking", "nothing_to_index"):
            return IndexProjectResult(
                outcome=plan.outcome,
                project_status_before_run=project_status,
                call_status=call_status,
            )

        selected_id_set = set(plan.selected_asset_ids)
        assets_to_index = [
            asset for asset in assets if asset.asset_id in selected_id_set
        ]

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

                batches = slice_batches(chunks, self.embedding_batch_size)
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
            asset_outcome = evaluate_asset_indexing(
                processed=processed,
                failed=failed,
            )
            call_status["file_success"] += asset_outcome.file_success_delta
            call_status["file_failed"] += asset_outcome.file_failed_delta
            call_status["chunk_success"] += asset_outcome.chunk_success_delta
            call_status["chunk_failed"] += asset_outcome.chunk_failed_delta

            if asset_outcome.should_rollback_vectors:
                await self.vector_store.delete_asset_vectors(
                    project_id=command.project_id,
                    asset_id=asset.asset_id,
                )
            elif asset_outcome.should_mark_indexed:
                await self.asset_repository.set_status(
                    asset_id=asset.asset_id,
                    status=AssetStatus.INDEXED.value,
                )

            if self.metrics:
                self.metrics.chunks("failed" if failed else "indexed", processed)

        outcome = resolve_project_index_outcome(call_status["file_success"])

        return IndexProjectResult(
            outcome=outcome,
            project_status_before_run=project_status,
            call_status=call_status,
            embedding_tokens=embedding_tokens,
            failed_chunk_ids=failed_chunk_ids,
        )

    async def _embed_with_retries(self, texts: list[str]) -> EmbeddingResult:
        delay = min(self.retry_base_delay, MAX_RETRY_DELAY_SECONDS)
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

            if result.success or not is_retryable_status(result.status_code):
                break
            if attempt == self.max_retries:
                break
            decision = decide_retry(
                success=result.success,
                status_code=result.status_code,
                attempt=attempt,
                max_retries=self.max_retries,
                base_delay=delay,
                jitter_value=self.jitter(0, delay * JITTER_RATIO),
                retry_after_seconds=result.retry_after_seconds,
            )
            await self.sleep(decision.delay_seconds)
            delay = decision.next_base_delay_seconds
        return result
