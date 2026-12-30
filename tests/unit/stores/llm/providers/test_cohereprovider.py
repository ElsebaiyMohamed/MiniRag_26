from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("cohere", reason="Cohere provider tests require the Cohere SDK")

from minirag.helpers import get_settings
from minirag.models.schemas import LLMResult
from minirag.stores.llm.providers.cohere_provider import CohereProvider


@pytest.fixture
def provider(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "COHERE_API_KEY", "test-cohere-key")
    monkeypatch.setattr(settings, "INPUT_DEFAULT_MAX_CHAR", 1000)
    monkeypatch.setattr(settings, "DEAFAULT_MAX_OUTPUT_TOKENS", 100)
    monkeypatch.setattr(settings, "GENERATION_DEFAULT_TEMPERATURE", 0.1)
    monkeypatch.setattr(settings, "LLM_REQUEST_TIMEOUT_SEC", 5.0)
    instance = CohereProvider(
        api_key=settings.COHERE_API_KEY,
        default_max_char=settings.INPUT_DEFAULT_MAX_CHAR,
        default_output_max_tokens=settings.DEAFAULT_MAX_OUTPUT_TOKENS,
        default_generation_temperature=settings.GENERATION_DEFAULT_TEMPERATURE,
        request_timeout_sec=settings.LLM_REQUEST_TIMEOUT_SEC,
    )
    return instance


@pytest.mark.asyncio
async def test_generate_text_returns_provider_result(provider):
    provider.set_generation_model("command-r-plus")
    response = MagicMock()
    response.message.content = [{"text": "Cohere response"}]
    response.usage.tokens.input_tokens = 10
    response.usage.tokens.output_tokens = 5

    with patch.object(provider.client, "chat", new_callable=AsyncMock) as chat:
        chat.return_value = response
        result = await provider.generate_text("Test prompt")

    assert isinstance(result, LLMResult)
    assert result.success is True
    assert result.content == "Cohere response"
    assert result.provider == "cohere"
    assert result.model == "command-r-plus"
    assert result.total_tokens == 15


@pytest.mark.asyncio
async def test_embed_text_supports_single_and_batch_inputs(provider):
    provider.set_embedding_model("embed-english-v3.0", embedding_size=3)
    response = MagicMock()
    response.embeddings.float = [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    response.usage.tokens.input_tokens = 6

    with patch.object(provider.client, "embed", new_callable=AsyncMock) as embed:
        embed.return_value = response
        single = await provider.embed_text("one prompt")
        batch = await provider.embed_text(["first", "second"])

    assert single.success is True
    assert single.content == [0.1, 0.2, 0.3]
    assert batch.success is True
    assert batch.content == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]


@pytest.mark.asyncio
async def test_generate_text_maps_provider_exception_to_failed_result(provider):
    provider.set_generation_model("command-r-plus")
    with patch.object(provider.client, "chat", new_callable=AsyncMock) as chat:
        chat.side_effect = RuntimeError("simulated provider failure")
        result = await provider.generate_text("Test prompt")

    assert result.success is False
    assert result.content is None
    assert "RuntimeError" in result.error_message


@pytest.mark.asyncio
async def test_generate_text_rejects_missing_model_without_calling_provider(provider):
    result = await provider.generate_text("Test prompt")

    assert result.success is False
    assert result.operation == "generate_text"
    assert result.error_message == "Generation model not set"


@pytest.mark.asyncio
async def test_embed_text_rejects_missing_model_without_calling_provider(provider):
    result = await provider.embed_text("Test prompt")

    assert result.success is False
    assert result.operation == "embed_text"
    assert result.error_message == "Embedding model not set"


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["generate_text", "embed_text"])
async def test_provider_methods_reject_missing_client(provider, operation):
    if operation == "generate_text":
        provider.set_generation_model("command-r-plus")
        call = provider.generate_text("Test prompt")
    else:
        provider.set_embedding_model("embed-english-v3.0", embedding_size=3)
        call = provider.embed_text("Test prompt")
    provider.client = None

    result = await call

    assert result.success is False
    assert result.operation == operation
    assert "client not set" in result.error_message.lower()


@pytest.mark.asyncio
async def test_generate_text_rejects_malformed_response(provider):
    provider.set_generation_model("command-r-plus")
    with patch.object(provider.client, "chat", new_callable=AsyncMock) as chat:
        chat.return_value = SimpleNamespace(message=SimpleNamespace(content=[]))
        result = await provider.generate_text("Test prompt")

    assert result.success is False
    assert result.content is None
    assert result.error_message == "Invalid response shape or parsing failed"


@pytest.mark.asyncio
async def test_generate_text_forwards_overrides_and_preserves_chat_history(provider):
    provider.set_generation_model("command-r-plus")
    history = [{"role": "assistant", "content": "Earlier answer"}]
    with patch.object(provider.client, "chat", new_callable=AsyncMock) as chat:
        chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content=[{"text": "response"}])
        )
        result = await provider.generate_text(
            "Follow-up", max_output_tokens=40, temperature=0.6, chat_history=history
        )

    assert result.success is True
    chat.assert_awaited_once_with(
        model="command-r-plus",
        messages=history + [{"role": "user", "content": "Follow-up"}],
        max_tokens=40,
        temperature=0.6,
    )
    assert history == [{"role": "assistant", "content": "Earlier answer"}]


@pytest.mark.asyncio
async def test_embed_text_maps_provider_exception_to_failed_result(provider):
    provider.set_embedding_model("embed-english-v3.0", embedding_size=3)
    with patch.object(provider.client, "embed", new_callable=AsyncMock) as embed:
        embed.side_effect = RuntimeError("simulated embedding failure")
        result = await provider.embed_text("Test prompt")

    assert result.success is False
    assert result.content is None
    assert "RuntimeError" in result.error_message


@pytest.mark.asyncio
async def test_embed_text_rejects_malformed_and_wrong_dimension_responses(provider):
    provider.set_embedding_model("embed-english-v3.0", embedding_size=3)
    with patch.object(provider.client, "embed", new_callable=AsyncMock) as embed:
        embed.return_value = SimpleNamespace(embeddings=SimpleNamespace(float=[]))
        malformed = await provider.embed_text("Test prompt")

        embed.return_value = SimpleNamespace(
            embeddings=SimpleNamespace(float=[[0.1, 0.2]])
        )
        wrong_dimension = await provider.embed_text("Test prompt")

    assert malformed.success is False
    assert wrong_dimension.success is False
    assert malformed.content is None
    assert wrong_dimension.content is None


def test_parse_response_uses_billed_units_when_token_usage_is_unavailable(provider):
    response = SimpleNamespace(
        message=SimpleNamespace(content=[{"text": "parsed"}]),
        usage=SimpleNamespace(
            tokens=None,
            billed_units=SimpleNamespace(input_tokens=7, output_tokens=4),
        ),
    )

    parsed = provider._parse_response("generate_text", response)

    assert parsed == {
        "content": "parsed",
        "prompt_tokens": 7,
        "completion_tokens": 4,
        "total_tokens": 11,
    }


@pytest.mark.asyncio
async def test_document_error_preserves_retry_metadata(provider):
    provider.set_embedding_model("test", 3)
    error = RuntimeError()
    error.status_code = 503
    error.headers = {"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"}
    with patch.object(provider.client, "embed", new_callable=AsyncMock) as embed:
        embed.side_effect = error
        result = await provider.embed_text(["one"], document_type="document")
    assert embed.await_args.kwargs["request_options"] == {"max_retries": 0}
    assert result.status_code == 503 and result.retry_after_seconds == 0
    assert "retry_after_seconds" not in result.model_dump()
    assert "status_code" not in result.model_dump()


@pytest.mark.asyncio
async def test_embed_text_selects_query_input_type_and_forwards_batch(provider):
    provider.set_embedding_model("embed-english-v3.0", embedding_size=3)
    response = SimpleNamespace(
        embeddings=SimpleNamespace(float=[[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]])
    )
    with patch.object(provider.client, "embed", new_callable=AsyncMock) as embed:
        embed.return_value = response
        result = await provider.embed_text(["first", "second"], document_type="query")

    assert result.success is True
    assert len(result.content) == 2
    embed.assert_awaited_once_with(
        model="embed-english-v3.0",
        texts=["first", "second"],
        input_type="search_query",
        output_dimension=3,
        embedding_types=["float"],
    )
