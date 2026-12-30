from minirag.application.use_cases.indexing.ports import (
    Embedder,
    EmbeddingResult,
)
from minirag.application.use_cases.rag.ports import (
    EmbeddingTelemetry,
    QueryEmbedder,
    QueryEmbeddingResult,
)
from minirag.ingestion.normalization import normalize_ar
from minirag.models.enums import DocumentTypeEnum


class LLMEmbedder(Embedder):
    """Adapter between the application Embedder port and the LLM provider."""

    def __init__(self, embedding_client, normalization: str = "off"):
        normalize_ar("", normalization)
        self.normalization = normalization
        self.embedding_client = embedding_client
        self.embedding_size = embedding_client.embedding_size

    async def embed(
        self,
        texts: list[str],
    ) -> EmbeddingResult:
        result = await self.embedding_client.embed_text(
            prompts=[normalize_ar(text, self.normalization) for text in texts],
            document_type=DocumentTypeEnum.DOCUMENT.value,
        )

        content = result.content
        vectors = content if isinstance(content, list) else []

        success = bool(result.success) and isinstance(content, list)

        return EmbeddingResult(
            vectors=vectors,
            success=success,
            error=(
                getattr(result, "error_message", None)
                if not success
                else None
            ),
            total_tokens=(
                getattr(result, "total_tokens", None)
                or getattr(result, "prompt_tokens", None)
            ),
            status_code=getattr(result, "status_code", None),
            retry_after_seconds=getattr(result, "retry_after_seconds", None),
        )

class LLMQueryEmbedder(QueryEmbedder):
    """Adapts the LLM embedding client to the application query-embedding port."""

    def __init__(self, embedding_client, normalization: str = "off"):
        normalize_ar("", normalization)
        self.normalization = normalization
        self.embedding_client = embedding_client

    async def embed_query(self, text: str) -> QueryEmbeddingResult:
        result = await self.embedding_client.embed_text(
            prompts=normalize_ar(text, self.normalization),
            document_type=DocumentTypeEnum.QUERY.value,
        )

        content = result.content
        vector_is_valid = (
            isinstance(content, list)
            and all(
                isinstance(value, (int, float))
                for value in content
            )
        )
        success = bool(result.success) and vector_is_valid

        error_message = getattr(result, "error_message", None)
        if result.success and not vector_is_valid and not error_message:
            error_message = "Embedding provider returned an invalid query vector"

        telemetry = EmbeddingTelemetry(
            content=content,
            provider=result.provider,
            model=result.model,
            operation=result.operation,
            latency_ms=result.latency_ms,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            success=success,
            error_message=error_message,
        )

        return QueryEmbeddingResult(
            vector=content if success else None,
            telemetry=telemetry,
        )
