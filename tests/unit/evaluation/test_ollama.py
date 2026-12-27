from types import SimpleNamespace

import httpx
import pytest

from eval.ollama import OllamaEvaluationClient


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["embed", "chat"])
async def test_native_timings_exclude_load_and_keep_raw_measurements(
    monkeypatch, operation
):
    settings = SimpleNamespace(
        EMBEDDING_MODEL_SIZE=2,
        OPENAI_API_URL="http://localhost:11434/v1",
        LLM_REQUEST_TIMEOUT_SEC=60,
        EMBEDDING_MODEL_ID="embed",
        GENERATION_MODEL_ID="gen",
        DEAFAULT_MAX_OUTPUT_TOKENS=2048,
        GENERATION_DEFAULT_TEMPERATURE=0,
    )
    client = OllamaEvaluationClient(settings)
    await client.client.aclose()
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "load_duration": 250_000_000,
                "embeddings": [[1, 2]],
                "message": {"content": "answer"},
                "prompt_eval_count": 10,
                "eval_count": 3,
            },
        )

    client.client = httpx.AsyncClient(
        base_url="http://localhost:11434", transport=httpx.MockTransport(respond)
    )
    ticks = iter([10, 11])
    monkeypatch.setattr(
        "eval.ollama.time", SimpleNamespace(perf_counter=lambda: next(ticks))
    )
    result = (
        await client.embed_text("query")
        if operation == "embed"
        else await client.generate_text("question")
    )
    assert result.latency_ms == 750
    assert client.loading_ms() == 250
    assert client.events[0]["wall_ms"] == 1000
    assert result.content == ([1, 2] if operation == "embed" else "answer")
    await client.close()


@pytest.mark.asyncio
async def test_missing_load_timing_is_not_silently_counted(monkeypatch):
    settings = SimpleNamespace(
        EMBEDDING_MODEL_SIZE=2,
        OPENAI_API_URL="http://localhost:11434/v1",
        LLM_REQUEST_TIMEOUT_SEC=60,
    )
    client = OllamaEvaluationClient(settings)
    await client.client.aclose()
    client.client = httpx.AsyncClient(
        base_url="http://localhost",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"embeddings": [[1, 2]]})
        ),
    )
    with pytest.raises(ValueError, match="load duration"):
        await client.call("/api/embed", {}, "embed_text", "model")
    assert client.events == []
    await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("content", ["", "   ", None])
async def test_reasoning_only_response_is_a_failed_answer(monkeypatch, content):
    settings = SimpleNamespace(
        EMBEDDING_MODEL_SIZE=2,
        OPENAI_API_URL="http://localhost:11434/v1",
        LLM_REQUEST_TIMEOUT_SEC=60,
    )
    client = OllamaEvaluationClient(settings)
    await client.client.aclose()
    client.client = httpx.AsyncClient(
        base_url="http://localhost",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={
                "load_duration": 0,
                "message": {"content": content, "thinking": "internal reasoning"},
                "done_reason": "length", "eval_count": 2048,
            })
        ),
    )
    result = await client.call("/api/chat", {}, "generate_text", "qwen3:4b")
    assert not result.success
    assert result.content == content
    assert client.events[0]["done_reason"] == "length"
    assert client.events[0]["completion_tokens"] == 2048
    await client.close()
