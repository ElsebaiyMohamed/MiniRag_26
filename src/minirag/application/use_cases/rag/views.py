from dataclasses import dataclass

from minirag.application.use_cases.rag.ports import (
    ChatMessage,
    EmbeddingTelemetry,
    GenerationTelemetry,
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
    documents: tuple[RetrievedChunk, ...]
    telemetry: EmbeddingTelemetry


@dataclass(frozen=True)
class AnswerQuestionCommand:
    project_id: int
    text: str
    limit: int = 10


@dataclass(frozen=True)
class AnswerQuestionResult:
    outcome: str
    answer: str | None
    embedding_telemetry: EmbeddingTelemetry
    generation_telemetry: GenerationTelemetry | None = None
    full_prompt: str | None = None
    chat_history: tuple[ChatMessage, ...] | None = None
    error: str | None = None
