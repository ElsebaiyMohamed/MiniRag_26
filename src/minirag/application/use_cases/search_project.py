from dataclasses import dataclass, replace

from minirag.application.errors import ApplicationError, ErrorCode
from minirag.application.ports import (
    EmbeddingTelemetry,
    ProjectRepository,
    ProjectSearchVectorStore,
    QueryEmbedder,
    RetrievedChunk,
)


@dataclass(frozen=True)
class SearchProjectCommand:
    project_id: int
    text: str
    limit: int = 10


@dataclass(frozen=True)
class SearchProjectResult:
    outcome: str
    documents: list[RetrievedChunk]
    telemetry: EmbeddingTelemetry


class SearchProject:
    """Embeds a query and retrieves relevant project documents."""

    def __init__(
        self,
        project_repository: ProjectRepository,
        query_embedder: QueryEmbedder,
        vector_store: ProjectSearchVectorStore,
    ):
        self.project_repository = project_repository
        self.query_embedder = query_embedder
        self.vector_store = vector_store

    async def execute(
        self,
        command: SearchProjectCommand,
    ) -> SearchProjectResult:
        if not await self.project_repository.exists(command.project_id):
            raise ApplicationError(
                ErrorCode.PROJECT_NOT_FOUND,
                f"Project {command.project_id} was not found.",
                extra={"project_id": command.project_id},
            )

        embedding_result = await self.query_embedder.embed_query(
            command.text
        )

        telemetry = embedding_result.telemetry

        if not telemetry.success or embedding_result.vector is None:
            return SearchProjectResult(
                outcome="embedding_error",
                documents=[],
                telemetry=telemetry,
            )

        documents = await self.vector_store.search(
            project_id=command.project_id,
            vector=embedding_result.vector,
            limit=command.limit,
        )

        # Do not expose the raw query embedding through API telemetry.
        safe_telemetry = replace(telemetry, content=[])

        if documents is None:
            return SearchProjectResult(
                outcome="search_error",
                documents=[],
                telemetry=safe_telemetry,
            )

        return SearchProjectResult(
            outcome="success",
            documents=documents,
            telemetry=safe_telemetry,
        )
