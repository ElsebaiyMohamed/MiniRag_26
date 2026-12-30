import pytest

from minirag.domain.indexing import (
    AssetIndexOutcome,
    BatchSizeResolution,
    IndexingRuleError,
    RetryDecision,
    decide_retry,
    evaluate_asset_indexing,
    is_retryable_status,
    resolve_embedding_batch_size,
    resolve_project_index_outcome,
    slice_batches,
    validate_indexing_config,
)


@pytest.mark.parametrize(
    ("backend", "requested", "expected"),
    [
        ("COHERE", None, BatchSizeResolution("COHERE", 96, 96, 96, False)),
        ("cohere", 0, BatchSizeResolution("COHERE", 96, 96, 96, False)),
        ("COHERE", 32, BatchSizeResolution("COHERE", 32, 32, 96, False)),
        ("COHERE", 150, BatchSizeResolution("COHERE", 150, 96, 96, True)),
        ("OPENAI", None, BatchSizeResolution("OPENAI", 100, 100, 2048, False)),
        ("openai", 512, BatchSizeResolution("OPENAI", 512, 512, 2048, False)),
        ("OPENAI", 4096, BatchSizeResolution("OPENAI", 4096, 2048, 2048, True)),
    ],
)
def test_resolve_embedding_batch_size(backend, requested, expected):
    assert resolve_embedding_batch_size(backend, requested) == expected


def test_resolve_embedding_batch_size_rejects_unknown_backend():
    with pytest.raises(IndexingRuleError, match="UNKNOWN"):
        resolve_embedding_batch_size("UNKNOWN", 10)


@pytest.mark.parametrize(
    ("page_size", "batch_size", "concurrency", "max_retries", "base_delay"),
    [
        (0, 10, 1, 0, 0.0),
        (10, 0, 1, 0, 0.0),
        (10, 10, 0, 0, 0.0),
        (10, 10, 1, -1, 0.0),
        (10, 10, 1, 0, -0.1),
    ],
)
def test_validate_indexing_config_rejects_invalid_values(
    page_size, batch_size, concurrency, max_retries, base_delay
):
    with pytest.raises(IndexingRuleError):
        validate_indexing_config(
            page_size=page_size,
            embedding_batch_size=batch_size,
            max_concurrency=concurrency,
            max_retries=max_retries,
            retry_base_delay=base_delay,
        )


def test_validate_indexing_config_accepts_boundary_values():
    validate_indexing_config(
        page_size=1,
        embedding_batch_size=1,
        max_concurrency=1,
        max_retries=0,
        retry_base_delay=0.0,
    )


@pytest.mark.parametrize(
    ("items", "batch_size", "expected"),
    [
        ([], 2, []),
        ([1, 2, 3], 2, [[1, 2], [3]]),
        ([1, 2, 3, 4], 2, [[1, 2], [3, 4]]),
        ([1, 2], 5, [[1, 2]]),
        ((1, 2, 3), 1, [[1], [2], [3]]),
    ],
)
def test_slice_batches(items, batch_size, expected):
    assert slice_batches(items, batch_size) == expected


def test_slice_batches_rejects_non_positive_batch_size():
    with pytest.raises(IndexingRuleError):
        slice_batches([1, 2, 3], 0)


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (None, False),
        (0, False),
        (200, False),
        (400, False),
        (404, False),
        (429, True),
        (500, True),
        (502, True),
        (503, True),
        (599, True),
        (600, False),
    ],
)
def test_is_retryable_status(status_code, expected):
    assert is_retryable_status(status_code) is expected


@pytest.mark.parametrize(
    (
        "success",
        "status_code",
        "attempt",
        "max_retries",
        "base_delay",
        "jitter_value",
        "retry_after_seconds",
        "expected",
    ),
    [
        # Success never retries.
        (True, 500, 0, 3, 1.0, 0.2, 5.0, RetryDecision(False, 0.0, 1.0)),
        # Non-retryable status never retries.
        (False, 400, 0, 3, 1.0, 0.2, None, RetryDecision(False, 0.0, 1.0)),
        # Exhausted retry budget stops retrying.
        (False, 429, 3, 3, 2.0, 0.2, 10.0, RetryDecision(False, 0.0, 2.0)),
        # Retryable 429 uses backoff + jitter and doubles next delay.
        (False, 429, 0, 3, 0.5, 0.1, None, RetryDecision(True, 0.6, 1.0)),
        # Retry-After wins when larger than computed backoff.
        (False, 429, 0, 3, 0.5, 0.1, 4.5, RetryDecision(True, 4.5, 1.0)),
        # Computed backoff wins when larger than Retry-After.
        (False, 503, 1, 3, 2.0, 0.5, 1.0, RetryDecision(True, 2.5, 4.0)),
        # Base delay and backoff are capped at 30.0s, but Retry-After still takes precedence.
        (False, 500, 1, 3, 40.0, 5.0, None, RetryDecision(True, 30.0, 30.0)),
        (False, 429, 1, 3, 20.0, 1.0, 45.0, RetryDecision(True, 45.0, 30.0)),
    ],
)
def test_decide_retry(
    success,
    status_code,
    attempt,
    max_retries,
    base_delay,
    jitter_value,
    retry_after_seconds,
    expected,
):
    assert (
        decide_retry(
            success=success,
            status_code=status_code,
            attempt=attempt,
            max_retries=max_retries,
            base_delay=base_delay,
            jitter_value=jitter_value,
            retry_after_seconds=retry_after_seconds,
        )
        == expected
    )


@pytest.mark.parametrize(
    ("processed", "failed", "expected"),
    [
        (0, False, AssetIndexOutcome(False, True, 0, 1, 0, 0)),
        (0, True, AssetIndexOutcome(False, True, 0, 1, 0, 0)),
        (12, True, AssetIndexOutcome(False, True, 0, 1, 0, 12)),
        (12, False, AssetIndexOutcome(True, False, 1, 0, 12, 0)),
    ],
)
def test_evaluate_asset_indexing(processed, failed, expected):
    assert evaluate_asset_indexing(processed=processed, failed=failed) == expected


@pytest.mark.parametrize(
    ("file_success", "expected"),
    [
        (0, "failed"),
        (1, "success"),
        (3, "success"),
    ],
)
def test_resolve_project_index_outcome(file_success, expected):
    assert resolve_project_index_outcome(file_success) == expected
