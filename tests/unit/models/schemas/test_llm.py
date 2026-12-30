"""Unit tests for the LLM result schema."""

import pytest
from pydantic import ValidationError

from minirag.models.schemas import LLMResult


@pytest.fixture
def llm_result_values():
    return {
        "content": {"embedding": [0.1, 0.2]},
        "provider": "cohere",
        "model": "embed-english-v3.0",
        "operation": "embed_text",
        "latency_ms": 12,
        "success": True,
    }


def test_llm_result_preserves_required_fields_and_arbitrary_content(llm_result_values):
    result = LLMResult(**llm_result_values)

    assert result.content == {"embedding": [0.1, 0.2]}
    assert result.provider == "cohere"
    assert result.model == "embed-english-v3.0"
    assert result.operation == "embed_text"
    assert result.latency_ms == 12.0
    assert result.success is True


def test_llm_result_optional_fields_default_to_none(llm_result_values):
    result = LLMResult(**llm_result_values)

    assert result.prompt_tokens is None
    assert result.completion_tokens is None
    assert result.total_tokens is None
    assert result.error_message is None


def test_llm_result_preserves_usage_and_error_metadata(llm_result_values):
    result = LLMResult(
        **llm_result_values,
        prompt_tokens=12,
        completion_tokens=8,
        total_tokens=20,
        error_message="provider warning",
    )

    assert result.prompt_tokens == 12
    assert result.completion_tokens == 8
    assert result.total_tokens == 20
    assert result.error_message == "provider warning"


@pytest.mark.parametrize(
    "missing_field",
    ["content", "provider", "model", "operation", "latency_ms", "success"],
)
def test_llm_result_requires_all_core_fields(llm_result_values, missing_field):
    values = dict(llm_result_values)
    values.pop(missing_field)

    with pytest.raises(ValidationError):
        LLMResult(**values)


def test_llm_result_accepts_none_content_for_failed_operation(llm_result_values):
    result = LLMResult(**{**llm_result_values, "content": None, "success": False})

    assert result.content is None
    assert result.success is False
