from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class EmbeddingTelemetry:
    """Framework-independent embedding telemetry."""

    content: Any
    provider: str
    model: str
    operation: str
    latency_ms: float
    success: bool
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class QueryEmbeddingResult:
    """Query vector and its provider-independent telemetry."""

    vector: list[float] | None
    telemetry: EmbeddingTelemetry


@dataclass(frozen=True)
class RetrievedChunk:
    """A document retrieved from the project's vector collection."""

    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class QueryEmbedder(Protocol):
    """Generates an embedding for a search query."""

    async def embed_query(self, text: str) -> QueryEmbeddingResult: ...


class ProjectSearchVectorStore(Protocol):
    """Searches a project's vector collection."""

    async def search(
        self,
        project_id: int,
        vector: list[float],
        limit: int,
    ) -> list[RetrievedChunk] | None: ...


@dataclass(frozen=True)
class PromptBundle:
    """Provider-independent prompts required to generate an answer."""

    system_prompt: str
    user_prompt: str


@dataclass(frozen=True)
class ChatMessage:
    """Provider-independent chat message."""

    role: str
    content: str


@dataclass(frozen=True)
class GenerationTelemetry:
    """Provider-independent generation telemetry."""

    provider: str
    model: str
    operation: str
    latency_ms: float
    success: bool
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class GenerationResult:
    """Generated answer and its provider-independent telemetry."""

    content: str | None
    telemetry: GenerationTelemetry


class RAGPromptBuilder(Protocol):
    """Builds the system and user prompts for retrieved documents."""

    def build(
        self,
        query: str,
        documents: list[RetrievedChunk],
    ) -> PromptBundle: ...


class AnswerGenerator(Protocol):
    """Generates an answer using provider-independent chat messages."""

    async def generate(
        self,
        prompt: str,
        chat_history: list[ChatMessage],
    ) -> GenerationResult: ...
