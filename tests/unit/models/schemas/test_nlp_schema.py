"""Unit tests for NLP request schemas."""

import pytest
from pydantic import ValidationError

import minirag.models.schemas as schema_exports
from minirag.models.schemas import PushRequest, SearchRequest


def test_push_request_default_and_explicit_reset_flag():
    assert PushRequest().do_reset == 0
    assert PushRequest(do_reset=1).do_reset == 1


def test_push_request_accepts_none_for_optional_reset_flag():
    assert PushRequest(do_reset=None).do_reset is None


def test_search_request_defaults():
    request = SearchRequest(text="hello")

    assert request.text == "hello"
    assert request.limit == 10
    assert request.debug is False


def test_search_request_preserves_explicit_values():
    request = SearchRequest(text="hello", limit=25, debug=True)

    assert request.model_dump() == {"text": "hello", "limit": 25, "debug": True}


@pytest.mark.parametrize("field", ["limit", "debug"])
def test_search_request_accepts_none_for_optional_fields(field):
    request = SearchRequest(text="hello", **{field: None})

    assert getattr(request, field) is None


def test_search_request_requires_text():
    with pytest.raises(ValidationError):
        SearchRequest()


def test_schema_package_exports_all_public_schemas():
    from minirag.models.schemas.data import ProcessRequest, RetrievedDocument
    from minirag.models.schemas.llm import LLMResult
    from minirag.models.schemas.nlp import PushRequest, SearchRequest

    assert schema_exports.ProcessRequest is ProcessRequest
    assert schema_exports.RetrievedDocument is RetrievedDocument
    assert schema_exports.LLMResult is LLMResult
    assert schema_exports.PushRequest is PushRequest
    assert schema_exports.SearchRequest is SearchRequest
