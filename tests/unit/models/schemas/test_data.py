"""Unit tests for data request and retrieval schemas."""

import pytest
from pydantic import ValidationError

from minirag.models.schemas import ProcessRequest, RetrievedDocument


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("chunker", None),
        ("chunk_size", 1000),
        ("overlap_size", 20),
        ("do_reset", 0),
    ],
)
def test_process_request_defaults(field, expected):
    request = ProcessRequest()

    assert getattr(request, field) == expected


def test_process_request_preserves_explicit_values():
    request = ProcessRequest(
        chunker="custom",
        chunk_size=250,
        overlap_size=40,
        do_reset=1,
    )

    assert request.model_dump() == {
        "chunker": "custom",
        "chunk_size": 250,
        "overlap_size": 40,
        "do_reset": 1,
    }


@pytest.mark.parametrize("field", ["chunker", "chunk_size", "overlap_size", "do_reset"])
def test_process_request_accepts_none_for_optional_fields(field):
    request = ProcessRequest(**{field: None})

    assert getattr(request, field) is None


def test_retrieved_document_preserves_text_and_normalizes_score():
    document = RetrievedDocument(text="retrieved content", score=1)

    assert document.text == "retrieved content"
    assert document.score == 1.0
    assert isinstance(document.score, float)


@pytest.mark.parametrize("missing_field", ["text", "score"])
def test_retrieved_document_requires_text_and_score(missing_field):
    values = {"text": "content", "score": 0.75}
    values.pop(missing_field)

    with pytest.raises(ValidationError):
        RetrievedDocument(**values)
