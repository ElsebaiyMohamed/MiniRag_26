from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("openai", reason="OpenAI provider tests require the OpenAI SDK")

from minirag.helpers import get_settings
from minirag.models.schemas import LLMResult
from minirag.stores.llm.providers.openai_provider import OpenAiProvider


@pytest.fixture
def provider(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setattr(settings, "OPENAI_API_URL", "https://openai.example")
    monkeypatch.setattr(settings, "INPUT_DEFAULT_MAX_CHAR", 1000)
    monkeypatch.setattr(settings, "DEAFAULT_MAX_OUTPUT_TOKENS", 100)
    monkeypatch.setattr(settings, "GENERATION_DEFAULT_TEMPERATURE", 0.1)
    monkeypatch.setattr(settings, "LLM_REQUEST_TIMEOUT_SEC", 5.0)
    return OpenAiProvider(
        api_key=settings.OPENAI_API_KEY,
        api_url=settings.OPENAI_API_URL,
        default_max_char=settings.INPUT_DEFAULT_MAX_CHAR,
        default_output_max_tokens=settings.DEAFAULT_MAX_OUTPUT_TOKENS,
        default_generation_temperature=settings.GENERATION_DEFAULT_TEMPERATURE,
        request_timeout_sec=settings.LLM_REQUEST_TIMEOUT_SEC,
    )


@pytest.mark.asyncio
async def test_generate_text_returns_provider_result(provider):
    provider.set_generation_model("gpt-4o")
    response = MagicMock()
    response.choices = [MagicMock()]
    response.choices[0].message.content = "OpenAI response"
    response.usage.prompt_tokens = 12
    response.usage.completion_tokens = 8
    response.usage.total_tokens = 20

    with patch.object(
        provider.client.chat.completions, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = response
        result = await provider.generate_text("Test prompt")

    assert isinstance(result, LLMResult)
    assert result.success is True
    assert result.content == "OpenAI response"
    assert result.provider == "openai"
    assert result.model == "gpt-4o"
    assert result.total_tokens == 20


@pytest.mark.asyncio
async def test_document_rate_limit_reaches_indexing_without_sdk_retries(provider):
    from minirag.infrastructure.adapters import LLMEmbedder

    provider.set_embedding_model("test", 2)
    error = RuntimeError("sensitive provider message")
    error.response = SimpleNamespace(status_code=429, headers={"Retry-After": "3"})
    with patch.object(provider.client, "with_options") as options:
        options.return_value.embeddings.create = AsyncMock(side_effect=error)
        result = await LLMEmbedder(provider).embed(["one"])
    options.assert_called_once_with(max_retries=0)
    assert not result.success and result.status_code == 429
    assert result.retry_after_seconds == 3
    assert result.error == "RuntimeError"


@pytest.mark.asyncio
async def test_embed_text_unwraps_single_vector(provider):
    provider.set_embedding_model("text-embedding-3-small", embedding_size=2)
    response = MagicMock()
    response.data = [MagicMock(embedding=[0.11, 0.22])]
    response.usage.prompt_tokens = 4
    response.usage.total_tokens = 4

    with patch.object(
        provider.client.embeddings, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = response
        result = await provider.embed_text("embed prompt")

    assert result.success is True
    assert result.content == [0.11, 0.22]
    assert result.total_tokens == 4


@pytest.mark.asyncio
@pytest.mark.parametrize("content", ["", "   ", None])
async def test_generation_rejects_empty_final_answer_even_with_usage(provider, content):
    provider.set_generation_model("qwen3:4b")
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(
            prompt_tokens=10, completion_tokens=200, total_tokens=210
        ),
    )
    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=response,
    ):
        result = await provider.generate_text("question")
    assert result.success is False
    assert result.content is None


@pytest.mark.asyncio
async def test_generate_text_maps_provider_exception_to_failed_result(provider):
    provider.set_generation_model("gpt-4o")
    with patch.object(
        provider.client.chat.completions, "create", new_callable=AsyncMock
    ) as create:
        create.side_effect = RuntimeError("simulated provider failure")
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
        provider.set_generation_model("gpt-4o")
        call = provider.generate_text("Test prompt")
    else:
        provider.set_embedding_model("text-embedding-3-small", embedding_size=2)
        call = provider.embed_text("Test prompt")
    provider.client = None

    result = await call

    assert result.success is False
    assert result.operation == operation
    assert "client not set" in result.error_message.lower()


@pytest.mark.asyncio
async def test_generate_text_rejects_malformed_response(provider):
    provider.set_generation_model("gpt-4o")
    with patch.object(
        provider.client.chat.completions, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = SimpleNamespace(choices=[])
        result = await provider.generate_text("Test prompt")

    assert result.success is False
    assert result.content is None
    assert result.error_message == "Invalid response shape or parsing failed"


@pytest.mark.asyncio
async def test_generate_text_forwards_overrides_and_preserves_chat_history(provider):
    provider.set_generation_model("gpt-4o")
    history = [{"role": "assistant", "content": "Earlier answer"}]
    with patch.object(
        provider.client.chat.completions, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="response"))]
        )
        result = await provider.generate_text(
            "Follow-up", max_output_tokens=40, temperature=0.6, chat_history=history
        )

    assert result.success is True
    create.assert_awaited_once_with(
        model="gpt-4o",
        messages=history + [{"role": "user", "content": "Follow-up"}],
        max_tokens=40,
        temperature=0.6,
    )
    assert history == [{"role": "assistant", "content": "Earlier answer"}]


@pytest.mark.asyncio
async def test_embed_text_maps_provider_exception_to_failed_result(provider):
    provider.set_embedding_model("text-embedding-3-small", embedding_size=2)
    with patch.object(
        provider.client.embeddings, "create", new_callable=AsyncMock
    ) as create:
        create.side_effect = RuntimeError("simulated embedding failure")
        result = await provider.embed_text("Test prompt")

    assert result.success is False
    assert result.content is None
    assert "RuntimeError" in result.error_message


@pytest.mark.asyncio
async def test_embed_text_rejects_malformed_and_wrong_dimension_responses(provider):
    provider.set_embedding_model("text-embedding-3-small", embedding_size=2)
    with patch.object(
        provider.client.embeddings, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = SimpleNamespace(data=[])
        malformed = await provider.embed_text("Test prompt")

        create.return_value = SimpleNamespace(
            data=[SimpleNamespace(embedding=[0.1, 0.2, 0.3])]
        )
        wrong_dimension = await provider.embed_text("Test prompt")

    assert malformed.success is False
    assert wrong_dimension.success is False
    assert malformed.content is None
    assert wrong_dimension.content is None


@pytest.mark.asyncio
async def test_embed_text_supports_batch_inputs(provider):
    provider.set_embedding_model("text-embedding-3-small", embedding_size=2)
    response = SimpleNamespace(
        data=[
            SimpleNamespace(embedding=[0.1, 0.2]),
            SimpleNamespace(embedding=[0.3, 0.4]),
        ]
    )
    with patch.object(
        provider.client.embeddings, "create", new_callable=AsyncMock
    ) as create:
        create.return_value = response
        result = await provider.embed_text(["first", "second"])

    assert result.success is True
    assert result.content == [[0.1, 0.2], [0.3, 0.4]]
    create.assert_awaited_once_with(
        model="text-embedding-3-small", input=["first", "second"]
    )


def test_parse_response_preserves_missing_usage_metadata(provider):
    response = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="parsed"))],
        usage=None,
    )

    parsed = provider._parse_response("generate_text", response)

    assert parsed == {
        "content": "parsed",
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
    }
