from types import SimpleNamespace

import pytest

from application.ports import EmbeddingResult
from infrastructure.adapters.embedding_adapter import LLMEmbedder
from models.enums import DocumentTypeEnum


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
