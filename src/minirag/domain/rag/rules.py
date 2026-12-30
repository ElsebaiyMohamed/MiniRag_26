import json
from collections.abc import Mapping, Sequence
from typing import Any, Protocol, TypeVar

from minirag.domain.language import contains_arabic_script
from minirag.domain.rag.models import (
    CDATA_TERMINATOR,
    ESCAPED_CDATA_TERMINATOR,
    NO_RELEVANT_CONTEXT_AR,
    NO_RELEVANT_CONTEXT_EN,
    PROMPT_METADATA_KEYS,
    UNTRUSTED_CLOSE_TAG,
    UNTRUSTED_OPEN_TAG,
)


class ScoredItem(Protocol):
    score: float


T = TypeVar("T", bound=ScoredItem)


def filter_by_min_score(
    documents: Sequence[T],
    min_score: float | None,
) -> list[T]:
    """Keep documents meeting the minimum retrieval score threshold."""
    if min_score is None:
        return list(documents)
    return [document for document in documents if document.score >= min_score]


def no_relevant_context_message(query: str) -> str:
    """Return a deterministic localized abstention reply for the query script."""
    if contains_arabic_script(query):
        return NO_RELEVANT_CONTEXT_AR
    return NO_RELEVANT_CONTEXT_EN


def curate_prompt_metadata(metadata: Mapping[str, Any] | None) -> dict[str, Any]:
    """Keep only allowlisted, non-empty metadata fields for prompt inclusion."""
    if not metadata:
        return {}
    return {
        key: metadata[key]
        for key in PROMPT_METADATA_KEYS
        if key in metadata and metadata[key] not in (None, "", [], {})
    }


def escape_cdata(value: str) -> str:
    """Escape XML CDATA terminators to prevent breaking out of the wrapper."""
    return str(value).replace(CDATA_TERMINATOR, ESCAPED_CDATA_TERMINATOR)


def wrap_untrusted_content(value: str) -> str:
    """Wrap untrusted text in an escaped CDATA-bounded XML element."""
    return f"{UNTRUSTED_OPEN_TAG}{escape_cdata(value)}{UNTRUSTED_CLOSE_TAG}"


def format_untrusted_metadata(metadata: Mapping[str, Any] | None) -> str:
    """Curate, JSON-serialize, and wrap document metadata as untrusted content."""
    serialized = json.dumps(
        curate_prompt_metadata(metadata),
        ensure_ascii=False,
        sort_keys=True,
    )
    return wrap_untrusted_content(serialized)
