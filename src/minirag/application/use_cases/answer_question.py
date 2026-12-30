from dataclasses import dataclass

from minirag.application.ports import (
    AnswerGenerator,
    ChatMessage,
    EmbeddingTelemetry,
    GenerationTelemetry,
    RAGPromptBuilder,
)
from minirag.application.use_cases.search_project import (
    SearchProject,
    SearchProjectCommand,
)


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
    chat_history: list[ChatMessage] | None = None
    error: str | None = None


class AnswerQuestion:
    """Retrieves project documents and generates a grounded answer."""

    def __init__(
        self,
        search_project: SearchProject,
        prompt_builder: RAGPromptBuilder,
        answer_generator: AnswerGenerator,
        retrieval_min_score: float | None = None,
    ):
        self.search_project = search_project
        self.prompt_builder = prompt_builder
        self.answer_generator = answer_generator
        self.retrieval_min_score = retrieval_min_score

    async def execute(
        self,
        command: AnswerQuestionCommand,
    ) -> AnswerQuestionResult:
        search_result = await self.search_project.execute(
            SearchProjectCommand(
                project_id=command.project_id,
                text=command.text,
                limit=command.limit,
            )
        )

        if search_result.outcome == "embedding_error":
            return AnswerQuestionResult(
                outcome="embedding_error",
                answer=None,
                embedding_telemetry=search_result.telemetry,
                error=(
                    search_result.telemetry.error_message
                    or "Embedding generation failed during search"
                ),
            )

        if search_result.outcome == "success":
            documents = search_result.documents
            if self.retrieval_min_score is not None:
                documents = [
                    document
                    for document in documents
                    if document.score >= self.retrieval_min_score
                ]
            if not documents:
                answer = (
                    "لم أجد هذه المعلومة في مستندات المشروع."
                    if _contains_arabic_script(command.text)
                    else "I couldn't find this in the project's documents."
                )
                return AnswerQuestionResult(
                    outcome="no_relevant_context",
                    answer=answer,
                    embedding_telemetry=search_result.telemetry,
                )
        else:
            return AnswerQuestionResult(
                outcome="no_documents",
                answer=None,
                embedding_telemetry=search_result.telemetry,
                error="No relevant documents found in vector database",
            )

        prompt_bundle = self.prompt_builder.build(
            query=command.text,
            documents=documents,
        )

        # Keep the application-level representation provider-independent.
        chat_history = [
            ChatMessage(
                role="system",
                content=prompt_bundle.system_prompt,
            )
        ]

        generation_result = await self.answer_generator.generate(
            prompt=prompt_bundle.user_prompt,
            chat_history=chat_history,
        )

        if not generation_result.telemetry.success:
            return AnswerQuestionResult(
                outcome="generation_error",
                answer=None,
                embedding_telemetry=search_result.telemetry,
                generation_telemetry=generation_result.telemetry,
                full_prompt=prompt_bundle.user_prompt,
                chat_history=chat_history,
                error=generation_result.telemetry.error_message,
            )

        return AnswerQuestionResult(
            outcome="success",
            answer=generation_result.content,
            embedding_telemetry=search_result.telemetry,
            generation_telemetry=generation_result.telemetry,
            full_prompt=prompt_bundle.user_prompt,
            chat_history=chat_history,
        )


def _contains_arabic_script(text: str) -> bool:
    return any(
        "\u0600" <= character <= "\u06ff"
        or "\u0750" <= character <= "\u077f"
        or "\u08a0" <= character <= "\u08ff"
        or "\ufb50" <= character <= "\ufdff"
        or "\ufe70" <= character <= "\ufeff"
        for character in text
    )
