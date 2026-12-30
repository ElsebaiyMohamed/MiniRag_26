from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from minirag.application.use_cases.indexing.ports import EmbeddingResult
from minirag.infrastructure.adapters.embedding_adapter import (
    LLMEmbedder,
    LLMQueryEmbedder,
)
from minirag.models.enums import DocumentTypeEnum
from minirag.models.schemas import LLMResult


@pytest.mark.asyncio
async def test_embedder_marks_non_list_success_payload_as_failure():
    class FakeEmbeddingClient:
        embedding_size = 3

        async def embed_text(self, **kwargs):
            assert kwargs == {
                "prompts": ["document"],
                "document_type": DocumentTypeEnum.DOCUMENT.value,
            }
            return SimpleNamespace(
                content="not-a-vector-list",
                success=True,
                error_message=None,
            )

    result = await LLMEmbedder(FakeEmbeddingClient()).embed(["document"])

    assert result == EmbeddingResult(
        vectors=[],
        success=False,
        error=None,
    )


@pytest.mark.asyncio
async def test_embedder_uses_input_tokens_when_total_is_not_provided():
    class FakeEmbeddingClient:
        embedding_size = 3

        async def embed_text(self, **kwargs):
            return SimpleNamespace(
                content=[[0.1, 0.2, 0.3]],
                success=True,
                error_message=None,
                total_tokens=None,
                prompt_tokens=17,
            )

    result = await LLMEmbedder(FakeEmbeddingClient()).embed(["document"])

    assert result.total_tokens == 17


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,expected", [("off", "إِنَّ آلـةً"), ("basic", "ان الة"), ("aggressive", "ان اله")])
async def test_document_query_normalization_symmetry_without_mutation(mode, expected):
    client = SimpleNamespace(embedding_size=2, embed_text=AsyncMock(return_value=LLMResult(
        content=[[1.0, 0.0]], provider="fake", model="test", operation="embed_text", latency_ms=1, success=True,
    )))
    originals = ["إِنَّ آلـةً"]
    await LLMEmbedder(client, normalization=mode).embed(originals)
    assert client.embed_text.call_args.kwargs == {"prompts": [expected], "document_type": "document"}
    client.embed_text.return_value.content = [1.0, 0.0]
    await LLMQueryEmbedder(client, normalization=mode).embed_query(originals[0])
    assert client.embed_text.call_args.kwargs == {"prompts": expected, "document_type": "query"}
    assert originals == ["إِنَّ آلـةً"]
