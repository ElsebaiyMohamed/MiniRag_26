from collections.abc import Sequence
from typing import TypeVar

from minirag.domain.indexing.errors import IndexingRuleError
from minirag.domain.indexing.models import (
    EMBEDDING_BATCH_LIMITS,
    MAX_RETRY_DELAY_SECONDS,
    AssetIndexOutcome,
    BatchSizeResolution,
    ProjectIndexOutcome,
    RetryDecision,
)

T = TypeVar("T")


def resolve_embedding_batch_size(
    backend: str,
    requested_batch_size: int | None,
) -> BatchSizeResolution:
    """Resolve and clamp an embedding batch size for a provider backend."""
    normalized_backend = backend.upper()
    if normalized_backend not in EMBEDDING_BATCH_LIMITS:
        raise IndexingRuleError(
            f"Unsupported embedding backend for batch limits: {backend}"
        )

    default_batch_size, batch_limit = EMBEDDING_BATCH_LIMITS[normalized_backend]
    requested = requested_batch_size or default_batch_size
    effective = min(requested, batch_limit)
    return BatchSizeResolution(
        backend=normalized_backend,
        requested=requested,
        effective=effective,
        limit=batch_limit,
        clamped=requested > batch_limit,
    )


def validate_indexing_config(
    page_size: int,
    embedding_batch_size: int,
    max_concurrency: int,
    max_retries: int,
    retry_base_delay: float,
) -> None:
    """Validate indexing pagination, concurrency, and retry configuration."""
    if embedding_batch_size < 1 or page_size < 1 or max_concurrency < 1:
        raise IndexingRuleError(
            "Indexing batch, page, and concurrency sizes must be positive"
        )
    if max_retries < 0 or retry_base_delay < 0:
        raise IndexingRuleError("Retry settings must be nonnegative")


def slice_batches(items: Sequence[T], batch_size: int) -> list[list[T]]:
    """Split a sequence into contiguous batches of at most batch_size items."""
    if batch_size < 1:
        raise IndexingRuleError("Batch size must be positive")
    return [
        list(items[offset : offset + batch_size])
        for offset in range(0, len(items), batch_size)
    ]


def is_retryable_status(status_code: int | None) -> bool:
    """Return True when an embedding HTTP status code is retryable (429 or 5xx)."""
    status = status_code or 0
    return status == 429 or 500 <= status < 600


def decide_retry(
    success: bool,
    status_code: int | None,
    attempt: int,
    max_retries: int,
    base_delay: float,
    jitter_value: float,
    retry_after_seconds: float | None = None,
) -> RetryDecision:
    """Decide whether to retry an embedding request and compute sleep/next delays."""
    capped_delay = min(base_delay, MAX_RETRY_DELAY_SECONDS)
    if success or not is_retryable_status(status_code) or attempt >= max_retries:
        return RetryDecision(
            should_retry=False,
            delay_seconds=0.0,
            next_base_delay_seconds=capped_delay,
        )

    backoff = min(MAX_RETRY_DELAY_SECONDS, capped_delay + jitter_value)
    delay_seconds = max(retry_after_seconds or 0, backoff)
    next_base_delay = min(capped_delay * 2, MAX_RETRY_DELAY_SECONDS)
    return RetryDecision(
        should_retry=True,
        delay_seconds=delay_seconds,
        next_base_delay_seconds=next_base_delay,
    )


def evaluate_asset_indexing(
    processed: int,
    failed: bool,
) -> AssetIndexOutcome:
    """Determine all-or-nothing asset indexing outcome and status deltas."""
    if failed or processed == 0:
        return AssetIndexOutcome(
            should_mark_indexed=False,
            should_rollback_vectors=True,
            file_success_delta=0,
            file_failed_delta=1,
            chunk_success_delta=0,
            chunk_failed_delta=processed,
        )

    return AssetIndexOutcome(
        should_mark_indexed=True,
        should_rollback_vectors=False,
        file_success_delta=1,
        file_failed_delta=0,
        chunk_success_delta=processed,
        chunk_failed_delta=0,
    )


def resolve_project_index_outcome(file_success: int) -> ProjectIndexOutcome:
    """Return overall project indexing outcome based on succeeded file count."""
    return "success" if file_success > 0 else "failed"
