import asyncio

import pytest

from minirag.models.schemas import LLMResult
from minirag.stores.llm.llm_interface import LLMInterface


class _ConcreteLLM(LLMInterface):
    def set_generation_model(self, model_id: str):
        self.generation_model_id = model_id

    def set_embedding_model(self, model_id: str, embedding_size: int):
        self.embedding_model_id = model_id
        self.embedding_size = embedding_size

    async def generate_text(self, prompt, max_output_tokens=None, temperature=None, *args, **kwargs):
        raise NotImplementedError

    async def embed_text(self, prompts, document_type=None, *args, **kwargs):
        raise NotImplementedError

    def construct_prompt(self, prompt, role, *args, **kwargs):
        return {"role": role, "content": prompt}

    def _parse_response(self, operation, response):
        return response


@pytest.fixture
def provider():
    instance = _ConcreteLLM()
    instance.request_timeout_sec = 1.0
    return instance


def test_interface_cannot_be_instantiated_without_implementing_abstract_methods():
    with pytest.raises(TypeError, match="abstract"):
        LLMInterface()


@pytest.mark.asyncio
async def test_safe_call_returns_parsed_content_and_token_usage(provider):
    async def call_provider():
        return {
            "content": "answer",
            "prompt_tokens": 7,
            "completion_tokens": 5,
            "total_tokens": None,
        }

    result = await provider._safe_call(
        "generate_text", "test-provider", "model-x", call_provider
    )

    assert result == LLMResult(
        content="answer",
        provider="test-provider",
        model="model-x",
        operation="generate_text",
        latency_ms=result.latency_ms,
        prompt_tokens=7,
        completion_tokens=5,
        total_tokens=12,
        success=True,
    )
    assert result.latency_ms >= 0


@pytest.mark.asyncio
@pytest.mark.parametrize("response", [None])
async def test_safe_call_returns_failure_for_null_provider_response(provider, response):
    async def call_provider():
        return response

    result = await provider._safe_call(
        "embed_text", "test-provider", None, call_provider
    )

    assert result.success is False
    assert result.content is None
    assert result.model == "unknown"
    assert result.error_message == "Received null response from provider API"


@pytest.mark.asyncio
@pytest.mark.parametrize("parsed", [None, {"content": None}])
async def test_safe_call_rejects_invalid_parsed_response(provider, monkeypatch, parsed):
    async def call_provider():
        return object()

    monkeypatch.setattr(provider, "_parse_response", lambda operation, response: parsed)
    result = await provider._safe_call(
        "generate_text", "test-provider", "model-x", call_provider
    )

    assert result.success is False
    assert result.content is None
    assert result.error_message == "Invalid response shape or parsing failed"


@pytest.mark.asyncio
async def test_safe_call_maps_timeout_to_failed_result(provider, monkeypatch):
    provider.request_timeout_sec = 0.001

    async def call_provider():
        await asyncio.sleep(0.02)
        return {"content": "too late"}

    result = await provider._safe_call(
        "generate_text", "test-provider", "model-x", call_provider
    )

    assert result.success is False
    assert result.error_message == "Provider Request timed out"


@pytest.mark.asyncio
async def test_safe_call_maps_parser_and_provider_exceptions_to_failed_results(provider, monkeypatch):
    async def call_provider():
        return object()

    def fail_parsing(operation, response):
        raise ValueError("invalid provider payload")

    monkeypatch.setattr(provider, "_parse_response", fail_parsing)
    result = await provider._safe_call(
        "generate_text", "test-provider", "model-x", call_provider
    )

    assert result.success is False
    assert result.error_message == "ValueError"

    async def fail_call():
        raise RuntimeError("network unavailable")

    result = await provider._safe_call(
        "embed_text", "test-provider", "model-y", fail_call
    )
    assert result.success is False
    assert result.error_message == "RuntimeError"
