import asyncio
import inspect
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from minirag.application.use_cases.answer_question import AnswerQuestion
from minirag.application.use_cases.get_available_formats import GetAvailableFormats
from minirag.application.use_cases.index_project import IndexProject
from minirag.application.use_cases.ingest_file import IngestFile
from minirag.application.use_cases.process_asset import ProcessAsset
from minirag.application.use_cases.process_project import ProcessProject
from minirag.application.use_cases.search_project import SearchProject
from minirag.helpers import Settings, get_settings
from minirag.infrastructure.adapters import (
    LLMAnswerGenerator,
    LLMEmbedder,
    LLMQueryEmbedder,
    LocalAssetFileResolver,
    LocalFileStorage,
    PgVectorStoreAdapter,
    SqlAlchemyAssetProcessingRepository,
    SqlAlchemyAssetRepository,
    SqlAlchemyChunkRepository,
    SqlAlchemyProjectRepository,
    TemplateRAGPromptBuilder,
)
from minirag.infrastructure.adapters.indexing_metrics import PrometheusIndexingMetrics
from minirag.ingestion.chunkers import create_default_chunker_factory
from minirag.ingestion.loaders import create_default_loader_registry
from minirag.ingestion.loaders.pagination import PageLayout

logger = logging.getLogger(__name__)

# (default, maximum) input counts per document embedding request.
EMBEDDING_BATCH_LIMITS = {"COHERE": (96, 96), "OPENAI": (100, 2048)}


@dataclass(slots=True)
class Container:
    """Long-lived infrastructure resources and application use cases."""

    settings: Settings
    db_engine: object
    db_session_factory: object
    generation_client: object
    embedding_client: object
    vectordb_client: object
    loader_registry: object
    chunker_factory: object
    processing_semaphore: asyncio.Semaphore
    ingest_file: IngestFile
    process_project: ProcessProject
    index_project: IndexProject
    search_project: SearchProject
    answer_question: AnswerQuestion
    get_available_formats: GetAvailableFormats

    async def close(self) -> None:
        errors = []

        resources = [
            (self.vectordb_client, "disconnect"),
            (self.generation_client, None),
            (self.embedding_client, None),
            (self.db_engine, "dispose"),
        ]
        closed_clients = set()

        for resource, method_name in resources:
            if resource is None:
                continue
            if method_name is None:
                if id(resource) in closed_clients:
                    continue
                closed_clients.add(id(resource))
                try:
                    await _close_client(resource)
                except Exception as exc:
                    logger.exception(
                        "Failed to close %s",
                        type(resource).__name__,
                    )
                    errors.append(exc)
                continue

            try:
                await getattr(resource, method_name)()
            except Exception as exc:
                logger.exception(
                    "Failed to close %s",
                    type(resource).__name__,
                )
                errors.append(exc)

        if errors:
            raise errors[0]


async def _close_client(client: object) -> None:
    """Close an async provider client without assuming one SDK's API."""
    close_method = getattr(client, "aclose", None) or getattr(
        client, "close", None
    )
    if close_method is None:
        return

    result = close_method()
    if inspect.isawaitable(result):
        await result


async def build_container(settings: Settings | None = None) -> Container:
    """Construct and connect every long-lived dependency exactly once."""
    # Provider packages load optional SDKs; defer them until application startup.
    from minirag.stores.llm import LLMProviderFactory
    from minirag.stores.llm.templates import TemplateParser
    from minirag.stores.vectordb import VectorDBProviderFactory

    settings = settings or get_settings()
    postgres_password = settings.POSTGRES_PASSWORD.get_secret_value()
    postgres_url = (
        "postgresql+asyncpg://"
        f"{settings.POSTGRES_USERNAME}:{postgres_password}@"
        f"{settings.POSTGRES_HOST}:{settings.POSTGRES_PORT}/"
        f"{settings.POSTGRES_MAIN_DATABASE}"
    )
    db_engine = create_async_engine(postgres_url)
    generation_client = None
    embedding_client = None
    vectordb_client = None

    try:
        db_session_factory = sessionmaker(
            bind=db_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
        loader_registry = create_default_loader_registry(
            page_layout=PageLayout(
                width_mm=settings.PAGE_WIDTH_MM,
                height_mm=settings.PAGE_HEIGHT_MM,
                margin_mm=settings.PAGE_MARGIN_MM,
                character_width_mm=settings.PAGE_CHARACTER_WIDTH_MM,
                line_height_mm=settings.PAGE_LINE_HEIGHT_MM,
            ),
            csv_rows_per_page=settings.CSV_ROWS_PER_PAGE,
            xlsx_rows_per_page=settings.XLSX_ROWS_PER_PAGE,
            csv_rows_per_doc=settings.CSV_ROWS_PER_DOC,
            csv_max_rows=settings.CSV_MAX_ROWS,
            xlsx_rows_per_doc=settings.XLSX_ROWS_PER_DOC,
            xlsx_max_cells=settings.XLSX_MAX_CELLS,
            xlsx_skip_hidden_sheets=settings.XLSX_SKIP_HIDDEN_SHEETS,
            epub_max_chars=settings.EPUB_MAX_CHARS,
        )

        chunker_factory = create_default_chunker_factory(default_name=settings.CHUNKER)
        processing_semaphore = asyncio.Semaphore(
            settings.PROCESSING_MAX_CONCURRENCY
        )

        llm_factory = LLMProviderFactory(settings)
        generation_client = llm_factory.create(
            provider=settings.GENERATION_BACKEND
        )
        generation_client.set_generation_model(
            model_id=settings.GENERATION_MODEL_ID
        )
        embedding_client = llm_factory.create(
            provider=settings.EMBEDDING_BACKEND
        )
        embedding_client.set_embedding_model(
            model_id=settings.EMBEDDING_MODEL_ID,
            embedding_size=settings.EMBEDDING_MODEL_SIZE,
        )

        vectordb_factory = VectorDBProviderFactory(
            settings,
            db_client=db_session_factory,
        )
        vectordb_client = vectordb_factory.create(
            provider=settings.VECTORDB_BACKEND
        )
        await vectordb_client.connect()

        project_repository = SqlAlchemyProjectRepository(
            db_session_factory
        )
        asset_repository = SqlAlchemyAssetRepository(db_session_factory)
        chunk_repository = SqlAlchemyChunkRepository(db_session_factory)
        processing_repository = SqlAlchemyAssetProcessingRepository(
            db_session_factory
        )
        vector_store = PgVectorStoreAdapter(vectordb_client)
        embedder = LLMEmbedder(embedding_client, normalization=settings.AR_NORMALIZE)
        query_embedder = LLMQueryEmbedder(embedding_client, normalization=settings.AR_NORMALIZE)
        search_project = SearchProject(
            project_repository=project_repository,
            query_embedder=query_embedder,
            vector_store=vector_store,
        )
        template_parser = TemplateParser(
            language=settings.PRIMARY_LANG,
            default_language=settings.DEFAULT_LANG,
        )
        get_available_formats = GetAvailableFormats(
            loader_resolver=loader_registry,
        )

        ingest_file = IngestFile(
            loader_registry=loader_registry,
            file_storage=LocalFileStorage(Path(__file__).resolve().parents[2]),
            project_repository=project_repository,
            asset_repository=asset_repository,
            allowed_mime_types=set(settings.FILE_ALLOWED_EXTENTIONS),
            max_size_bytes=settings.FILE_MAX_SIZE_IN_MB * 1024 * 1024,
            chunk_size=settings.FILE_DEAFAULT_CHUNK_SIZE,
        )
        process_asset = ProcessAsset(
            file_resolver=LocalAssetFileResolver(
                Path(__file__).resolve().parents[2]
            ),
            loader_registry=loader_registry,
            chunker_factory=chunker_factory,
            processing_repository=processing_repository,
        )
        process_project = ProcessProject(
            project_repository=project_repository,
            asset_repository=asset_repository,
            chunk_repository=chunk_repository,
            process_asset=process_asset,
            loader_registry=loader_registry,
            processing_semaphore=processing_semaphore,
        )
        backend = settings.EMBEDDING_BACKEND.upper()
        default_batch_size, embedding_batch_limit = EMBEDDING_BATCH_LIMITS[backend]
        requested_batch_size = settings.EMBEDDING_BATCH_SIZE or default_batch_size
        if requested_batch_size > embedding_batch_limit:
            logger.warning(
                "Clamping EMBEDDING_BATCH_SIZE from %s to %s limit %s",
                requested_batch_size,
                backend,
                embedding_batch_limit,
            )
        index_project = IndexProject(
            project_repository=project_repository,
            asset_repository=asset_repository,
            chunk_repository=chunk_repository,
            embedder=embedder,
            vector_store=vector_store,
            page_size=settings.INDEX_PAGE_SIZE,
            embedding_batch_size=min(requested_batch_size, embedding_batch_limit),
            max_concurrency=settings.EMBEDDING_MAX_CONCURRENCY,
            max_retries=settings.EMBEDDING_MAX_RETRIES,
            retry_base_delay=settings.EMBEDDING_RETRY_BASE_DELAY_SEC,
            metrics=PrometheusIndexingMetrics(),
        )
        answer_question = AnswerQuestion(
            search_project=search_project,
            prompt_builder=TemplateRAGPromptBuilder(template_parser),
            answer_generator=LLMAnswerGenerator(generation_client),
            retrieval_min_score=settings.RETRIEVAL_MIN_SCORE,
        )

        return Container(
            settings=settings,
            db_engine=db_engine,
            db_session_factory=db_session_factory,
            generation_client=generation_client,
            embedding_client=embedding_client,
            vectordb_client=vectordb_client,
            loader_registry=loader_registry,
            get_available_formats=get_available_formats,
            chunker_factory=chunker_factory,
            processing_semaphore=processing_semaphore,
            ingest_file=ingest_file,
            process_project=process_project,
            index_project=index_project,
            search_project=search_project,
            answer_question=answer_question,
        )
    except BaseException:
        if vectordb_client is not None:
            try:
                await vectordb_client.disconnect()
            except Exception:
                logger.exception(
                    "Failed to disconnect vector client during startup rollback"
                )

        closed_clients = set()
        for client in (embedding_client, generation_client):
            if client is None or id(client) in closed_clients:
                continue
            closed_clients.add(id(client))
            try:
                await _close_client(client)
            except Exception:
                logger.exception(
                    "Failed to close LLM client during startup rollback"
                )

        try:
            await db_engine.dispose()
        except Exception:
            logger.exception(
                "Failed to dispose database engine during startup rollback"
            )
        raise
