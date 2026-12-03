from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytest.importorskip("openai", reason="OpenAI provider tests require the OpenAI SDK")

from helpers import get_settings
from models.schemas import LLMResult
from stores.llm.providers.OpenAiProvider import OpenAiProvider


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
