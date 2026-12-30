import pytest

from minirag.application.use_cases.rag.answer_question import AnswerQuestion
from minirag.application.use_cases.rag.ports import (
    ChatMessage,
    EmbeddingTelemetry,
    GenerationResult,
    GenerationTelemetry,
    RetrievedChunk,
)
from minirag.application.use_cases.rag.views import (
    AnswerQuestionCommand,
    SearchProjectCommand,
    SearchProjectResult,
)


class FakeSearchProject:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def execute(self, command):
        self.calls.append(command)
        return self.result


class FakePromptBuilder:
    def __init__(self):
        self.calls = []

    def build(self, query, documents):
        from minirag.application.use_cases.rag.ports import PromptBundle

        self.calls.append({
            "query": query,
            "documents": documents,
        })

        return PromptBundle(
            system_prompt="System instructions",
            user_prompt="Grounded prompt",
        )


class FakeAnswerGenerator:
    def __init__(self, result):
        self.result = result
        self.calls = []

    async def generate(self, prompt, chat_history):
        self.calls.append({
            "prompt": prompt,
            "chat_history": chat_history,
        })
        return self.result


def make_embedding_telemetry(
    *,
    success=True,
    error_message=None,
):
    return EmbeddingTelemetry(
        content=[],
        provider="test-provider",
        model="test-embedding-model",
        operation="embed_text",
        latency_ms=5.0,
        success=success,
        prompt_tokens=4,
        completion_tokens=0,
        total_tokens=4,
        error_message=error_message,
    )


def make_generation_result(
    *,
    success=True,
    content="Generated answer",
    error_message=None,
):
    return GenerationResult(
        content=content,
        telemetry=GenerationTelemetry(
            provider="test-provider",
            model="test-generation-model",
            operation="generate_text",
            latency_ms=10.0,
            success=success,
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            error_message=error_message,
        ),
    )


def build_use_case(search_result, generation_result=None, retrieval_min_score=None):
    search_project = FakeSearchProject(search_result)
    prompt_builder = FakePromptBuilder()
    answer_generator = FakeAnswerGenerator(
        generation_result or make_generation_result()
    )

    use_case = AnswerQuestion(
        search_project=search_project,
        prompt_builder=prompt_builder,
        answer_generator=answer_generator,
        retrieval_min_score=retrieval_min_score,
    )

    return (
        use_case,
        search_project,
        prompt_builder,
        answer_generator,
    )


@pytest.mark.asyncio
async def test_answer_question_success():
    documents = [
        RetrievedChunk(
            text="Relevant document content",
            score=0.95,
        )
    ]

    search_result = SearchProjectResult(
        outcome="success",
        documents=documents,
        telemetry=make_embedding_telemetry(),
    )

    generation_result = make_generation_result()

    (
        use_case,
        search_project,
        prompt_builder,
        answer_generator,
    ) = build_use_case(
        search_result,
        generation_result,
    )

    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=12,
            text="What does the document say?",
            limit=5,
        )
    )

    assert result.outcome == "success"
    assert result.answer == "Generated answer"
    assert result.full_prompt == "Grounded prompt"
    assert result.embedding_telemetry == search_result.telemetry
    assert result.generation_telemetry == generation_result.telemetry
    assert result.chat_history == (
        ChatMessage(
            role="system",
            content="System instructions",
        ),
    )

    assert search_project.calls == [
        SearchProjectCommand(
            project_id=12,
            text="What does the document say?",
            limit=5,
        )
    ]

    assert prompt_builder.calls == [{
        "query": "What does the document say?",
        "documents": documents,
    }]

    assert answer_generator.calls == [{
        "prompt": "Grounded prompt",
        "chat_history": list(result.chat_history),
    }]


@pytest.mark.asyncio
async def test_answer_question_stops_when_embedding_fails():
    telemetry = make_embedding_telemetry(
        success=False,
        error_message="Embedding provider unavailable",
    )

    search_result = SearchProjectResult(
        outcome="embedding_error",
        documents=[],
        telemetry=telemetry,
    )

    (
        use_case,
        _search_project,
        prompt_builder,
        answer_generator,
    ) = build_use_case(search_result)

    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=12,
            text="Question",
        )
    )

    assert result.outcome == "embedding_error"
    assert result.answer is None
    assert result.embedding_telemetry == telemetry
    assert result.error == "Embedding provider unavailable"

    assert prompt_builder.calls == []
    assert answer_generator.calls == []


@pytest.mark.asyncio
async def test_answer_question_handles_empty_search_results():
    search_result = SearchProjectResult(
        outcome="success",
        documents=[],
        telemetry=make_embedding_telemetry(),
    )

    (
        use_case,
        _search_project,
        prompt_builder,
        answer_generator,
    ) = build_use_case(search_result)

    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=12,
            text="Question",
        )
    )

    assert result.outcome == "no_relevant_context"
    assert result.answer == "I couldn't find this in the project's documents."
    assert result.error is None

    assert prompt_builder.calls == []
    assert answer_generator.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "answer"),
    [
        ("What is the pinout?", "I couldn't find this in the project's documents."),
        ("ما هو ترتيب الأطراف؟", "لم أجد هذه المعلومة في مستندات المشروع."),
    ],
)
async def test_threshold_filters_all_documents_and_skips_generation(question, answer):
    search_result = SearchProjectResult(
        outcome="success",
        documents=[RetrievedChunk("loosely related content", score=0.24)],
        telemetry=make_embedding_telemetry(),
    )
    use_case, _, prompt_builder, answer_generator = build_use_case(
        search_result, retrieval_min_score=0.25
    )

    result = await use_case.execute(AnswerQuestionCommand(12, question))

    assert result.outcome == "no_relevant_context"
    assert result.answer == answer
    assert result.generation_telemetry is None
    assert prompt_builder.calls == []
    assert answer_generator.calls == []


@pytest.mark.asyncio
async def test_threshold_keeps_documents_at_or_above_threshold():
    documents = [
        RetrievedChunk("below", score=0.24),
        RetrievedChunk("at threshold", score=0.25),
        RetrievedChunk("above threshold", score=0.8),
    ]
    search_result = SearchProjectResult(
        outcome="success",
        documents=documents,
        telemetry=make_embedding_telemetry(),
    )
    use_case, _, prompt_builder, _ = build_use_case(
        search_result, retrieval_min_score=0.25
    )

    result = await use_case.execute(AnswerQuestionCommand(12, "Question?"))

    assert result.outcome == "success"
    assert prompt_builder.calls[0]["documents"] == documents[1:]


@pytest.mark.asyncio
async def test_answer_question_handles_search_failure():
    search_result = SearchProjectResult(
        outcome="search_error",
        documents=[],
        telemetry=make_embedding_telemetry(),
    )

    (
        use_case,
        _search_project,
        prompt_builder,
        answer_generator,
    ) = build_use_case(search_result)

    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=12,
            text="Question",
        )
    )

    assert result.outcome == "no_documents"
    assert result.answer is None
    assert result.error == (
        "No relevant documents found in vector database"
    )

    assert prompt_builder.calls == []
    assert answer_generator.calls == []


@pytest.mark.asyncio
async def test_answer_question_handles_generation_failure():
    search_result = SearchProjectResult(
        outcome="success",
        documents=[
            RetrievedChunk(
                text="Relevant content",
                score=0.9,
            )
        ],
        telemetry=make_embedding_telemetry(),
    )

    generation_result = make_generation_result(
        success=False,
        content=None,
        error_message="Generation provider unavailable",
    )

    (
        use_case,
        _search_project,
        _prompt_builder,
        _answer_generator,
    ) = build_use_case(
        search_result,
        generation_result,
    )

    result = await use_case.execute(
        AnswerQuestionCommand(
            project_id=12,
            text="Question",
        )
    )

    assert result.outcome == "generation_error"
    assert result.answer is None
    assert result.error == "Generation provider unavailable"
    assert result.full_prompt == "Grounded prompt"
    assert result.generation_telemetry == generation_result.telemetry
