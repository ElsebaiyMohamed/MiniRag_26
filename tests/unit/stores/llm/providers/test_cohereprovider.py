from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("cohere", reason="Cohere provider tests require the Cohere SDK")

from helpers import get_settings
from models.schemas import LLMResult
from stores.llm.providers.CohereProvider import CohereProvider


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
